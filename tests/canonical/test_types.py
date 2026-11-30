"""Core's own column types over pandas (roadmap phase 3, foundation 4;
owner, 2026-11-29: "pandas underneath")."""

from __future__ import annotations

import datetime
import sys
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical.types import (DECLARED, OBSERVED, UNKNOWN, Column, Rows,
                                               Schema, conforms, fits, schema_of)

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402


class LoHi(NamedTuple):
    lo: int
    hi: int


def described(frame: pd.DataFrame) -> list[tuple]:
    return [(c.name, c.type, c.certainty, c.gaps) for c in schema_of(frame).columns]


# ── reading types off data: pandas' quirks stop here ────────────────────────
def test_each_dtype_is_a_python_type():
    frame = pd.DataFrame({
        "i": [1, 2], "f": [1.5, 2.0], "b": [True, False], "s": ["a", "b"],
        "t": pd.to_datetime(["2026-01-01", "2026-01-02"]), "I": pd.array([1, None], dtype="Int64"),
        "S": pd.array(["a", None], dtype="string")})
    assert described(frame) == [
        ("i", int, OBSERVED, False), ("f", float, OBSERVED, False), ("b", bool, OBSERVED, False),
        ("s", str, OBSERVED, False), ("t", datetime.datetime, OBSERVED, False),
        ("I", int, OBSERVED, True), ("S", str, OBSERVED, True)]
    assert schema_of(frame).rows == Rows.exactly(2)


def test_an_int_column_with_a_gap_is_float_as_pandas_holds_it_and_says_its_gap():
    assert described(pd.DataFrame({"n": [1, None]})) == [("n", float, OBSERVED, True)]


def test_an_object_column_is_the_union_of_its_values_types():
    frame = pd.DataFrame({"m": pd.Series([1, "a", None], dtype=object),
                          "l": pd.Series([[1, 2], [3.5]], dtype=object).reindex([0, 1, 2]),
                          "r": pd.Series([LoHi(1, 2), LoHi(3, 4), None], dtype=object),
                          "e": pd.Series([None, None, None], dtype=object)})
    assert described(frame) == [
        ("m", int | str, OBSERVED, True), ("l", list[float] | list[int], OBSERVED, True),
        ("r", LoHi, OBSERVED, True), ("e", None, UNKNOWN, True)]


def test_names_are_text_and_unique():
    with pytest.raises(TypeError, match="tidy them first"):
        schema_of(pd.DataFrame({0: [1]}))
    with pytest.raises(ValueError, match="unique: a twice"):
        Schema((Column("a"), Column("a")))


# ── does a value fit ────────────────────────────────────────────────────────
@pytest.mark.parametrize("value, hint, ok", [
    (1, int, True), (True, int, False), (True, bool, True), (1, float, False),
    (1.0, float, True), (None, int, False), (None, int | None, True),
    (float("nan"), float, False), (float("nan"), float | None, True),
    ([1, 2], list[int], True), ([1, "a"], list[int], False), ([1, "a"], list[int | str], True),
    ({"a": 1}, dict[str, int], True), ({"a": "x"}, dict[str, int], False),
    ((1, "a"), tuple[int, str], True), ((1, 2, 3), tuple[int, ...], True),
    (LoHi(1, 2), LoHi, True), ((1, 2), LoHi, False), ("x", None, True),
])
def test_a_value_fits_its_type(value, hint, ok):
    assert fits(value, hint) is ok


# ── checking data against what the plan said ────────────────────────────────
def test_data_that_differs_from_its_plan_is_named():
    plan = Schema((Column("a", int, DECLARED, gaps=False), Column("b", str, DECLARED)),
                  Rows(1, 2))
    assert conforms(plan, pd.DataFrame({"a": [1, 2], "b": ["x", "y"]})) == ()
    found = conforms(plan, pd.DataFrame({"a": [1.0, None, 3.0], "b": ["x", 2, "z"]}))
    assert any("3 rows" in f and "at most 2" in f for f in found)
    assert any("'a' has a gap at row 1" in f for f in found)
    assert any("'a' holds 1.0 at row 0" in f and "int" in f for f in found)
    assert any("'b' holds 2 at row 1" in f for f in found)
    assert conforms(plan, pd.DataFrame({"b": ["x"], "a": [1]})) == (
        "columns ['b', 'a'], where the plan said ['a', 'b']",)


def test_an_unknown_type_accepts_any_value():
    assert conforms(Schema((Column("a"),)), pd.DataFrame({"a": [1, "x", None]})) == ()


# ── the property: data always conforms to its own schema ────────────────────
cells = st.one_of(st.none(), st.integers(-5, 5), st.floats(allow_nan=True), st.text(max_size=3),
                  st.booleans(), st.lists(st.integers(-3, 3), max_size=3),
                  st.dictionaries(st.text(max_size=2), st.integers(-3, 3), max_size=2))
typed = st.one_of(
    st.lists(st.integers(-10**9, 10**9), max_size=6).map(lambda v: pd.Series(v, dtype="int64")),
    st.lists(st.one_of(st.none(), st.integers(-9, 9)), max_size=6).map(
        lambda v: pd.Series(pd.array(v, dtype="Int64"))),
    st.lists(st.floats(), max_size=6).map(lambda v: pd.Series(v, dtype="float64")),
    st.lists(st.booleans(), max_size=6).map(lambda v: pd.Series(v, dtype=bool)),
    st.lists(st.one_of(st.none(), st.text(max_size=3)), max_size=6).map(
        lambda v: pd.Series(pd.array(v, dtype="string"))),
    st.lists(cells, max_size=6).map(lambda v: pd.Series(v, dtype=object)),
)


@st.composite
def frames(draw):
    n = draw(st.integers(0, 5))
    cols = draw(st.lists(typed, max_size=4))
    data = {f"c{i}": s.iloc[:n].reindex(range(n)) if len(s) < n else s.iloc[:n].reset_index(drop=True)
            for i, s in enumerate(cols)}
    return pd.DataFrame(data, index=range(n))


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(frames())
def test_any_frame_conforms_to_its_own_schema(frame):
    assert conforms(schema_of(frame), frame) == ()


def test_numpy_scalars_are_python_values():
    frame = pd.DataFrame({"a": np.array([1, 2], dtype=np.int32)})
    assert described(frame) == [("a", int, OBSERVED, False)]
    assert conforms(schema_of(frame), frame) == ()
