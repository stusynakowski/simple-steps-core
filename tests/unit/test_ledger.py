"""f.data.ledger (direction.md piece 5b; reference.md §Ledger): the step's
record as tables, read from the log, the kernel's runs and the output's
cells; narrowed as the data is."""
from __future__ import annotations

import pandas as pd

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog, simple_step_tool


@simple_step_tool
def to_f(temp: float) -> float:
    """Celsius to Fahrenheit; refuses anything over 25."""
    if temp > 25:
        raise ValueError("too hot")
    return temp * 9 / 5 + 32


def session():
    k = Kernel(Catalog(tools=[to_f]))
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [10.0, 30.0, 20.0]})
    w["f"] = 'to_f[mod.map()](temp=wf["p"]["temp"])'
    return k, w, w["f"]


def test_before_a_run_only_the_plan():
    k, w, f = session()
    runs = f.data.ledger.runs
    assert runs["run"].tolist() == ["plan"] and not runs["current"].any()
    assert f.data.ledger.cells["state"].tolist() == ["pending"] * 3
    assert f.data.ledger.read.empty


def test_after_a_run():
    k, w, f = session()
    f.run()
    L = f.data.ledger
    r = L.runs.iloc[0]
    assert (len(L.runs), bool(r["current"]), r["rows"], r["known"], r["failed"]) == (1, True, 3, 2, 1)
    assert r["took"] >= 0 and r["when"] is not None
    assert L.read[["step", "changed since"]].values.tolist() == [["p", False]]
    c = L.columns.iloc[0]
    assert (c["column"], c["type"], c["certainty"], c["made"], c["from"]) == \
        ("f", "float", "observed", "made", ("p.temp",))
    assert L.rows["from"].tolist() == [("p[0]",), ("p[1]",), ("p[2]",)]
    assert L.calls[["call", "outcome"]].values.tolist() == [[0, "ok"], [1, "failed"], [2, "ok"]]
    assert L.calls["reads"].tolist()[1] == ("p[1].temp",)
    assert L.cells.values.tolist() == [[1, "f", "failed", "ValueError: too hot"]]
    assert L.history["kind"].tolist() == ["set", "output"]


def test_an_input_changed_says_why():
    k, w, f = session()
    f.run()
    w["p"] = pd.DataFrame({"temp": [10.0, 20.0, 20.0]})
    runs = f.data.ledger.runs
    assert runs["run"].tolist()[-1] == "plan"
    assert runs["stale because"].tolist()[0] == "input 'p''s data changed"
    assert f.data.ledger.read["changed since"].tolist() == [True]
    assert f.data.cell(1, "f").came_from == ("p[gone].temp",)        # its input row, gone: said


def test_narrowed_like_the_data():
    k, w, f = session()
    f.run()
    assert f[0:1].data.ledger.cells.empty
    assert f[1:3].data.ledger.calls["outcome"].tolist() == ["failed", "ok"]
    assert len(f[0:2].data.ledger.rows) == 2


def test_runs_survive_saving(tmp_path):
    from simple_steps_core.canonical.saving import load
    k, w, f = session()
    f.run()
    k.save(tmp_path)
    runs = load(tmp_path, tools=[to_f]).workflow["f"].data.ledger.runs
    assert runs["current"].tolist() == [True] and runs["took"].iloc[0] >= 0
