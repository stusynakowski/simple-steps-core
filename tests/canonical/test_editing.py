"""Editing a workflow (the app's M7; owner, 2026-12-01: "make these methods in
the workflow object"): insert, move, remove, rename, each kept valid and
logged, with 1.x's refusals."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf


@simple_step_tool
def double(n: int) -> int:
    return 2 * n


def chain():
    k = Kernel(tools=[double])
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1, 2]})
    w["d"] = double[mod.map()](wf["p"])
    w["e"] = double[mod.calls.each_row(), mod.output.place("row")](n=wf["d"]["d"])
    return k, w


def test_insert_at_a_position_never_before_what_it_reads():
    k, w = chain()
    w.insert(1, "q", pd.DataFrame({"n": [9]}))
    assert w.steps == ("p", "q", "d", "e")
    with pytest.raises(ValueError, match="cannot insert 'x' at position 0: it reads 'p'"):
        w.insert(0, "x", double[mod.map()](wf["p"]))
    with pytest.raises(ValueError, match="'d' already exists"):
        w.insert(0, "d", pd.DataFrame({"n": [1]}))
    assert w.history.iloc[-1]["kind"] == "insert" and w.history.iloc[-1]["step"] == "q"


def test_move_never_puts_a_step_before_what_it_reads():
    k, w = chain()
    w["z"] = pd.DataFrame({"n": [0]})
    w.move("z", 0)
    assert w.steps == ("z", "p", "d", "e")
    with pytest.raises(ValueError, match="cannot move 'e' to position 1: 'e' reads 'd'"):
        w.move("e", 1)
    assert w.history.iloc[-1]["kind"] == "move"


def test_remove_refuses_while_read_and_forced_its_readers_say_so():
    k, w = chain()
    with pytest.raises(ValueError, match="cannot remove 'd': 'e' reads it"):
        w.remove("d")
    del w["e"]
    assert w.steps == ("p", "d")
    w["e"] = double[mod.calls.each_row(), mod.output.place("row")](n=wf["d"]["d"])
    w.remove("d", force=True)
    assert w.steps == ("p", "e") and k._state("e").state == "invalid"
    assert "'d'" in str(k._state("e").problems[0])
    assert w.history["kind"].tolist()[-3:] == ["remove", "set", "remove"]


def test_rename_rewrites_every_pick_that_reads_it():
    k, w = chain()
    w["e"].run()
    w.rename("d", "dd")
    assert w.steps == ("p", "dd", "e")
    assert 'wf["dd"]["dd"]' in w["e"].expression.text
    assert w["e"].run().step == "completed" and w["e"].data.sheet["e"].tolist() == [4, 8]
    assert list(w["dd"].data.sheet.columns) == ["dd"]                 # its column is named after it
    with pytest.raises(ValueError, match="'e' already exists"):
        w.rename("p", "e")
    changes = w.history[w.history["kind"] != "output"]                 # the runs since aside
    assert changes.iloc[-1]["kind"] == "rename" and changes.iloc[-1]["step"] == "dd"


import sys  # noqa: E402
from pathlib import Path  # noqa: E402

from hypothesis import given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402

edit = st.one_of(
    st.tuples(st.just("insert"), st.integers(0, 6), st.sampled_from(["x", "y"]), st.sampled_from(["p", "d"])),
    st.tuples(st.just("move"), st.sampled_from(["p", "d", "e", "x", "y"]), st.integers(-3, 3)),
    st.tuples(st.just("remove"), st.sampled_from(["p", "d", "e", "x", "y"]), st.booleans()),
    st.tuples(st.just("rename"), st.sampled_from(["p", "d", "e", "x", "y"]),
              st.sampled_from(["p2", "d2", "e2", "q"])))


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.lists(edit, max_size=6))
def test_any_edits_give_the_workflow_written_fresh_in_its_order(edits):
    k, w = chain()
    for e in edits:
        try:
            if e[0] == "insert":
                w.insert(e[1], e[2], double[mod.map()](wf[e[3]]))
            elif e[0] == "move":
                w.move(e[1], e[2])
            elif e[0] == "remove":
                w.remove(e[1], force=e[2])
            else:
                w.rename(e[1], e[2])
        except (ValueError, KeyError, IndexError):
            pass                                              # refused: the workflow as it was
    fresh = Kernel(tools=[double])
    for name in w.steps:
        text = w._text(name)
        fresh.workflow[name] = (w._steps[name].data.frame() if text is None or w._steps[name].data
                                is not None else text)
    assert fresh.workflow.steps == w.steps
    for name in w.steps:
        assert fresh.workflow._text(name) == w._text(name), name
        a, b = k._run(name), fresh._run(name)
        assert a.state == b.state, (name, a, b)
        if a.state == "completed":
            pd.testing.assert_frame_equal(k._table(name).frame(), fresh._table(name).frame())
