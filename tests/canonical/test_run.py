"""Running an expression: each cell's state and lineage, the run loop's
hooks, and the output checked against its plan (roadmap phase 3:
foundation 4, hooks 5 and 7)."""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path
from typing import NamedTuple

import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical import Group, Literal, Pick, Resource, Tool, Window, mod
from simple_steps_core.canonical.run import Cancel, convert, run
from simple_steps_core.canonical.table import CellId, CellState, Table

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402


class LoHi(NamedTuple):
    lo: int
    hi: int


@dataclasses.dataclass
class Span:
    lo: float
    hi: float


def to_f(temp_c: float, offset: float = 0.0) -> float:
    if temp_c > 100:
        raise ValueError("too hot")
    return temp_c * 9 / 5 + 32 + offset


def lohi(x: int) -> LoHi:
    return LoHi(x, x + 10)


def span(x: int) -> Span:
    return Span(float(x), float(x) + 1.0)


def parts(name: str) -> list[str]:
    return [] if name == "" else str(name).split("-")


def counts(name: str) -> dict[str, int]:
    return {c: 1 for c in str(name)}


def mean(xs: list[float]) -> float:
    present = [v for v in xs if v is not None]
    return float(sum(present) / len(present)) if present else 0.0


def hot(temp: float | None) -> bool | None:
    return None if temp is None else temp > 50


def strict_hot(temp: float) -> bool:
    return None if temp == 30.0 else temp > 50          # breaks its promise on 30


def liar(x: int) -> int:
    return "not an int"


def flaky_factory():
    seen = {"n": 0}

    def flaky(x: int) -> int:
        seen["n"] += 1
        if seen["n"] % 2:
            raise RuntimeError("try again")
        return x
    return flaky


def with_llm(x: int, llm: object) -> str:
    return f"{llm}:{x}"


P = Table.of(pd.DataFrame({"ward": ["a", "b", "a", "b"], "t": [10.0, None, 200.0, 30.0],
                           "n": [1, 2, 3, 4], "name": ["a-b", "", "c", "d"]}), id="P")
INPUTS = {"p": P}
T, N, WARD, NAME = (Pick("p", columns=c) for c in ("t", "n", "ward", "name"))


def ran(e, **kw):
    r = run(e, INPUTS, "s", **kw)
    assert not [p for p in r.problems if p.condition == "PL1"], r.problems
    return r


def frame(r) -> dict:
    return r.output.frame().to_dict("list")


def states(r) -> dict:
    o = r.output
    return {(o.row_number(c.row), o.name_of(c.column)): s.state for c, s in o.states.items()}


# ── each row ────────────────────────────────────────────────────────────────
def test_each_row_a_cell_per_row_its_failures_kept_with_reasons():
    r = ran(Tool.of(to_f)[mod.calls.each_row()](temp_c=T))
    assert frame(r)["s"][0] == 50.0 and frame(r)["s"][3] == 86.0
    o = r.output
    assert o.state(o.cell(1, "s")) == CellState("failed", "a gap into temp_c, which isn't Optional (R12)",
                                                (CellId("P", 1, 1),))
    assert o.state(o.cell(2, "s")).reason == "ValueError: too hot"
    assert r.calls == 3                                  # no call for the gap


def test_a_literal_and_a_resource():
    r = ran(Tool.of(to_f)[mod.calls.each_row()](temp_c=N, offset=Literal(1.0)))
    assert frame(r)["s"] == [34.8, 36.6, 38.4, 40.2]
    r = run(Tool.of(with_llm)[mod.calls.each_row()](x=N, llm=Resource("llm")), INPUTS, "s",
            resources={"llm": "fake"})
    assert frame(r)["s"][0] == "fake:1"
    missing = run(Tool.of(with_llm)[mod.calls.each_row()](x=N, llm=Resource("llm")), INPUTS, "s")
    assert missing.output is None and missing.problems[0].condition == "RN1"


