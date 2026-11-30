"""The conditions an expression meets on its own (roadmap phase 3;
conditions.md R7, R13–R15a, R18–R20, R25–R25c; the form's own, RF1–RF10).
Each refusal names its condition and the fix."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
from hypothesis import given, settings

from simple_steps_core.canonical import (Group, Pick, Tool, Window, check, core, from_text,
                                         mod, to_text)

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES, EXAMPLES_N, TOOLS, expressions  # noqa: E402


def to_f(temp_c: float, offset: float = 0.0) -> float: ...
def mean(xs: list) -> float: ...
def hot(temp: float) -> bool: ...
def maybe_hot(temp: float) -> bool | None: ...
def loose(**anything): ...


P = Pick("p", columns="x")
WARD = Pick("p", columns="ward")
TO_F, MEAN, HOT = Tool.of(to_f), Tool.of(mean), Tool.of(hot)


def ids(e) -> list[str]:
    return [p.condition for p in check(e)]


def says(e, condition: str, *words: str) -> None:
    found = [p for p in check(e) if p.condition == condition]
    assert found, f"expected {condition}, got {[str(p) for p in check(e)]}"
    text = str(found[0])
    for w in words:
        assert re.search(w, text), f"{w!r} not in {text!r}"


@pytest.mark.parametrize("text", EXAMPLES)
def test_every_canonical_example_is_valid(text):
    assert check(from_text(text, TOOLS)) == ()


# ── calls ───────────────────────────────────────────────────────────────────
def test_rf1_exactly_one_call_modifier():
    says(TO_F[()](temp_c=P), "RF1", "no call modifier", "each_row")
    says(TO_F[mod.calls.each_row(), mod.calls.once()](temp_c=P), "RF1", "more than one", "keep one")


def test_rf2_each_group_names_its_key():
    says(MEAN[mod.input.nest("xs", over="group"), mod.calls.each_group()](xs=P), "RF2", "by=")


# ── bindings ────────────────────────────────────────────────────────────────
def test_r7_a_required_parameter_must_be_bound():
    says(TO_F[mod.calls.each_row()](offset=1.0), "R7", "'temp_c' has no default", "bind it")


def test_rf3_a_parameter_the_tool_doesnt_have():
    says(TO_F[mod.calls.each_row()](temp_c=P, temp=P), "RF3", "no parameter 'temp'",
         "temp_c, offset")
    assert "RF3" not in ids(Tool.of(loose)[mod.calls.each_row()](anything_at_all=P))


# ── input against calls (canonical.md §3.1) ─────────────────────────────────
def test_r14_each_group_needs_its_arguments_nested_over_the_group():
    says(MEAN[mod.calls.each_group(by=WARD)](xs=P), "R14", "cell per row", 'over="group"')
    says(MEAN[mod.input.nest("xs", over=Window(2)), mod.calls.each_group(by=WARD)](xs=P),
         "R14", "window")


def test_r15_one_call_needs_everything_nested():
    says(MEAN[mod.calls.once()](xs=P), "R15", "one call in all", 'over="all"')
    says(MEAN[mod.input.nest("xs", over="group"), mod.calls.once()](xs=P), "R15")
    assert check(MEAN[mod.input.nest("xs", over="all"), mod.calls.once()](xs=P)) == ()


def test_r15a_group_alone_under_each_row_names_by():
    says(MEAN[mod.input.nest("xs", over="group"), mod.calls.each_row()](xs=P),
         "R15a", r"group\(by=")
    assert check(MEAN[mod.input.nest("xs", over=Group(WARD)), mod.calls.each_row()](xs=P)) == ()


def test_a_literal_or_a_resource_fits_any_call():
    assert check(TO_F[mod.calls.each_row()](temp_c=P, offset=2.0)) == ()
    assert check(MEAN[mod.calls.once()](xs=[1.0, 2.0])) == ()


def test_core_table_tools_take_their_tables_whole():
    assert check(core.take[mod.calls.once()](table=Pick("p"))) == ()


def test_rf4_to_rf8_the_input_modifiers_own_form():
    says(MEAN[mod.input.nest("xs"), mod.input.nest("xs"), mod.calls.once()](xs=P), "RF4")
    says(MEAN[mod.input.nest("ys"), mod.calls.once()](xs=[1]), "RF5", "'ys', which isn't bound")
    says(MEAN[mod.input.nest("xs"), mod.calls.once()](xs=[1]), "RF6", "bound to a value")
    says(TO_F[mod.input.convert("temp_c"), mod.calls.each_row()](temp_c=P), "RF7", "to=")
    says(MEAN[mod.input.nest("xs", over="rows"), mod.calls.once()](xs=P), "RF8", "over=")
    says(MEAN[mod.input.nest("xs", form="set"), mod.calls.once()](xs=P), "RF8", "form=")


# ── execution at its levels ─────────────────────────────────────────────────
def test_r25_each_execution_modifier_names_its_level():
    says(TO_F[mod.calls.each_row(), mod.run.time_limit(seconds=3)](temp_c=P), "R25", 'per="call"')
    assert check(TO_F[mod.calls.each_row(), mod.run.pace(at_once=2), mod.run.cancel()](temp_c=P)) == ()


def test_r25c_a_level_a_primitive_has_no_sense_at():
    says(TO_F[mod.calls.each_row(), mod.run.pace(at_once=2, per="call")](temp_c=P),
         "R25c", "no sense per 'call'", "per='step'")
    says(TO_F[mod.calls.each_row(), mod.run.cancel(per="call")](temp_c=P), "R25c")
    says(TO_F[mod.calls.each_row(), mod.run.on_failure(stop_after=3, per="call")](temp_c=P),
         "R25c", 'per="step"')
    says(TO_F[mod.calls.each_row(), mod.run.on_failure(retry=3, per="step")](temp_c=P),
         "R25c", 'per="call"')


def test_r25b_the_steps_own_controls_need_more_than_one_call():
    m = MEAN[mod.input.nest("xs"), mod.calls.once(), mod.run.progress(per="step")](xs=P)
    says(m, "R25b", "more than one call")
    ok = MEAN[mod.input.nest("xs"), mod.calls.once(), mod.run.time_limit(minutes=1, per="step"),
              mod.run.cancel()](xs=P)
    assert check(ok) == ()


def test_rf9_execution_values():
    says(TO_F[mod.calls.each_row(), mod.run.time_limit(per="call")](temp_c=P), "RF9", "seconds=")
    says(TO_F[mod.calls.each_row(), mod.run.time_limit(seconds=0, per="call")](temp_c=P), "RF9", "above 0")
    says(TO_F[mod.calls.each_row(), mod.run.on_failure(per="call")](temp_c=P), "RF9", "retry=")
    says(TO_F[mod.calls.each_row(), mod.run.on_failure(retry=1.5, per="call")](temp_c=P),
         "RF9", "whole number")
    says(TO_F[mod.calls.each_row(), mod.run.pace()](temp_c=P), "RF9", "at_once=")
    assert check(TO_F[mod.calls.each_row(), mod.run.on_failure(default=None, per="call")](temp_c=P)) == ()


# ── output against calls ────────────────────────────────────────────────────
def test_r18_its_own_row_needs_each_row():
    says(MEAN[mod.input.nest("xs", over="group"), mod.calls.each_group(by=WARD),
              mod.output.place("row")](xs=P), "R18", "each_group", 'new_row')


def test_r19_keep_if_needs_each_row_and_a_yes_or_no():
    says(HOT[mod.input.nest("temp"), mod.calls.once(), mod.output.keep_if()](temp=P), "R19", "each_row")
    says(TO_F[mod.calls.each_row(), mod.output.keep_if()](temp_c=P), "R19", "returns float", "bool")
    assert check(Tool.of(maybe_hot)[mod.calls.each_row(), mod.output.keep_if()](temp=P)) == ()


def test_r20_every_row_of_its_group_needs_a_call_per_group():
    says(TO_F[mod.calls.each_row(), mod.output.place("group_rows")](temp_c=P), "R20", r"group\(by=")
    assert check(MEAN[mod.input.nest("xs", over="group"), mod.calls.each_group(by=WARD),
                      mod.output.place("group_rows")](xs=P)) == ()


def test_rf4_rf8_rf10_the_output_modifiers_own_form():
    says(TO_F[mod.calls.each_row(), mod.output.rename("a"), mod.output.rename("b")](temp_c=P), "RF4")
    says(HOT[mod.calls.each_row(), mod.output.place("row"), mod.output.keep_if()](temp=P), "RF10")
    says(TO_F[mod.calls.each_row(), mod.output.place("cell")](temp_c=P), "RF8", "'row'")
    says(TO_F[mod.calls.each_row(), mod.output.unnest(into="cells")](temp_c=P), "RF8", "into=")
    says(TO_F[mod.calls.each_row(), mod.output.rename("")](temp_c=P), "RF8", "rename")


# ── closed: every expression is valid, or refused naming its condition ──────
KNOWN = re.compile(r"^(R7|R14|R15|R15a|R18|R19|R20|R25|R25b|R25c|RF([1-9]|10))$")


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(expressions())
def test_every_expression_is_valid_or_refused_naming_its_condition(e):
    problems = check(e)                                  # never raises
    assert all(KNOWN.match(p.condition) and p.message for p in problems)
    if e.modifiers:                                      # its text, the same answer (no brackets:
        assert check(from_text(to_text(e), TOOLS)) == problems   # a plain call, never read, D1)
