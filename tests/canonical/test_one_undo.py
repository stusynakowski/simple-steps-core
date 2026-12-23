"""One undo, as a spreadsheet's Ctrl-Z (owner, 2026-12-22): ``k.undo()``
takes back the last thing done anywhere, a cell typed, a run, a step added;
everything one message or call did, together. ``k.redo()`` does it again
until a new change. ``f.undo()`` and ``w.undo()`` stay as they are (D57);
``Undo`` with no step is ``k.undo()``, ``only="workflow"`` the workflow's.
Pasted rows line up by column name."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.canonical.messages import AddStep, Redo, Run, SetCell, Undo
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf


@simple_step_tool
def double(temp: float) -> float:
    return temp * 2


def session():
    k = Kernel(tools=[double])
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [10.0, 30.0]})
    w["d"] = double[mod.map()](wf["p"]["temp"])
    w.run()
    return k, w


def temps(w):
    return w["p"].data.sheet["temp"].tolist()


def test_undo_takes_back_the_last_thing_done_whatever_it_was():
    k, w = session()
    w["p"][0]["temp"] = 40.0
    w.run()
    assert k.undo() and w["d"].status == "stale"            # the run
    assert k.undo() and temps(w) == [10.0, 30.0]             # the cell typed
    assert w["d"].status == "completed" and w.steps == ("p", "d")


def test_redo_does_it_again():
    k, w = session()
    w["p"][0]["temp"] = 40.0
    w.run()
    k.undo(), k.undo()
    assert k.redo() and temps(w) == [40.0, 30.0]
    assert k.redo() and w["d"].data.sheet["d"].tolist() == [80.0, 60.0]
    assert not k.redo()


def test_a_new_change_ends_redo():
    k, w = session()
    w["p"][0]["temp"] = 40.0
    k.undo()
    w["p"][1]["temp"] = 5.0
    assert not k.redo() and temps(w) == [10.0, 5.0]


def test_a_step_added_is_taken_back():
    k, w = session()
    w["e"] = double[mod.map()](wf["d"]["d"])
    k.undo()
    assert w.steps == ("p", "d")


def test_one_run_of_everything_is_one_undo():
    k, w = session()
    w["e"] = double[mod.map()](wf["d"]["d"])
    w["p"][0]["temp"] = 40.0
    w.run()                                                  # d and e both run
    k.undo()
    assert w["d"].status == "stale" and w["e"].status == "staged"     # e had never run


def test_nothing_to_undo_does_nothing_quietly():
    k = Kernel()
    assert k.undo() is False and k.redo() is False


def test_the_step_and_workflow_undos_stay():
    k, w = session()
    w["p"][0]["temp"] = 40.0
    w.undo()                                                 # the workflow's own: adding d (D57)
    assert w.steps == ("p",) and temps(w) == [40.0, 30.0]


def test_by_message():
    k, w = session()
    k.handle(SetCell(w.version, w["p"].identity, 0, "temp", 40.0))
    k.handle(Run())
    k.handle(Undo(w.version))
    k.handle(Undo(w.version))
    assert temps(w) == [10.0, 30.0]
    k.handle(Redo(w.version))
    assert temps(w) == [40.0, 30.0]
    k.handle(AddStep(w.version, "e", 'double[mod.map()](wf["d"]["d"])'))
    k.handle(SetCell(w.version, w["p"].identity, 1, "temp", 1.0))
    k.handle(Undo(w.version, only="workflow"))               # the workflow's: adding e
    assert w.steps == ("p", "d") and temps(w) == [40.0, 1.0]


def test_pasted_rows_line_up_by_name():
    k, w = session()
    w.edit("p", lambda t: t.insert_rows(len(t), pd.DataFrame({"temp": [5.0]})))
    assert temps(w) == [10.0, 30.0, 5.0]
    w["q"] = pd.DataFrame({"temp": [1.0], "city": ["z"]})
    w.edit("q", lambda t: t.insert_rows(1, pd.DataFrame({"city": ["a"], "temp": [2.0]})))
    assert w["q"].data.sheet.values.tolist() == [[1.0, "z"], [2.0, "a"]]
    with pytest.raises(ValueError, match="the table's columns"):
        w.edit("q", lambda t: t.insert_rows(1, pd.DataFrame({"town": ["a"], "temp": [2.0]})))