def test_a_tool_that_breaks_its_declared_type_fails_its_cell():
    r = ran(Tool.of(liar)[mod.calls.each_row()](x=N))
    assert set(states(r).values()) == {"failed"} and "isn't int" in r.output.states[
        r.output.cell(0, "s")].reason


def test_keep_input_and_lineage_per_cell():
    r = ran(Tool.of(to_f)[mod.calls.each_row(), mod.output.keep_input()](temp_c=N))
    o = r.output
    assert list(o.names) == ["ward", "t", "n", "name", "s"]
    assert o.came_from(o.cell(2, "s")) == (CellId("P", 2, 2),)          # n of row 2
    assert o.came_from(o.cell(2, "ward")) == (CellId("P", 2, 0),)


def test_a_input_failed_cell_blocks_the_call_naming_it():
    p = P.with_states({P.cell(0, "n"): CellState("failed", "bad n")})
    r = run(Tool.of(lohi)[mod.calls.each_row()](x=N), {"p": p}, "s")
    o = r.output
    assert o.state(o.cell(0, "s")).state == "blocked"
    assert o.state(o.cell(0, "s")).came_from == (CellId("P", 0, 2),)


# ── groups, scopes ──────────────────────────────────────────────────────────
def test_each_group_a_row_per_group_its_lineage_its_groups_cells():
    r = ran(Tool.of(mean)[mod.input.nest("xs", over="group"), mod.calls.each_group(by=WARD)](xs=T))
    assert frame(r) == {"ward": ["a", "b"], "s": [105.0, 30.0]}
    o = r.output
    assert o.came_from(o.cell(0, "s")) == (CellId("P", 0, 1), CellId("P", 2, 1))
    assert o.came_from(o.cell(1, "ward")) == (CellId("P", 1, 0), CellId("P", 3, 0))


def test_a_groups_value_beside_each_row_two_spellings_one_output():
    a = ran(Tool.of(mean)[mod.input.nest("xs", over="group"), mod.calls.each_group(by=WARD),
                          mod.output.place("group_rows"), mod.output.keep_input()](xs=N))
    b = ran(Tool.of(mean)[mod.input.nest("xs", over=Group(WARD)), mod.calls.each_row(),
                          mod.output.keep_input()](xs=N))
    pd.testing.assert_frame_equal(a.output.frame(), b.output.frame())
    assert frame(a)["s"] == [2.0, 3.0, 2.0, 3.0]


def test_over_all_and_a_window():
    r = ran(Tool.of(mean)[mod.input.nest("xs", over="all"), mod.calls.once()](xs=N))
    assert frame(r) == {"s": [2.5]}
    assert r.output.came_from(r.output.cell(0, "s")) == tuple(CellId("P", i, 2) for i in range(4))
    r = ran(Tool.of(mean)[mod.input.nest("xs", over=Window(1)), mod.calls.each_row()](xs=N))
    assert frame(r)["s"] == [1.0, 1.5, 2.5, 3.5]
    assert r.output.came_from(r.output.cell(2, "s")) == (CellId("P", 1, 2), CellId("P", 2, 2))


def test_a_gap_nested_is_none_to_the_tool():
    seen = []

    def look(xs: list[float]) -> int:
        seen.append(list(xs))
        return len(xs)
    ran(Tool.of(look)[mod.input.nest("xs"), mod.calls.once()](xs=T))
    assert seen == [[10.0, None, 200.0, 30.0]]


