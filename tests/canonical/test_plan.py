"""The plan: the output's schema stated from the types (roadmap phase 3,
foundation 4; conditions.md R11, R12, R17, R22, R23, R26; the plan's own
RP0–RP6)."""

from __future__ import annotations

import dataclasses
import re
import sys
from pathlib import Path
from typing import NamedTuple

import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical import Group, Pick, Tool, Window, core, mod
from simple_steps_core.canonical.plan import plan
from simple_steps_core.canonical.types import (DECLARED, OBSERVED, UNKNOWN, Column, Rows,
                                               Schema, schema_of)

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N, expressions  # noqa: E402


class LoHi(NamedTuple):
    lo: int
    hi: int


@dataclasses.dataclass
class Span:
    lo: float
    hi: float


def to_f(temp_c: float, offset: float = 0.0) -> float: ...
def lohi(x: int) -> LoHi: ...
def span(x: int) -> Span: ...
def parts(name: str) -> list[str]: ...
def counts(name: str) -> dict[str, int]: ...
def mean(xs: list[float]) -> float: ...
def hot(temp: float) -> bool: ...
def untyped(x): ...
def maybe(temp_c: float | None) -> float: ...


P = schema_of(pd.DataFrame({"ward": ["a", "b", "a"], "x": [1.0, None, 3.0], "n": [1, 2, 3],
                            "name": ["a-b", "c", "d"]}))
Q = schema_of(pd.DataFrame({"y": [1.0, 2.0]}))
INPUTS = {"p": P, "q": Q}
X, N, WARD, NAME = (Pick("p", columns=c) for c in ("x", "n", "ward", "name"))


def planned(e, step="s"):
    return plan(e, INPUTS, step)


def cols(pl) -> list[tuple]:
    return [(c.name, c.type, c.certainty) for c in pl.schema.columns]


def refused(pl, condition: str, *words: str) -> None:
    assert pl.schema is None, pl
    found = [p for p in pl.problems if p.condition == condition]
    assert found, [str(p) for p in pl.problems]
    for w in words:
        assert re.search(w, str(found[0])), str(found[0])


# ── each row ────────────────────────────────────────────────────────────────
def test_each_row_lands_one_cell_on_its_row_named_after_the_step():
    pl = planned(Tool.of(to_f)[mod.calls.each_row()](temp_c=N))
    assert cols(pl) == [("s", float, DECLARED)] and pl.schema.rows == Rows.exactly(3)
    assert pl.valid and pl.warnings == ()


def test_keep_input_keeps_the_inputs_columns_beside_it():
    pl = planned(Tool.of(to_f)[mod.calls.each_row(), mod.output.keep_input()](temp_c=N))
    assert [c[0] for c in cols(pl)] == ["ward", "x", "n", "name", "s"]
    assert pl.schema.column("n") == P.column("n")          # as it was: observed, no gaps


def test_r26_an_output_named_like_a_kept_column_is_suffixed_and_said():
    pl = planned(Tool.of(to_f)[mod.calls.each_row(), mod.output.keep_input()](temp_c=N), step="n")
    assert [c[0] for c in cols(pl)] == ["ward", "x", "n", "name", "n_1"]
    assert any(w.startswith("R26") and "'n_1'" in w for w in pl.warnings)


def test_a_pick_of_some_rows_gives_that_many():
    assert planned(Tool.of(to_f)[mod.calls.each_row()](
        temp_c=Pick("p", rows=slice(0, 2), columns="n"))).schema.rows == Rows.exactly(2)
    assert planned(Tool.of(to_f)[mod.calls.each_row()](
        temp_c=Pick("p", rows=(0, 2, 2), columns="n"))).schema.rows == Rows.exactly(3)


def test_an_untyped_tool_gives_an_unknown_column():
    assert cols(planned(Tool.of(untyped)[mod.calls.each_row()](x=N))) == [("s", None, UNKNOWN)]


