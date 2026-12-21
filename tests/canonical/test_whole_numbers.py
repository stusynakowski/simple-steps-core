"""D68 in the new core (owner, 2026-12-15: "whole number columns yes"; built
in 2.0 2026-12-21 for 2.0.0a1, D69): a value reaches a function as what it
is, not as pandas stored it. A whole-number column with a gap is whole
numbers and a gap: pandas holds [1, null, 3] as 1.0, NaN, 3.0, and an
``int`` parameter gets 1 and 3. A fraction is never rounded: its cell fails.
A gap reaches ``int | None`` as None, and a plain ``int`` refuses it (R12:
its cell fails today; refused when written once types are checked, plan
piece 3). A bool is never a number."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf


@simple_step_tool
def kind(n: int) -> str:
    return type(n).__name__


@simple_step_tool
def kind_or_gap(n: int | None) -> str:
    return "gap" if n is None else type(n).__name__


@simple_step_tool
def kind_of_float(x: float) -> str:
    return type(x).__name__


@simple_step_tool
def flag(b: bool) -> str:
    return type(b).__name__


def ran(tool, column: list, name: str = "n"):
    k = Kernel(tools=[kind, kind_or_gap, kind_of_float, flag])
    w = k.workflow
    w["p"] = pd.DataFrame({name: column})
    w["q"] = tool[mod.map()](wf["p"])
    w["q"].run()
    return w["q"]


def test_a_whole_float_reaches_an_int_parameter_as_an_int():
    q = ran(kind, [1.0, 2.0, 3.0])
    assert q.status == "completed"
    assert q.data.sheet["q"].tolist() == ["int", "int", "int"]


def test_a_whole_number_column_with_a_gap_is_whole_numbers_and_a_gap():
    q = ran(kind_or_gap, [1, None, 3])
    assert q.status == "completed"
    assert q.data.sheet["q"].tolist() == ["int", "gap", "int"]


def test_a_gap_into_a_plain_int_fails_its_cell_saying_so():
    q = ran(kind, [1, None, 3])
    assert q.data.sheet["q"].tolist()[0] == "int"
    cell = q.data.cell(1, "q")
    assert cell.state == "failed" and "isn't Optional" in cell.why


def test_a_fraction_is_never_rounded_its_cell_fails():
    q = ran(kind, [1.0, 2.5])
    assert q.data.cell(0, "q").state == "known"
    cell = q.data.cell(1, "q")
    assert cell.state == "failed"
    assert "2.5 is not a whole number (a value is never rounded)" in cell.why


@pytest.mark.parametrize("column", [[1.0, 2.5], [1, 2]])
def test_a_float_parameter_takes_what_it_is_given(column):
    """int → float is passed as is (provisional, D68): nothing converted."""
    q = ran(kind_of_float, column)
    assert q.status == "completed"
    assert q.data.sheet["q"].tolist() == [type(v).__name__ for v in pd.Series(column).tolist()]


def test_a_bool_is_never_a_number():
    q = ran(flag, [True, False], name="b")
    assert q.data.sheet["q"].tolist() == ["bool", "bool"]
    q = ran(kind, [True, False])
    assert q.data.sheet["q"].tolist() == ["bool", "bool"]           # passed as it is, never 1 or 0