def test_rp2_as_written_a_column_nested_whole_gives_each_row_its_rows():
    # owner, 2026-11-30: "yes, as RP2 is written"; pandas' transform("sum")
    def tot(xs: list[float]) -> float:
        return float(sum(x for x in xs if x is not None))
    out = run(Tool.of(tot)[mod.input.nest("xs", over="all"), mod.calls.each_row(), mod.output.place("row")](
        xs=Pick("t", columns="v")), {"t": Table.of(pd.DataFrame({"v": [1.0, 2.0, 4.0]}), id="T")}, "s")
    assert out.output.frame()["s"].tolist() == [7.0, 7.0, 7.0] and not out.problems
    q = Table.of(pd.DataFrame({"y": [5.0]}), id="Q")                # another step's column, whole: still whole
    two = run(Tool.of(lambda x, ys: x + ys[0], "add")[mod.input.nest("ys", over="all"), mod.calls.each_row(),
                                                       mod.output.place("row")](
        x=Pick("t", columns="v"), ys=Pick("q", columns="y")),
        {"t": Table.of(pd.DataFrame({"v": [1.0, 2.0]}), id="T"), "q": q}, "s")
    assert two.output.frame()["s"].tolist() == [6.0, 7.0]


def test_r17_as_written_one_fixed_cell_is_the_same_for_every_call():
    def share(x: float, s: float) -> float:
        return x / s
    t = Table.of(pd.DataFrame({"v": [1.0, 2.0, 4.0]}), id="T")
    q = Table.of(pd.DataFrame({"y": [8.0, 99.0]}), id="Q")
    each = (mod.calls.each_row(), mod.output.place("row"))
    out = run(Tool.of(share)[each](x=Pick("t", columns="v"), s=Pick("q", 0, "y")), {"t": t, "q": q}, "s")
    assert not out.problems and out.output.frame()["s"].tolist() == [0.125, 0.25, 0.5]   # another step's
    same = run(Tool.of(share)[each](x=Pick("t", columns="v"), s=Pick("t", 2, "v")), {"t": t}, "s")
    assert same.output.frame()["s"].tolist() == [0.25, 0.5, 1.0]                          # its own step's
    alone = run(Tool.of(lambda s: s, "f")[each](s=Pick("q", 1, "y")), {"q": q}, "s")      # alone: its one row
    assert alone.output.frame()["s"].tolist() == [99.0]


def test_a_gap_marker_returned_is_an_absent_cell_never_a_value():
    from simple_steps_core.canonical.types import GAP, is_gap

    def gap(x: float) -> float | None:
        return GAP
    q = Table.of(pd.DataFrame({"x": [1.0, 2.0]}), id="Q")
    out = run(Tool.of(gap)[mod.calls.each_row(), mod.output.place("row")](x=Pick("q", columns="x")),
              {"q": q}, "s").output
    assert all(v is not GAP and is_gap(v) for v in out.frame()["s"].tolist())   # core's marker never shown
    assert [out.state(out.cell(i, "s")).state for i in range(2)] == ["absent", "absent"]


def test_convert_by_convert_md_and_a_value_that_doesnt_convert_blocks_its_call():
    assert convert("1.5", float) == (1.5, None) and convert(2.0, int) == (2, None)
    assert convert(1.7, int)[1].endswith("(CV5)") and convert("yes", bool) == (True, None)
    assert convert(2, bool)[1] is not None and convert([1], str) == ("[1]", None)
    q = Table.of(pd.DataFrame({"v": ["1", "x", "3"]}), id="Q")
    r = run(Tool.of(lohi)[mod.input.convert("x", to=int), mod.calls.each_row()](x=Pick("q", columns="v")),
            {"q": q}, "s")
    assert r.output.state(r.output.cell(1, "s")).state == "blocked"
    assert r.output.value(r.output.cell(0, "s")) == LoHi(1, 11)


# ── landing ─────────────────────────────────────────────────────────────────
def test_keep_if_keeps_drops_and_marks_what_isnt_yes_or_no():
    r = ran(Tool.of(hot)[mod.calls.each_row(), mod.output.keep_if()](temp=T))
    assert frame(r)["n"] == [3]                          # 10 no, gap undecided (dropped, said), 200 yes, 30 no
    assert any("TK12" in w for w in r.warnings)
    r = ran(Tool.of(strict_hot)[mod.calls.each_row(), mod.output.keep_if()](temp=T))
    assert frame(r)["n"] == [2, 3, 4]                   # the gap failed (R12), 30 broke its promise
    assert set(s for (row, _), s in states(r).items()) == {"failed"}


