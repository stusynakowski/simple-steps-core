"""w.undo() / w.redo() (D44, D56, D57; direction.md piece 7b): the
workflow's own actions, never a step's own changes; quiet when there is
nothing to undo, or when it would take away a step others read."""
from __future__ import annotations

import pandas as pd

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog, simple_step_tool

CALLS: list = []


@simple_step_tool
def half(x: float) -> float:
    CALLS.append(x)
    return x / 2


def session():
    CALLS.clear()
    k = Kernel(Catalog(tools=[half]))
    w = k.workflow
    w["p"] = pd.DataFrame({"x": [2.0, 4.0]})
    w["f"] = 'half[mod.map()](x=wf["p"]["x"])'
    w["g"] = 'half[mod.map()](x=wf["f"]["f"])'
    w.run()
    return k, w


def test_rename_undone_keeps_the_runs():
    k, w = session()
    calls = len(CALLS)
    w.rename("g", "h")
    w.undo()
    assert w.steps == ("p", "f", "g") and w["g"].status == "completed"
    w.redo()
    assert w.steps == ("p", "f", "h") and w["h"].status == "completed"
    assert len(CALLS) == calls                                   # nothing re-run


def test_remove_undone_brings_it_back_with_its_runs():
    k, w = session()
    w.section("s", first="f", last="g")
    identity, calls = w["g"].identity, len(CALLS)
    w.remove("g")
    w.undo()
    assert w.steps == ("p", "f", "g") and w["g"].identity == identity
    assert {n: list(x.steps) for n, x in w.sections.items()} == {"s": ["f", "g"]}
    assert w["g"].status == "completed" and w["g"].data.sheet["g"].tolist() == [0.5, 1.0]
    assert len(CALLS) == calls


def test_move_notes_sections():
    k, w = session()
    w["q"] = pd.DataFrame({"x": [1.0]})
    w.move("q", 0)
    w.undo()
    assert w.steps == ("p", "f", "g", "q")
    w.notes = "x"
    w["f"].notes = "y"
    w.undo()
    assert w["f"].notes == "" and w.notes == "x"
    w.undo()
    assert w.notes == ""
    w.section("s", first="f", last="g")
    w.undo()
    assert w.sections == {}
    w.redo()
    assert {n: list(x.steps) for n, x in w.sections.items()} == {"s": ["f", "g"]}


def test_undoing_an_add():
    k, w = session()
    w["h"] = 'half[mod.map()](x=wf["g"]["g"])'
    identity = w["h"].identity
    w.undo()
    assert w.steps == ("p", "f", "g")
    w.redo()
    assert w.steps == ("p", "f", "g", "h") and w["h"].identity == identity


def test_quiet_when_others_read_it():
    k, w = session()
    w["q"] = pd.DataFrame({"x": [1.0]})
    w["f"] = 'half[mod.map()](x=wf["q"]["x"])'              # f now reads q: a step's change
    w.undo()                                                 # adding q would take it from f
    assert "q" in w.steps and "wf[\"q\"]" in w["f"].expression.text
    w["f"].undo()                                            # f's own undo first
    w.undo()
    assert "q" not in w.steps


def test_never_a_steps_own_change():
    k, w = session()
    w.rename("g", "h")
    w["f"].refresh()                                         # f's change, later than the rename
    w.undo()                                                 # undoes the rename only
    assert w.steps == ("p", "f", "g") and [e.kind for e in w["f"].history][-1] == "refresh"


def test_nothing_to_undo_is_quiet():
    k = Kernel(Catalog(tools=[half]))
    w = k.workflow
    w.undo()
    w.redo()
    assert w.steps == ()


def test_an_undo_is_recorded_once():
    k, w = session()
    w.rename("g", "h")
    v = w.version
    w.undo()
    assert w.version == v + 1 and w.history["kind"].tolist()[-1] == "undo"
