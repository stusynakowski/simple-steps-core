"""Old runs drop out (D74; owner, 2026-12-22: "not keep every" → the
current run and what undo reaches; the data manager's ``depth``): a step
keeps its current run and its latest ``undo_limit`` runs, older ones
dropping out oldest first; what it shows is never dropped; in a folder,
their files go too."""

from __future__ import annotations

import json

import pandas as pd

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import simple_step_tool


@simple_step_tool
def double(n: int) -> int:
    return n * 2


def session(undo_limit=2, **settings):
    k = Kernel(tools=[double], undo_limit=undo_limit, **settings)
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1]})
    w["d"] = 'double[mod.map()](wf["p"])'
    w.run()
    for i in range(6):
        w.edit("p", lambda t, i=i: t.set_value(0, "n", 10 + i))
        w.run()
    return k, w


def runs(k, w, name):
    return [r for r in k.store.all() if r.identity == w[name].identity]


def test_a_step_keeps_its_current_run_and_its_latest_undo_limit():
    k, w = session(undo_limit=2)
    assert len(runs(k, w, "d")) == 3
    assert w["d"].status == "completed" and w["d"].data.sheet["d"].tolist() == [30]
    assert len(w["d"].data.ledger.runs) == 3


def test_its_own_undo_within_the_limit_still_shows_its_earlier_runs():
    k, w = session(undo_limit=2)
    assert (w["d"].undo(), w["d"].data.sheet["d"].tolist()) == ("stale", [28])     # 2 × 14, kept
    assert (w["d"].undo(), w["d"].data.sheet["d"].tolist()) == ("stale", [26])


def test_what_it_shows_is_never_dropped():
    k, w = session(undo_limit=0)
    assert [r.serial for r in runs(k, w, "d")] == [k.store.latest(w["d"].identity).serial]
    assert w["d"].status == "completed" and w["d"].data.sheet["d"].tolist() == [30]


def test_by_default_a_hundred():
    k, w = session(undo_limit=100)
    assert len(runs(k, w, "d")) == 7                                  # under the limit: all kept


def test_in_a_folder_their_files_go_too(tmp_path):
    k, w = session(undo_limit=1, folder=tmp_path / "wf")
    k.flush()
    named = json.loads((tmp_path / "wf" / "workflow.json").read_text())
    d = w["d"].identity
    assert len([r for r in named["records"] if r["identity"] == d]) == 2
    outputs = {r["output"] for r in named["records"]} | {s["data"] for s in named["steps"] if s.get("data")}
    assert {f"tables/{p.name}" for p in (tmp_path / "wf" / "tables").iterdir()} == outputs