def test_unnest_into_rows_keeps_a_row_for_nothing():
    r = ran(Tool.of(parts)[mod.calls.each_row(), mod.output.unnest(into="rows"),
                           mod.output.keep_input()](name=NAME))
    assert frame(r)["s"] == ["a", "b", None, "c", "d"] and frame(r)["n"] == [1, 1, 2, 3, 4]
    o = r.output
    assert o.state(o.cell(2, "s")).state == "absent"          # V4: kept, its item absent
    r = ran(Tool.of(counts)[mod.calls.each_row(), mod.output.unnest(into="rows")](name=Pick("p", rows=(0,), columns="name")))
    assert frame(r) == {"key": ["a", "-", "b"], "s": [1, 1, 1]}


def test_unnest_into_columns():
    assert frame(ran(Tool.of(lohi)[mod.calls.each_row(), mod.output.unnest(into="columns")](x=N))) == {
        "lo": [1, 2, 3, 4], "hi": [11, 12, 13, 14]}
    assert frame(ran(Tool.of(span)[mod.calls.each_row(), mod.output.unnest(into="columns")](x=N)))["hi"] == [
        2.0, 3.0, 4.0, 5.0]
    r = ran(Tool.of(counts)[mod.calls.each_row(), mod.output.unnest(into="columns")](
        name=Pick("p", rows=(0, 2), columns="name")))
    assert frame(r) == {"a": [1, None], "-": [1, None], "b": [1, None], "c": [None, 1]}


def test_rename_and_suffix():
    r = ran(Tool.of(to_f)[mod.calls.each_row(), mod.output.keep_input(),
                          mod.output.rename("n")](temp_c=N))
    assert list(r.output.names)[-1] == "n_1"


# ── execution ───────────────────────────────────────────────────────────────
def test_retry_and_a_default():
    flaky = Tool.of(flaky_factory())
    r = ran(flaky[mod.calls.each_row(), mod.run.on_failure(retry=1, per="call")](x=N))
    assert frame(r)["s"] == [1, 2, 3, 4]
    r = ran(Tool.of(to_f)[mod.calls.each_row(), mod.run.on_failure(default=-1.0, per="call")](temp_c=N.__class__("p", columns="t")))
    o = r.output
    assert frame(r)["s"][2] == -1.0 and o.state(o.cell(2, "s")).reason.startswith("the default")


def test_stop_after_n_failures_blocks_the_rest():
    def boom(x: int) -> int:
        raise ValueError("no")
    r = ran(Tool.of(boom)[mod.calls.each_row(), mod.run.on_failure(stop_after=2, per="step")](x=N))
    assert list(states(r).values()) == ["failed", "failed", "blocked", "blocked"] and r.calls == 2


def test_the_run_loop_reports_each_call_and_cancels_between_calls():
    events, cancel = [], Cancel()

    def on_event(e):
        events.append((e.kind, e.call, e.calls))
        if e.call == 2:
            cancel.cancel()
    r = ran(Tool.of(lohi)[mod.calls.each_row()](x=N), on_event=on_event, cancel=cancel)
    assert events == [("call", 1, 4), ("call", 2, 4), ("cancelled", 2, 4)]
    assert r.cancelled and r.calls == 2
    assert [s for (row, _), s in sorted(states(r).items())] == ["pending", "pending"]


def test_what_comes_with_phase_5_is_refused_until_then():
    r = run(Tool.of(lohi)[mod.calls.each_row(), mod.run.time_limit(seconds=1, per="call")](x=N), INPUTS, "s")
    assert r.output is None and r.problems[0].condition == "RN0"