# ── the types (R11, R12) ────────────────────────────────────────────────────
def test_r11_a_type_known_not_to_fit_is_said_when_declared():
    pl = planned(Tool.of(to_f)[mod.calls.each_row()](temp_c=WARD))
    assert pl.valid and any(w.startswith("R11") and "str" in w for w in pl.warnings)


def test_an_int_may_go_where_a_float_is_taken():
    assert planned(Tool.of(to_f)[mod.calls.each_row()](temp_c=N)).warnings == ()


def test_convert_says_what_arrives():
    pl = planned(Tool.of(to_f)[mod.input.convert("temp_c", to=float), mod.calls.each_row()](
        temp_c=WARD))
    assert not any(w.startswith("R11") for w in pl.warnings)


def test_r12_a_gap_into_a_parameter_that_isnt_optional_is_said():
    assert any(w.startswith("R12") for w in planned(
        Tool.of(to_f)[mod.calls.each_row()](temp_c=X)).warnings)
    assert planned(Tool.of(maybe)[mod.calls.each_row()](temp_c=X)).warnings == ()


# ── groups, one call ────────────────────────────────────────────────────────
def test_each_group_gives_a_row_per_group_its_key_beside():
    pl = planned(Tool.of(mean)[mod.input.nest("xs", over="group"),
                               mod.calls.each_group(by=WARD)](xs=X))
    assert cols(pl) == [("ward", str, OBSERVED), ("s", float, DECLARED)]
    assert pl.schema.rows == Rows(1, 3)


def test_a_groups_value_beside_each_of_its_rows():
    for e in (Tool.of(mean)[mod.input.nest("xs", over="group"), mod.calls.each_group(by=WARD),
                            mod.output.place("group_rows"), mod.output.keep_input()](xs=X),
              Tool.of(mean)[mod.input.nest("xs", over=Group(WARD)), mod.calls.each_row(),
                            mod.output.keep_input()](xs=X)):
        pl = planned(e)                         # R20: two spellings of one combination
        assert [c[0] for c in cols(pl)] == ["ward", "x", "n", "name", "s"]
        assert pl.schema.rows == Rows.exactly(3)


def test_one_call_gives_one_row_and_may_read_any_steps():
    pl = planned(Tool.of(mean)[mod.input.nest("xs"), mod.calls.once()](xs=Pick("q", columns="y")))
    assert pl.schema.rows == Rows.exactly(1)


def test_rp6_keep_input_needs_the_output_on_input_rows():
    refused(planned(Tool.of(mean)[mod.input.nest("xs", over="group"), mod.calls.each_group(by=WARD),
                                  mod.output.keep_input()](xs=X)), "RP6", "group_rows")


# ── keep_if, unnest ─────────────────────────────────────────────────────────
def test_keep_if_keeps_the_inputs_columns_at_most_its_rows():
    pl = planned(Tool.of(hot)[mod.calls.each_row(), mod.output.keep_if()](temp=X))
    assert pl.schema.columns == P.columns and pl.schema.rows == Rows(0, 3)


def test_r22_unnest_into_rows():
    pl = planned(Tool.of(parts)[mod.calls.each_row(), mod.output.unnest(into="rows")](name=NAME))
    assert cols(pl) == [("s", str, DECLARED)] and pl.schema.rows == Rows(3, None)
    pl = planned(Tool.of(counts)[mod.calls.each_row(), mod.output.unnest(into="rows")](name=NAME))
    assert cols(pl) == [("key", str, DECLARED), ("s", int, DECLARED)]
    pl = planned(Tool.of(lohi)[mod.calls.each_row(), mod.output.unnest(into="rows")](x=N))
    assert cols(pl) == [("key", str, DECLARED), ("s", int, DECLARED)]      # a record by field
    pl = planned(Tool.of(to_f)[mod.calls.each_row(), mod.output.unnest(into="rows")](temp_c=N))
    assert any(w.startswith("R22") and "passes through" in w for w in pl.warnings)


