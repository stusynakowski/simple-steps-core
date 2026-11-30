"""The five components as values (roadmap phase 3, its first piece;
canonical.md §2, grammar.md §2 and §6, names.md §2)."""

from __future__ import annotations

import dataclasses

import pytest

from simple_steps_core.canonical import (CLASSES, REQUIRED, Expression, Literal, Modifier,
                                         Pick, Resource, Tool, core, mod)


def to_f(temp_c: float, offset: float = 0.0) -> float:
    return temp_c * 9 / 5 + 32 + offset


TO_F = Tool.of(to_f)


# ── the tool (C1) ───────────────────────────────────────────────────────────
def test_a_tool_reads_its_signature_from_its_type_hints():
    assert TO_F.name == "to_f"
    assert [(p.name, p.type, p.default) for p in TO_F.parameters] == [
        ("temp_c", float, REQUIRED), ("offset", float, 0.0)]
    assert TO_F.returns is float
    assert TO_F.parameter("temp_c").required and not TO_F.parameter("offset").required


def test_core_tools_are_named_and_declared():
    assert core.take == Tool("take", core=True)
    with pytest.raises(AttributeError, match="core has no tool 'filter'.*take"):
        core.filter


# ── modifiers: four classes, names.md's words ───────────────────────────────
def test_each_class_makes_its_modifiers():
    assert mod.calls.each_row() == Modifier("calls", "each_row")
    assert mod.output.rename("temp_f") == Modifier("output", "rename", (("to", "temp_f"),))
    assert mod.input.nest("xs", over="all").args == (("param", "xs"), ("over", "all"))
    assert mod.run.on_failure(retry=3, per="call").arg("retry") == 3


def test_an_unknown_word_or_argument_is_refused_naming_what_there_is():
    with pytest.raises(AttributeError, match="mod.calls has no 'each'.*each_row"):
        mod.calls.each
    with pytest.raises(TypeError, match="each_group takes by, not 'key'"):
        mod.calls.each_group(key="ward")
    with pytest.raises(TypeError, match="by keyword"):
        mod.run.time_limit(30)


def test_a_modifiers_arguments_are_one_value_however_they_are_ordered():
    assert mod.run.on_failure(per="call", retry=3) == mod.run.on_failure(retry=3, per="call")


# ── the order inside the brackets (fixes O1) ────────────────────────────────
def test_the_classes_take_their_fixed_order_whatever_order_is_typed():
    e = TO_F[mod.output.rename("f"), mod.run.time_limit(seconds=30, per="call"),
             mod.calls.each_row(), mod.input.convert("temp_c", to=float)](temp_c=Pick("p", columns="c"))
    assert [m.cls for m in e.modifiers] == ["input", "calls", "run", "output"]
    assert CLASSES == ("input", "calls", "run", "output")


def test_within_a_class_the_order_written_is_kept():
    retry, limit = mod.run.on_failure(retry=3, per="call"), mod.run.time_limit(seconds=30, per="call")
    assert TO_F[retry, limit, mod.calls.each_row()](temp_c=1.0).of_class("run") == (retry, limit)
    assert TO_F[limit, retry, mod.calls.each_row()](temp_c=1.0).of_class("run") == (limit, retry)


def test_only_modifiers_go_inside_the_brackets():
    with pytest.raises(TypeError, match="inside the brackets go modifiers"):
        TO_F["map"]


# ── bindings: always by keyword ─────────────────────────────────────────────
def test_bindings_are_by_keyword_never_by_position():
    with pytest.raises(TypeError, match="by keyword"):
        TO_F[mod.calls.each_row()](Pick("p"))


def test_a_source_is_a_pick_a_literal_or_a_resource():
    e = TO_F[mod.calls.each_row()](temp_c=Pick("p", columns="temp_c"), offset=1.0)
    assert e.binding("temp_c") == Pick("p", columns="temp_c")
    assert e.binding("offset") == Literal(1.0)
    assert Tool("ask")[()](llm=Resource("llm")).binding("llm") == Resource("llm")


def test_the_order_keywords_are_written_in_is_one_expression():
    a = TO_F[mod.calls.each_row()](offset=1.0, temp_c=Pick("p"))
    b = TO_F[mod.calls.each_row()](temp_c=Pick("p"), offset=1.0)
    assert a == b and [n for n, _ in a.bindings] == ["temp_c", "offset"]


# ── values, never state ─────────────────────────────────────────────────────
def test_every_component_is_immutable():
    e = TO_F[mod.calls.each_row()](temp_c=1.0)
    for value in (e, e.tool, e.modifiers[0], Pick("p"), Literal(1)):
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(value, "x", 1)
    with pytest.raises(AttributeError):
        mod.extra = 1
    with pytest.raises(AttributeError):
        mod.calls.extra = 1
    assert isinstance(e, Expression)