def test_a_plan_that_cant_be_made_doesnt_run():
    r = run(Tool.of(lohi)[mod.calls.each_row()](x=Pick("nope", columns="n")), INPUTS, "s")
    assert r.output is None and r.problems[0].condition == "C2"


# ── the property: every run conforms to its plan, its lineage real ──────────
TOOLS_EACH_ROW = [Tool.of(f) for f in (to_f, lohi, span, parts, counts, hot)]
TOOLS_LIST = [Tool.of(mean)]

cell_values = {
    "int": st.integers(-5, 120), "float": st.one_of(st.floats(-5, 120), st.none()),
    "str": st.one_of(st.text("ab-", max_size=3), st.none()),
}


@st.composite
def run_cases(draw):
    n = draw(st.integers(0, 5))
    kinds = draw(st.lists(st.sampled_from(sorted(cell_values)), min_size=1, max_size=3))
    data = {f"c{i}": [draw(cell_values[k]) for _ in range(n)] for i, k in enumerate(kinds)}
    data["g"] = [draw(st.sampled_from(["a", "b"])) for _ in range(n)]
    table = Table.of(pd.DataFrame(data) if n else pd.DataFrame({c: pd.Series(dtype=object) for c in data}),
                     id="P")
    names = list(data)
    from simple_steps_core.canonical.rows import Col, Not, Test
    part = draw(st.sampled_from([None, Test(Col("g"), "==", "a"), Test(Col("g"), "isin", ("b",)),
                                 Not(Test(Col("g"), "==", "a"))]))          # one rows part for all
    col = lambda: Pick("p", part, draw(st.sampled_from(names)))  # noqa: E731
    calls = draw(st.sampled_from(["each_row", "each_group", "once"]))
    tool = draw(st.sampled_from(TOOLS_EACH_ROW + TOOLS_LIST if calls == "each_row" else TOOLS_LIST))
    mods, bindings = [], {}
    for p in tool.parameters:
        if not p.required:
            continue
        bindings[p.name] = col()
        if calls == "each_group":
            mods.append(mod.input.nest(p.name, over="group"))
        elif calls == "once":
            mods.append(mod.input.nest(p.name, over="all"))
        elif tool in TOOLS_LIST:
            mods.append(mod.input.nest(p.name, over=draw(st.sampled_from(
                [Group(Pick("p", part, "g")), Window(1), "all"]))))   # "all" alone: its step's rows (RP2)
    mods.append(mod.calls.each_row() if calls == "each_row" else mod.calls.once() if calls == "once"
                else mod.calls.each_group(by=Pick("p", part, "g")))
    if calls == "each_row" and tool.name == "hot" and draw(st.booleans()):
        mods.append(mod.output.keep_if())
    else:
        place = draw(st.sampled_from([None, "row", "new_row"] if calls == "each_row"
                                     else [None, "new_row", "group_rows"]))
        if place:
            mods.append(mod.output.place(place))
        if calls == "each_row" and draw(st.booleans()):
            mods.append(mod.output.unnest(into=draw(st.sampled_from(["rows", "columns"]))))
        if (calls == "each_row" or place == "group_rows") and draw(st.booleans()):
            mods.append(mod.output.keep_input())
    if draw(st.booleans()):
        mods.append(mod.run.on_failure(default=None, per="call"))
    return tool[tuple(mods)](**bindings), {"p": table}


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(run_cases())
def test_every_run_conforms_to_its_plan_and_its_lineage_names_real_cells(case):
    e, inputs = case
    r = run(e, inputs, "s")
    assert r.output is not None, [str(p) for p in r.problems]
    assert not r.problems, [str(p) for p in r.problems]          # PL1: the run is its plan
    o, p = r.output, inputs["p"]
    for row in range(len(o)):
        for name in o.names:
            cell = o.cell(row, name)
            o.state(cell)
            for src in o.came_from(cell):
                assert src.table == "P" and p.row_number(src.row) is not None \
                    and p.name_of(src.column) is not None