def test_r23_unnest_into_columns():
    assert cols(planned(Tool.of(lohi)[mod.calls.each_row(), mod.output.unnest(into="columns")](x=N))) \
        == [("lo", int, DECLARED), ("hi", int, DECLARED)]
    assert cols(planned(Tool.of(span)[mod.calls.each_row(), mod.output.unnest(into="columns")](x=N))) \
        == [("lo", float, DECLARED), ("hi", float, DECLARED)]
    pl = planned(Tool.of(counts)[mod.calls.each_row(), mod.output.unnest(into="columns")](name=NAME))
    assert pl.schema.columns_known is False                # a dict's keys: known by running
    pl = planned(Tool.of(to_f)[mod.calls.each_row(), mod.output.unnest(into="columns")](temp_c=N))
    assert any(w.startswith("R23") and "fails" in w for w in pl.warnings)


def test_rename():
    assert cols(planned(Tool.of(to_f)[mod.calls.each_row(), mod.output.rename("f")](temp_c=N)))[0][0] == "f"
    pl = planned(Tool.of(lohi)[mod.calls.each_row(), mod.output.unnest(into="columns"),
                               mod.output.rename({"lo": "low"})](x=N))
    assert [c[0] for c in cols(pl)] == ["low", "hi"]
    refused(planned(Tool.of(lohi)[mod.calls.each_row(), mod.output.unnest(into="columns"),
                                  mod.output.rename("one")](x=N)), "RP5", "one name")
    refused(planned(Tool.of(lohi)[mod.calls.each_row(), mod.output.unnest(into="columns"),
                                  mod.output.rename({"mid": "m"})](x=N)), "RP5", "'mid'")


# ── refusals ────────────────────────────────────────────────────────────────
def test_c2_the_step_or_column_isnt_there():
    refused(planned(Tool.of(to_f)[mod.calls.each_row()](temp_c=Pick("r", columns="x"))), "C2", "'r'")
    refused(planned(Tool.of(to_f)[mod.calls.each_row()](temp_c=Pick("p", columns="t"))), "C2",
            "no column 't'", "ward, x")


def test_r17_another_steps_rows_per_row_are_refused():
    refused(planned(Tool.of(to_f)[mod.calls.each_row()](temp_c=N, offset=Pick("q", columns="y"))),
            "R17", "'q'", "join")
    # one fixed cell is fine (R17 as written; owner, 2026-11-30: "yes, as R17 is written")
    assert planned(Tool.of(to_f)[mod.calls.each_row()](temp_c=N, offset=Pick("p", rows=0, columns="x"))).valid
    assert planned(Tool.of(to_f)[mod.calls.each_row()](temp_c=N, offset=Pick("q", rows=0, columns="y"))).valid


def test_rp1_several_columns_into_one_cell():
    refused(planned(Tool.of(to_f)[mod.calls.each_row()](temp_c=Pick("p", columns=("x", "n")))),
            "RP1", "2 columns", "table")


def test_rp0_what_comes_later_says_so():
    refused(planned(core.combine[mod.calls.once()](table=Pick("p"))), "RP0", "core.combine")
    refused(planned(Tool.of(mean)[mod.input.nest("xs", form="dict"), mod.calls.once()](xs=X)), "RP0")


def test_the_expressions_own_conditions_come_first():
    refused(planned(Tool.of(to_f)[()](temp_c=N)), "RF1")


