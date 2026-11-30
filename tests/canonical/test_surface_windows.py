"""Proposed spellings (roadmap step 1, awaiting the owner's yes; branch
phase4-proposed): mod.transform(by=), mod.rolling(n, by=), mod.expanding(by=),
each opening into one canonical form; checked against pandas."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical import Pick, Tool, mod, to_text
from simple_steps_core.canonical.run import run
from simple_steps_core.canonical.surface import open_
from simple_steps_core.canonical.table import Table
from simple_steps_core.canonical.types import schema_of

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402


def total(x: list[float]) -> float:
    return float(sum(v for v in x if v is not None))


TOTAL = Tool.of(total)
P = pd.DataFrame({"k": ["a", "b", "a"], "x": [1.0, 2.0, 3.0]})


def opened(w, frame=P):
    o = open_(w, {"p": schema_of(frame)}, "s")
    assert o.expression is not None, o.problems
    return o


def ran(w, frame=P):
    r = run(opened(w, frame).expression, {"p": Table.of(frame, id="P")}, "s")
    assert r.output is not None and not r.problems, r.problems
    return r.output.frame()["s"].tolist()


def test_transform_is_the_group_beside_each_row():
    assert to_text(opened(TOTAL[mod.transform(by="k")](Pick("p"))).expression) == (
        'total[mod.input.nest("x", over=group(by=wf["p"]["k"])), mod.calls.each_row(), '
        'mod.output.place("row")](x=wf["p"]["x"])')


def test_rolling_counts_this_row_as_pandas_and_says_so():
    o = opened(TOTAL[mod.rolling(2)](Pick("p", columns="x")))
    assert to_text(o.expression) == ('total[mod.input.nest("x", over=window(1)), mod.calls.each_row(), '
                                     'mod.output.place("row")](x=wf["p"]["x"])')
    assert any("window(1)" in s for s in o.said)
    assert 'window(1, by=wf["p"]["k"])' in to_text(opened(TOTAL[mod.rolling(2, by="k")](Pick("p", columns="x"))).expression)


def test_expanding_is_every_row_from_the_first():
    assert 'over=window()' in to_text(opened(TOTAL[mod.expanding()](Pick("p", columns="x"))).expression)
    assert 'over=window(by=wf["p"]["k"])' in to_text(
        opened(TOTAL[mod.expanding(by="k")](Pick("p", columns="x"))).expression)


def test_refusals():
    with pytest.raises(TypeError, match="rolling"):
        mod.rolling(0)
    with pytest.raises(TypeError, match="by"):
        mod.transform()


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.lists(st.tuples(st.sampled_from("ab"), st.integers(-5, 5).map(float)), min_size=1, max_size=8),
       st.integers(1, 4))
def test_against_pandas(data, n):
    f = pd.DataFrame(data, columns=["k", "x"])
    x = Pick("p", columns="x")
    g = f.groupby("k")["x"]
    assert ran(TOTAL[mod.transform(by="k")](x), f) == g.transform("sum").tolist()
    assert ran(TOTAL[mod.rolling(n)](x), f) == f["x"].rolling(n, min_periods=1).sum().tolist()
    assert ran(TOTAL[mod.rolling(n, by="k")](x), f) == g.transform(
        lambda s: s.rolling(n, min_periods=1).sum()).tolist()
    assert ran(TOTAL[mod.expanding()](x), f) == f["x"].expanding().sum().tolist()
    assert ran(TOTAL[mod.expanding(by="k")](x), f) == g.cumsum().tolist()
