"""Decided (owner, 2026-12-01: "yes"): ``mod.auto()``, today's choice rules ported, decided
from the tool's signature when written (never from the data, never stored:
it opens into the verb it chose, and says why). Checked against today's
``infer_verb`` on the same tools."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.canonical import Pick, Tool, mod, to_text
from simple_steps_core.canonical.surface import open_
from simple_steps_core.canonical.types import schema_of
from simple_steps_core.checks import infer_verb

P = pd.DataFrame({"temp": [1.0, 2.0], "name": ["x-y", "z"], "ward": ["a", "b"]})
SCHEMAS = {"p": schema_of(P)}


def to_f(temp: float) -> float:
    return temp + 1


def hot(temp: float) -> bool:
    return temp > 1


def parts(name: str) -> list[str]:
    return name.split("-")


def whole(table: pd.DataFrame) -> pd.DataFrame:
    return table


def fold(acc: float, temp: float) -> float:
    return acc + temp


def make() -> pd.DataFrame:
    return pd.DataFrame({"a": [1]})


TODAY = {"map": "map", "expand": "expand", "table": "pipe", "collapse": "collapse"}


@pytest.mark.parametrize("fn", [to_f, hot, parts, whole])
def test_auto_chooses_as_today_and_opens_into_that_verb(fn):
    o = open_(Tool.of(fn)[mod.auto()](Pick("p")), SCHEMAS, "s")
    assert o.expression is not None, o.problems
    today, _why = infer_verb(fn, P, {})
    chose = TODAY[today]
    plain = open_(Tool.of(fn)[getattr(mod, chose)()](Pick("p")), SCHEMAS, "s")
    assert to_text(o.expression) == to_text(plain.expression)      # never stored: the verb it chose
    assert any(s.startswith(f"auto: {chose}") for s in o.said)       # and why, said


def test_a_bool_is_a_column_never_a_filter():
    o = open_(Tool.of(hot)[mod.auto()](Pick("p")), SCHEMAS, "s")
    assert "keep_if" not in to_text(o.expression)
    assert any("mod.filter()" in s for s in o.said)


def test_no_step_given_is_a_source():
    o = open_(Tool.of(make)[mod.auto()](), SCHEMAS, "s")
    assert to_text(o.expression) == 'make[mod.calls.once(), mod.output.unnest(into="table")]()'


def test_a_fold_opens_as_a_fold_saying_why():
    """D73 (owner, 2026-12-21): auto on a tool whose first parameter is the
    value so far opens as a fold (was refused, RP0, until folds were built)."""
    o = open_(Tool.of(fold)[mod.auto()](Pick("p", columns="temp")), SCHEMAS, "s")
    assert o.expression is not None and not o.problems
    assert [m.word for m in o.expression.of_class("calls")] == ["fold"]
    assert any("auto: fold" in s for s in o.said)
