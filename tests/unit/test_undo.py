"""f.undo() / f.redo() (D44, D56; direction.md piece 6a): the sheet as it
was before its latest change, whatever the change; runs undone or cleared
are hidden, kept, and shown again by redo, never re-run. Nothing to undo:
nothing happens. Notes and structure are the workflow's (w.undo, piece 7)."""
from __future__ import annotations

import pandas as pd

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog, simple_step_tool

CALLS: list[float] = []


@simple_step_tool
def to_f(temp: float) -> float:
    """Celsius to Fahrenheit; refuses anything over 25."""
    CALLS.append(temp)
    if temp > 25:
        raise ValueError("too hot")
    return temp * 9 / 5 + 32


A = 'to_f[mod.map()](temp=wf["p"]["temp"])'
B = 'to_f[mod.map()](temp=wf["p"][0:2]["temp"])'


def session():
    CALLS.clear()
    k = Kernel(Catalog(tools=[to_f]))
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [10.0, 30.0, 20.0]})
    w["f"] = A
    return k, w, w["f"]


def values(f):
    return f.data.sheet["f"].tolist()


def test_the_owners_session():
    k, w, f = session()
    f.run()                                   # run A
    run_a = values(f)
    w["f"] = B
    f.run()                                   # run B
    run_b = values(f)
    calls = len(CALLS)

    f.undo()                                  # before run B: expression B, run A shown stale
    assert "[0:2]" in f.expression.text and f.status == "stale"
    assert f.status.why == "the step changed" and values(f) == run_a
    f.undo()                                  # before the set: expression A, run A at once
    assert "[0:2]" not in f.expression.text
    assert f.status == "failed" and values(f) == run_a
    f.redo()                                  # expression B, run A shown stale
    assert "[0:2]" in f.expression.text and f.status == "stale"
    f.redo()                                  # run B again
    assert f.status == "failed" and values(f) == run_b and len(run_b) == 2
    assert len(CALLS) == calls                # nothing re-run
    f.clear()
    assert f.status == "staged"
    f.undo()                                  # the clear undone: run B back
    assert f.status == "failed" and values(f) == run_b and len(run_b) == 2
    assert len(CALLS) == calls
    kinds = [e.kind for e in f.history]
    assert kinds[-6:] == ["undo", "undo", "redo", "redo", "clear", "undo"]


def test_nothing_to_undo_is_quiet():
    k, w, f = session()
    assert f.undo() == "staged" and f.redo() == "staged"     # its first set is the workflow's
    f.run()
    f.undo()
    assert f.undo() == "staged"                               # nothing more: nothing happens


def test_a_new_change_ends_redo():
    k, w, f = session()
    f.run()
    f.undo()
    w["f"] = B
    assert f.redo() == "staged" and "[0:2]" in f.expression.text     # nothing to redo: as it is


def test_running_an_undone_run_shows_it_again_without_calling():
    k, w, f = session()
    f.run()
    calls = len(CALLS)
    f.undo()
    assert f.status == "staged"
    f.run()
    assert f.status == "failed" and len(CALLS) == calls       # the run undone, shown again


def test_refresh_is_one_change_and_calls_again():
    k, w, f = session()
    f.run()
    calls = len(CALLS)
    f.refresh()
    assert len(CALLS) == calls + 3
    f.undo()                                                  # back to the run before it
    assert f.status == "failed" and [e.kind for e in f.history][-2:] == ["refresh", "undo"]


def test_notes_are_not_a_steps_undo():
    k, w, f = session()
    f.run()
    f.notes = "mine"
    f.undo()                                                  # undoes the run, not the notes
    assert f.notes == "mine" and f.status == "staged"


def test_data_edited_is_undone_with_its_run():
    k, w, f = session()
    p = w["p"]
    p_before = p.data.sheet["temp"].tolist()
    f.run()
    w["p"] = pd.DataFrame({"temp": [1.0, 2.0, 3.0]})
    assert f.status == "stale"
    p.undo()
    assert p.data.sheet["temp"].tolist() == p_before
    assert f.status == "failed"                               # what it read is back: current again


def test_a_cell_edit_is_undone_too():
    """Found 2026-12-22: ``w.edit`` (a cell of a data step) wasn't in the
    step's undo, though D44 lists "data edited"."""
    k, w, f = session()
    p = w["p"]
    f.run()
    shown = values(f)
    CALLS.clear()
    w.edit("p", lambda t: t.set_value(0, "temp", 99.0))
    f.run()
    assert p.undo() == "completed" and p.data.sheet["temp"].tolist() == [10.0, 30.0, 20.0]
    assert f.status != "stale" and values(f) == shown              # its run kept: shown, not re-run
    assert p.redo() == "completed" and p.data.sheet["temp"].tolist()[0] == 99.0


def test_the_undo_limit():
    import pytest
    CALLS.clear()
    k = Kernel(Catalog(tools=[to_f]), undo_limit=2)
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [10.0, 20.0]})
    w["f"] = A
    f = w["f"]
    f.run()                                     # run 1
    f.clear()                                   # run 1 hidden
    f.run()                                     # the same work: run 1 shown again (2 changes kept)
    assert len(k.store.all()) == 1
    f.refresh()                                 # run 2; the oldest change (the first run) falls off
    f.clear()                                   # run 2 hidden; then the clear's chain is full
    f.refresh()                                 # run 3: run 1 can't be shown again by any change left
    serials = sorted(r.serial for r in k.store.all())
    assert len(serials) == 2                    # run 1 deleted; runs 2 and 3 kept
    f.undo(); f.undo()
    assert f.undo() == f.status                 # past the limit: nothing happens (D56)
    with pytest.raises(ValueError, match="undo_limit"):
        Kernel(Catalog(tools=[to_f]), undo_limit=-1)


def test_the_default_limit_is_100():
    k, w, f = session()
    assert k.undo_limit == 100
    for _ in range(105):
        f.clear()
    assert len(k._chains[f.identity]) == 100
