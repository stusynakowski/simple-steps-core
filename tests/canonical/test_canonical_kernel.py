"""A kernel on the new core: every state read off the workflow and the store
(model.md §8.1, SM; roadmap phase 3, foundation 1; hook 6)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical.kernel import Kernel

from simple_steps_core.canonical.workflow import Workflow
from simple_steps_core.canonical.kernel import MemoryStore
from simple_steps_core.canonical.run import Cancel

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402

CALLS: list = []


def to_f(temp_c: float) -> float:
    CALLS.append(temp_c)
    if temp_c > 100:
        raise ValueError("too hot")
    return temp_c * 9 / 5 + 32


def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs)


F = 'to_f[mod.calls.each_row()](temp_c=wf["p"]["t"])'
F_KEEP = 'to_f[mod.calls.each_row(), mod.output.keep_input()](temp_c=wf["p"]["t"])'


def kernel() -> Kernel:
    k = Kernel(Workflow(tools=[to_f, mean]))
    k.workflow["p"] = pd.DataFrame({"name": ["Ann", "Bob", "Cy"], "t": [10.0, 20.0, 30.0]})
    return k


def state(k, name):
    return k.state(name).state


# ── each state, read off the workflow and the store ─────────────────────────
def test_staged_then_completed_then_stale_with_its_reason():
    k = kernel()
    k.workflow["f"] = F
    assert state(k, "f") == "staged" and state(k, "p") == "completed"
    assert k.run("f").state == "completed"
    k.workflow.edit("p", lambda t: t.set_value(0, "t", 15.0))
    assert k.state("f").state == "stale" and k.state("f").reason == "input 'p''s data changed"
    k.workflow["f"] = F_KEEP
    assert k.state("f").reason == "the step changed"


def test_failed_cells_make_a_failed_step():
    k = kernel()
    k.workflow.edit("p", lambda t: t.set_value(0, "t", 200.0))
    k.workflow["f"] = F
    assert k.run("f").state == "failed"


def test_undo_is_free():
    k = kernel()
    k.workflow["f"] = F
    k.run("f")
    k.workflow["f"] = F_KEEP
    assert state(k, "f") == "stale"
    k.workflow["f"] = F
    n = len(CALLS)
    assert state(k, "f") == "completed" and k.run("f").state == "completed" and len(CALLS) == n


def test_run_makes_what_it_reads_current_first():
    k = kernel()
    k.workflow["f"] = F_KEEP
    k.workflow["g"] = 'mean[mod.input.nest("xs"), mod.calls.once()](xs=wf["f"]["f"])'
    assert state(k, "g") == "staged"
    assert k.run("g").state == "completed" and state(k, "f") == "completed"
    assert k.table("g").frame().to_dict("list") == {"g": [68.0]}


def test_a_step_reading_a_staged_step_is_planned_from_its_plan():
    k = kernel()
    k.workflow["f"] = F_KEEP
    k.workflow["g"] = 'mean[mod.input.nest("xs"), mod.calls.once()](xs=wf["f"]["nope"])'
    st_ = k.state("g")
    assert st_.state == "invalid" and "no column 'nope'" in str(st_.problems[0])


def test_the_empty_step_is_staged_and_nothing_reads_it():
    k = kernel()
    k.workflow["e"] = None
    assert state(k, "e") == "staged" and k.table("e").frame().to_dict("list") == {"e": ["empty"]}
    k.workflow["g"] = 'mean[mod.input.nest("xs"), mod.calls.once()](xs=wf["e"]["e"])'
    assert state(k, "g") == "invalid"


# ── picks held by identity, in the workflow ─────────────────────────────────
def test_a_pick_of_a_row_follows_it_and_its_text_shows_its_number_now():
    k = kernel()
    k.workflow["bob"] = 'to_f[mod.calls.each_row()](temp_c=wf["p"][1]["t"])'
    k.run("bob")
    k.workflow.edit("p", lambda t: t.insert_rows(0, pd.DataFrame({"name": ["Zed"], "t": [0.0]})))
    assert k.text("bob") == 'to_f[mod.calls.each_row()](temp_c=wf["p"][2]["t"])'
    k.run("bob")
    assert k.table("bob").frame().to_dict("list") == {"bob": [68.0]}


def test_a_sort_upstream_leaves_a_steps_spec_as_it_was():
    k = kernel()
    k.workflow["bob"] = 'to_f[mod.calls.each_row()](temp_c=wf["p"][1]["t"])'
    before = k._spec_id("bob")
    k.workflow.edit("p", lambda t: t.reorder([2, 1, 0]))
    assert k._spec_id("bob") == before


def test_a_pick_follows_a_renamed_column():
    k = kernel()
    k.workflow["f"] = F
    k.workflow.edit("p", lambda t: t.rename_column("t", "temp"))
    assert k.text("f") == 'to_f[mod.calls.each_row()](temp_c=wf["p"]["temp"])'
    assert k.run("f").state == "completed"


def test_a_pick_whose_row_is_gone_makes_the_step_invalid_saying_so():
    k = kernel()
    k.workflow["bob"] = 'to_f[mod.calls.each_row()](temp_c=wf["p"][1]["t"])'
    k.workflow.edit("p", lambda t: t.delete_rows([1]))
    s = k.state("bob")
    assert s.state == "invalid" and s.problems[0].condition == "ID1"


def test_data_replaced_keeps_the_table_and_a_key_matches_rows():
    k = Kernel(Workflow(tools=[to_f]))
    from simple_steps_core.canonical.table import Table
    k.workflow["p"] = Table.of(pd.DataFrame({"name": ["Ann", "Bob"], "t": [1.0, 2.0]}), key="name", id="P")
    k.workflow["bob"] = 'to_f[mod.calls.each_row()](temp_c=wf["p"][1]["t"])'
    k.workflow["p"] = pd.DataFrame({"name": ["Di", "Bob", "Ann"], "t": [9.0, 2.0, 1.0]})
    assert k.table("p").id == "P" and k.text("bob").startswith('to_f[mod.calls.each_row()](temp_c=wf["p"][1]')


# ── the run loop, the store ─────────────────────────────────────────────────
def test_a_cancelled_run_leaves_the_step_stale_saying_so():
    k = kernel()
    k.workflow["f"] = F
    cancel = Cancel()
    s = k.run("f", cancel=cancel, on_event=lambda e: cancel.cancel())
    assert s.state == "stale" and s.reason == "the last run was cancelled"
    assert k.run("f").state == "completed"


def test_the_store_is_a_part_that_can_be_swapped():
    class Counting(MemoryStore):
        puts = 0

        def put(self, record):
            Counting.puts += 1
            super().put(record)
    k = Kernel(Workflow(tools=[to_f]), store=Counting())
    k.workflow["p"] = pd.DataFrame({"t": [1.0]})
    k.workflow["f"] = F
    k.run("f")
    k.run("f")
    assert Counting.puts == 1


# ── the law: the order of edits never matters (L40c) ────────────────────────
EXPRS = [F, F_KEEP, 'to_f[mod.calls.each_row()](temp_c=wf["p"][0]["t"])',
         'mean[mod.input.nest("xs"), mod.calls.once()](xs=wf["p"]["t"])']


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.lists(st.one_of(
    st.tuples(st.just("expr"), st.sampled_from(["f", "g"]), st.sampled_from(EXPRS)),
    st.tuples(st.just("set"), st.integers(0, 2), st.sampled_from([5.0, 50.0, 500.0])),
    st.tuples(st.just("insert"), st.integers(0, 3), st.sampled_from([1.0, 2.0])),
    st.tuples(st.just("reorder"), st.just(0), st.just(0.0)),
    st.tuples(st.just("run"), st.sampled_from(["f", "g"]), st.just(0.0))), max_size=10))
def test_states_depend_only_on_the_workflow_and_the_store(actions):
    k = kernel()
    k.workflow["f"], k.workflow["g"] = F, F
    for kind, a, b in actions:
        if kind == "expr":
            k.workflow[a] = b
        elif kind == "set":
            k.workflow.edit("p", lambda t: t.set_value(min(a, len(t) - 1), "t", b))
        elif kind == "insert":
            k.workflow.edit("p", lambda t: t.insert_rows(min(a, len(t)), pd.DataFrame({"name": ["N"], "t": [b]})))
        elif kind == "reorder":
            k.workflow.edit("p", lambda t: t.reorder(list(range(len(t)))[::-1]))
        else:
            k.run(a)
    fresh = Kernel(Workflow(tools=[to_f, mean]), store=k.store)          # the same workflow and store
    fresh.workflow["p"] = k.table("p")
    for name in ("f", "g"):
        fresh.workflow[name] = k.expression(name)
    for name in ("p", "f", "g"):
        assert (fresh.state(name).state, fresh.state(name).reason) == \
            (k.state(name).state, k.state(name).reason), name


def test_two_steps_with_one_expression_are_each_their_own():
    # found porting the app's all-orchestrations (2026-12-01): a step's output column is
    # named after the step, so its name is part of its spec, and two steps never share a result
    import pandas as pd
    from simple_steps_core.canonical.kernel import Kernel
    from simple_steps_core.canonical.workflow import Workflow

    def scale(n: int) -> int:
        return n * 10
    k = Kernel(Workflow(tools=[scale]))
    k.workflow["p"] = pd.DataFrame({"n": [1, 2]})
    k.workflow["a"] = 'scale[mod.map()](wf["p"])'
    k.workflow["b"] = 'scale[mod.auto()](wf["p"])'                  # auto chooses map: the same expression
    k.run("a")
    assert k.state("b").state == "staged"
    k.run("b")
    assert list(k.table("b").frame().columns) == ["b"]


def test_a_failed_step_says_why():
    # the app's M12: the step's state summarises its cells' errors
    import pandas as pd
    from simple_steps_core.canonical.kernel import Kernel
    from simple_steps_core.canonical.workflow import Workflow

    def boom(x: float) -> float:
        raise RuntimeError("boom")
    k = Kernel(Workflow(tools=[boom]))
    k.workflow["p"] = pd.DataFrame({"x": [1.0, 2.0]})
    k.workflow["b"] = 'boom[mod.map()](wf["p"]["x"])'
    k.run("b")
    st = k.state("b")
    assert st.state == "failed" and st.reason == "2 of 2 cells failed: RuntimeError: boom"


def test_a_pick_on_a_step_that_hasn_t_run_says_its_column_is_unchecked():
    # the app's M12: never silent before the run either
    import pandas as pd
    from simple_steps_core.canonical.kernel import Kernel
    from simple_steps_core.canonical.workflow import Workflow

    def src() -> pd.DataFrame:
        return pd.DataFrame({"temp": [1.0]})

    def to_f(temp: float) -> float:
        return temp
    k = Kernel(Workflow(tools=[src, to_f]))
    k.workflow["r"] = "src[mod.source()]()"
    k.workflow["f"] = 'to_f[mod.calls.each_row(), mod.output.place("row")](temp=wf["r"]["tmp"])'
    st = k.state("f")
    assert st.state == "staged"
    assert any("'r' hasn't run" in w and "'tmp'" in w for w in st.warnings), st.warnings
    k.run("r")
    assert [p.condition for p in k.state("f").problems] == ["C2"]