# ── a computed step's rows keep their ids across reruns (identity.md §2) ────
from simple_steps_core.canonical.table import hold, resolve  # noqa: E402

PEOPLE = Table.of(pd.DataFrame({"name": ["Ann", "Bob", "Cy"], "ward": ["a", "b", "a"],
                                "n": [1, 2, 3]}), id="P")


def test_a_pick_of_a_computed_steps_row_follows_it_across_a_rerun():
    e = Tool.of(lohi)[mod.calls.each_row(), mod.output.keep_input()](x=Pick("p", columns="n"))
    first = run(e, {"p": PEOPLE}, "s", table_id="S").output
    held = hold(Pick("s", rows=1, columns="s"), first)                    # Bob's row
    edited = PEOPLE.insert_rows(0, pd.DataFrame({"name": ["Zed"], "ward": ["c"], "n": [9]}))
    second = run(e, {"p": edited}, "s", previous=first).output
    r = resolve(held, second)
    assert second.id == "S" and r.problems == ()
    assert second.frame().at[r.pick.rows, "name"] == "Bob" and r.pick.rows == 2


def test_a_groups_row_keeps_its_id_by_its_key():
    e = Tool.of(mean)[mod.input.nest("xs", over="group"),
                      mod.calls.each_group(by=Pick("p", columns="ward"))](xs=Pick("p", columns="n"))
    first = run(e, {"p": PEOPLE}, "s").output
    held = hold(Pick("s", rows=1), first)                                  # group "b"
    second = run(e, {"p": PEOPLE.reorder([1, 0, 2])}, "s", previous=first).output
    r = resolve(held, second)
    assert second.frame().at[r.pick.rows, "ward"] == "b" and r.pick.rows == 0


def test_an_item_keeps_its_id_by_its_key_and_a_column_by_its_name():
    e = Tool.of(counts)[mod.calls.each_row(), mod.output.unnest(into="rows")](
        name=Pick("p", rows=(0,), columns="name"))
    first = run(e, {"p": PEOPLE}, "s").output
    held = hold(Pick("s", rows=1, columns="s"), first)                     # Ann's "n"
    second = run(e, {"p": PEOPLE.set_value(0, "name", "nAn")}, "s", previous=first).output
    r = resolve(held, second)
    assert second.frame().at[r.pick.rows, "key"] == "n"
    assert second.column_id("s") == first.column_id("s")


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.integers(1, 5), st.lists(st.sampled_from(["insert", "delete", "reorder", "set"]),
                                   max_size=6), st.randoms(use_true_random=False))
def test_through_input_edits_and_a_rerun_a_held_output_row_finds_its_place(n, ops, rnd):
    p = Table.of(pd.DataFrame({"tag": [f"r{i}" for i in range(n)], "n": list(range(n))}), id="P")
    e = Tool.of(lohi)[mod.calls.each_row(), mod.output.keep_input()](x=Pick("p", columns="n"))
    first = run(e, {"p": p}, "s").output
    number = rnd.randrange(n)
    held, tag = hold(Pick("s", rows=number, columns="s"), first), f"r{number}"
    fresh = n
    for op in ops:
        if op == "insert":
            p = p.insert_rows(rnd.randrange(len(p) + 1), pd.DataFrame({"tag": [f"r{fresh}"], "n": [fresh]}))
            fresh += 1
        elif op == "delete" and len(p):
            p = p.delete_rows([rnd.randrange(len(p))])
        elif op == "reorder":
            order = list(range(len(p)))
            rnd.shuffle(order)
            p = p.reorder(order)
        elif op == "set" and len(p):
            p = p.set_value(rnd.randrange(len(p)), "n", rnd.randrange(50))
    second = run(e, {"p": p}, "s", previous=first).output
    r = resolve(held, second)
    if tag in p.frame()["tag"].tolist():
        assert r.problems == () and second.frame().at[r.pick.rows, "tag"] == tag
    else:
        assert r.problems[0].condition == "ID1"
