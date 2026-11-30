"""core.take on the new core, against take.md (TK13–TK26)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical import Literal, Pick, core, mod
from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.canonical.workflow import Workflow
from simple_steps_core.canonical.rows import Col, Test
from simple_steps_core.canonical.run import run
from simple_steps_core.canonical.table import CellId, CellState, Table, hold, resolve

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402

V = Table.of(pd.DataFrame({"name": ["Ann", "Bob", "Ann", "Cy", "Bob"],
                           "age": [70.0, 40.0, 70.0, None, 41.0],
                           "seen": [3, 1, 5, 2, 4], "tags": [[1], [2], [3], [4], [5]],
                           "mixed": pd.Series([1, "a", 2, "b", 3], dtype=object)}), id="V")


def take(**settings_):
    return core.take[mod.calls.once()](**{"table": Pick("v"), **settings_})


def took(e, table=V):
    r = run(e, {"v": table}, "s")
    assert r.output is not None, r.problems
    return r


def frame(r, *cols):
    f = r.output.frame()
    return f[list(cols)].to_dict("list") if cols else f.to_dict("list")


def problem(e) -> str:
    r = run(e, {"v": V}, "s")
    assert r.output is None
    return r.problems[0].condition


def test_a_pick_of_columns_and_rows():
    r = took(core.take[mod.calls.once()](table=Pick("v", slice(1, 3), ("name", "seen"))))
    assert frame(r) == {"name": ["Bob", "Ann"], "seen": [1, 5]}


def test_tk13_tk14_sort_by_columns_ties_keep_their_order():
    assert frame(took(take(sort=["name"])), "name", "seen") == {
        "name": ["Ann", "Ann", "Bob", "Bob", "Cy"], "seen": [3, 5, 1, 4, 2]}
    assert frame(took(take(sort=["name", "seen"], descending=["seen"])), "seen") == {
        "seen": [5, 3, 4, 1, 2]}


def test_tk15_gaps_go_last_either_way():
    assert frame(took(take(sort=["age"], descending=True)), "name")["name"][-1] == "Cy"
    assert frame(took(take(sort=["age"])), "name")["name"][-1] == "Cy"


def test_tk18_tk19_distinct_keeps_the_first_row_of_each_value():
    assert frame(took(take(distinct=["name"])), "name", "seen") == {
        "name": ["Ann", "Bob", "Cy"], "seen": [3, 1, 2]}
    t = Table.of(pd.DataFrame({"k": pd.Series([None, 1, None, 1], dtype=object), "i": [0, 1, 2, 3]}), id="V")
    assert frame(took(take(distinct=["k"]), t), "i") == {"i": [0, 1]}          # None a value of its own
    assert frame(took(take(distinct=True), t), "i") == {"i": [0, 1, 2, 3]}     # True: all columns


def test_sort_then_distinct_is_the_latest_per_patient():
    r = took(take(sort=["seen"], descending=["seen"], distinct=["name"]))
    assert frame(r, "name", "seen") == {"name": ["Ann", "Bob", "Cy"], "seen": [5, 4, 2]}


def test_tk9_undecided_rows_dropped_and_said_or_kept_marked_maybe():
    cond = Pick("v", Test(Col("age"), ">", 60))
    r = took(core.take[mod.calls.once()](table=cond))
    assert frame(r, "name") == {"name": ["Ann", "Ann"]} and "dropped" in r.warnings[0]
    r = took(core.take[mod.calls.once()](table=cond, undecided="keep"))
    o = r.output
    assert frame(r, "name") == {"name": ["Ann", "Ann", "Cy"]}
    assert o.state(o.cell(2, "name")).state == "maybe" and "kept" in r.warnings[0]


def test_no_value_changes_each_cell_its_input_cell_with_its_state():
    t = V.with_states({V.cell(1, "seen"): CellState("failed", "x")})
    r = took(take(sort=["seen"]), t)
    o = r.output
    assert o.state(o.cell(0, "seen")) == CellState("failed", "x")          # Bob's, sorted first
    assert o.came_from(o.cell(0, "seen")) == (CellId("V", 1, 2),)


def test_the_expression_conditions():
    assert problem(core.take[mod.calls.each_row()](table=Pick("v"))) == "TK26"
    assert problem(take(sort=["nope"])) == "TK23"
    assert problem(take(sort=["name", "name"])) == "TK24"
    assert problem(take(sort=["name"], descending=["seen"])) == "TK13"
    assert problem(take(sort=["mixed"])) == "TK16"
    assert problem(take(sort=["tags"])) == "TK17"
    assert problem(take(distinct=["tags"])) == "TK20"
    assert problem(take(undecided="maybe")) == "RF8"
    assert problem(take(order=["name"])) == "RF3"
    assert problem(core.take[mod.calls.once()](sort=["name"])) == "R7"


def test_its_text_and_its_kernel():
    k = Kernel(Workflow())
    k.workflow["v"] = V.frame()[["name", "seen"]]
    k.workflow["latest"] = ('core.take[mod.calls.once()](table=wf["v"], sort=["seen"], '
                   'descending=["seen"], distinct=["name"])')
    assert k.run("latest").state == "completed"
    assert k.text("latest") == ('core.take[mod.calls.once()](table=wf["v"], sort=["seen"], '
                                'descending=["seen"], distinct=["name"])')


def test_a_taken_row_keeps_its_id_across_a_rerun():
    first = took(take(sort=["seen"])).output
    held = hold(Pick("s", 0, "name"), first)                                   # Bob, seen 1
    edited = V.insert_rows(0, pd.DataFrame({"name": ["Zed"], "age": [1.0], "seen": [9], "tags": [[0]],
                                            "mixed": [0]}))
    second = run(take(sort=["seen"]), {"v": edited}, "s", previous=first).output
    r = resolve(held, second)
    assert second.frame().at[r.pick.rows, "name"] == "Bob"


# ── the property: a take is its plan, sorted, distinct ──────────────────────
@st.composite
def take_cases(draw):
    n = draw(st.integers(0, 6))
    table = Table.of(pd.DataFrame({
        "a": [draw(st.integers(0, 3)) for _ in range(n)],
        "b": [draw(st.one_of(st.none(), st.floats(0, 5))) for _ in range(n)],
        "c": [draw(st.sampled_from(["x", "y"])) for _ in range(n)]}), id="V")
    cols = ["a", "b", "c"]
    sort = draw(st.lists(st.sampled_from(cols), unique=True, max_size=3))
    s = {}
    if sort:
        s["sort"] = sort
        if draw(st.booleans()):
            s["descending"] = draw(st.lists(st.sampled_from(sort), unique=True, min_size=1))
    if draw(st.booleans()):
        s["distinct"] = draw(st.one_of(st.just(True), st.lists(st.sampled_from(cols), unique=True, min_size=1)))
    rows = draw(st.sampled_from([None, Test(Col("b"), ">", 2.0), Test(Col("c"), "==", "x")]))
    if rows is not None and draw(st.booleans()):
        s["undecided"] = "keep"
    return core.take[mod.calls.once()](table=Pick("v", rows), **s), table, s


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(take_cases())
def test_every_take_conforms_to_its_plan_sorted_and_distinct(case):
    e, table, s = case
    r = run(e, {"v": table}, "s")
    assert r.output is not None and r.problems == (), r.problems
    f = r.output.frame()
    for a, b in zip(f.itertuples(index=False), list(f.itertuples(index=False))[1:]):
        for c in s.get("sort", []):                          # sorted by the keys, in order
            x, y = getattr(a, c), getattr(b, c)
            if pd.isna(x) or pd.isna(y):
                assert not pd.isna(x) or pd.isna(y)           # gaps last
                break
            if x != y:
                assert (x > y) if c in s.get("descending", []) else (x < y)
                break
    if "distinct" in s:
        by = ["a", "b", "c"] if s["distinct"] is True else s["distinct"]
        keys = [tuple("gap" if pd.isna(v) else v for v in row) for row in f[by].itertuples(index=False)]
        assert len(keys) == len(set(keys))