# ── the property: every expression is planned or refused, never a crash ─────
@st.composite
def planned_cases(draw):
    e = draw(expressions())
    steps = {s.step for _, s in e.bindings if isinstance(s, Pick)}
    inputs = {}
    for name in steps:
        if draw(st.booleans()):
            names = {p.columns for _, p in e.bindings if isinstance(p, Pick) and p.step == name
                     and isinstance(p.columns, str) and p.columns}
            names |= set(draw(st.lists(st.sampled_from(["a", "b", "c"]), max_size=2)))
            n = draw(st.integers(0, 4))
            typed = [(c, draw(st.sampled_from([int, float, str, list[int], None]))) for c in sorted(names)]
            inputs[name] = Schema(tuple(Column(c, t, DECLARED, draw(st.booleans())) if t is not None
                                        else Column(c) for c, t in typed),
                                  Rows.exactly(n) if draw(st.booleans()) else Rows(0, None))
    return e, inputs


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(planned_cases())
def test_every_expression_is_planned_or_refused(case):
    e, inputs = case
    pl = plan(e, inputs, "s")
    assert (pl.schema is None) == bool(pl.problems)
    if pl.schema is not None:
        assert isinstance(pl.schema, Schema)


# ── the property, on expressions valid as written: each one is planned ──────
CELL_TOOLS = [Tool.of(f) for f in (to_f, lohi, span, parts, counts, untyped, maybe)]
LIST_TOOLS = [Tool.of(mean)]


@st.composite
def valid_cases(draw):
    names = draw(st.lists(st.sampled_from(["a", "b", "c", "d"]), min_size=1, max_size=4, unique=True))
    schema = Schema(tuple(Column(c, t, DECLARED, draw(st.booleans())) if t is not None else Column(c)
                          for c in names
                          for t in [draw(st.sampled_from([int, float, str, list[int], None]))]),
                    Rows.exactly(draw(st.integers(0, 5))) if draw(st.booleans()) else Rows(0, None))
    schema = Schema(schema.columns + (Column("k", str, DECLARED, False),), schema.rows)
    col = lambda: Pick("p", columns=draw(st.sampled_from(names)))  # noqa: E731
    calls = draw(st.sampled_from(["each_row", "each_group", "once"]))
    tool = draw(st.sampled_from(CELL_TOOLS + LIST_TOOLS if calls == "each_row" else LIST_TOOLS))
    mods, bindings = [], {}
    for p in tool.parameters:
        if not p.required and draw(st.booleans()):
            continue
        bindings[p.name] = col()
        if calls == "each_group":
            mods.append(mod.input.nest(p.name, over="group"))
        elif calls == "once":
            mods.append(mod.input.nest(p.name, over="all"))
        elif tool in LIST_TOOLS:
            mods.append(mod.input.nest(p.name, over=draw(st.sampled_from(
                [Group(Pick("p", columns="k")), Window(2)]))))
    mods.append(mod.calls.each_row() if calls == "each_row" else mod.calls.once() if calls == "once"
                else mod.calls.each_group(by=Pick("p", columns="k")))     # a key of values (H2)
    place = draw(st.sampled_from([None, "row", "new_row"] if calls == "each_row"
                                 else [None, "new_row", "group_rows"]))
    if place:
        mods.append(mod.output.place(place))
    if calls == "each_row" and draw(st.booleans()):
        mods.append(mod.output.unnest(into=draw(st.sampled_from(["rows", "columns"]))))
    if (calls == "each_row" or place == "group_rows") and draw(st.booleans()):
        mods.append(mod.output.keep_input())
    return tool[tuple(mods)](**bindings), {"p": schema}


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(valid_cases())
def test_every_valid_expression_is_planned(case):
    e, inputs = case
    pl = plan(e, inputs, "s")
    assert pl.valid, [str(p) for p in pl.problems]
    assert len(set(pl.schema.names)) == len(pl.schema.names)       # names unique (R26)


def test_a_group_key_on_a_step_that_doesn_t_exist_is_refused_never_a_crash():
    # found by the plan's property (2026-12-01): each_group(by=…) on no such step
    from simple_steps_core.canonical import core
    from simple_steps_core.canonical.plan import plan
    problems = plan(core.load_table[mod.calls.each_group(by=Pick("nope"))].declare(), {}, "s").problems
    assert any(p.condition == "C2" and "'nope'" in p.message for p in problems)
