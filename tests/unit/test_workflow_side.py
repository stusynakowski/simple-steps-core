"""The workflow's side (direction.md piece 7a): w.history, w.notes, w.at,
w.check (records nothing), w.run() carrying on past a failure (D50)."""
from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog, simple_step_tool


@simple_step_tool
def to_f(temp: float) -> float:
    """Celsius to Fahrenheit; refuses anything over 25."""
    if temp > 25:
        raise ValueError("too hot")
    return temp * 9 / 5 + 32


@simple_step_tool
def half(x: float) -> float:
    return x / 2


def session():
    k = Kernel(Catalog(tools=[to_f, half]))
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [10.0, 30.0, 20.0]})
    w["f"] = 'to_f[mod.map()](temp=wf["p"]["temp"])'
    w["g"] = 'half[mod.map()](x=wf["f"]["f"])'
    return k, w


def test_run_carries_on_and_says_why():
    k, w = session()
    r = w.run()
    assert [str(s) for s in r.statuses] == ["completed", "failed", "failed"]
    assert r["g"].why == "1 of 3 cells blocked: input cell failed" or "blocked" in r["g"].why
    # g ran on the cells that worked (D50, owner: "run cells that did work")
    assert w["g"].data.sheet["g"].tolist()[0] == 25.0 and w["g"].data.cell(1, "g").state == "blocked"
    assert "f: failed" in repr(r) and "g: failed" in repr(r)


def test_a_step_reading_an_invalid_one_can_t_run():
    k, w = session()
    w["h"] = 'half[mod.map()](x=wf["nowhere"]["x"])'
    r = w.run()
    assert r["h"] == "invalid" and r["f"] == "failed"          # carried on past it


def test_history_is_the_whole_story():
    k, w = session()
    w.run()
    w.rename("g", "h")
    h = w.history
    assert h["kind"].tolist() == ["set", "set", "set", "output", "output", "rename"]
    assert h["step"].tolist() == ["p", "f", "h", "f", "h", "h"]       # each step by its name now
    assert h["detail"].tolist()[-1] == "w.rename('g', 'h')"
    assert h[h["kind"] == "output"]["current"].tolist() == [True, True]


def test_notes_and_at():
    k, w = session()
    w.notes = "# the ward"
    assert w.notes == "# the ward" and w.history["kind"].tolist()[-1] == "notes"
    assert w.at(1).name == "f" and w.at(-1).name == "g"
    with pytest.raises(IndexError, match="3 steps"):
        w.at(3)


def test_check_records_nothing():
    k, w = session()
    version, steps, history = w.version, w.steps, len(w.history)
    c = w.check('half[mod.map()](x=wf["p"]["temp"])')
    assert c.status == "staged" and "half[" in c.expression.text
    assert list(c.sheet.columns) == ["_check"] and len(c.sheet) == 3
    assert (w.version, w.steps, len(w.history)) == (version, steps, history)
    w["q"] = 'half[mod.map()](x=wf["p"]["temp"])'
    assert w["q"].identity == "s4"                              # no identity used up


def test_workflow_notes_are_saved(tmp_path):
    from simple_steps_core.canonical.saving import load
    k, w = session()
    w.notes = "kept"
    k.save(tmp_path)
    assert load(tmp_path, tools=[to_f, half]).workflow.notes == "kept"
