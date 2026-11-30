"""Methods on picks (roadmap phase 4; owner, 2026-11-30: "pick needs to
work"). ``.tolist()``: an input modifier for that argument (grammar.md §5),
opening into ``mod.input.nest(…)`` and nothing else; checked against pandas."""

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


def share(x: float, ys: list[float]) -> float:
    return x / sum(ys)


def total(xs: list[float]) -> float:
    return float(sum(xs))


P = pd.DataFrame({"k": ["a", "b", "a"], "x": [1.0, 2.0, 3.0], "y": [1.0, 1.0, 2.0]})
SHARE, TOTAL = Tool.of(share), Tool.of(total)
X, Y = Pick("p", columns="x"), Pick("p", columns="y")


def opened(w, frame=P):
    o = open_(w, {"p": schema_of(frame)}, "s")
    assert o.expression is not None, o.problems
    return o


def ran(w, frame=P):
    r = run(opened(w, frame).expression, {"p": Table.of(frame, id="P")}, "s")
    assert r.output is not None and not r.problems, r.problems
    return r.output.frame()["s"].tolist()


# ── it opens into an input modifier, and nothing else ──────────────────────
def test_tolist_is_the_whole_column():
    o = opened(SHARE[mod.map()](X, ys=Y.tolist()))
    assert to_text(o.expression) == ('share[mod.input.nest("ys", over="all"), mod.calls.each_row(), '
                                     'mod.output.place("row")](x=wf["p"]["x"], ys=wf["p"]["y"])')


def test_tolist_by_is_the_rows_group():
    assert to_text(opened(SHARE[mod.map()](X, ys=Y.tolist(by="k"))).expression) == (
        'share[mod.input.nest("ys", over=group(by=wf["p"]["k"])), mod.calls.each_row(), '
        'mod.output.place("row")](x=wf["p"]["x"], ys=wf["p"]["y"])')


def test_tolist_window_counts_this_row_as_pandas_does():
    o = opened(TOTAL[mod.map()](xs=X.tolist(window=2)))
    assert 'over=window(1)' in to_text(o.expression)
    assert any("window=2" in s and "window(1)" in s for s in o.said)       # said, never silent
    assert 'over=window(1, by=wf["p"]["k"])' in to_text(
        opened(TOTAL[mod.map()](xs=X.tolist(window=2, by="k"))).expression)


def test_by_position_too():
    assert ran(SHARE[mod.map()](X, Y.tolist())) == ran(SHARE[mod.map()](X, ys=Y.tolist()))


def test_under_collapse_it_overrides_the_groups_nest():
    def spread(xs: list[float], ys: list[float]) -> float:
        return float(sum(xs) / sum(ys))
    o = opened(Tool.of(spread)[mod.collapse(by="k")](xs=X, ys=Y.tolist()))
    text = to_text(o.expression)
    assert 'mod.input.nest("xs", over="group")' in text and 'mod.input.nest("ys", over="all")' in text


def test_refusals_name_the_fix():
    with pytest.raises(TypeError, match=r'one column: wf\["p"\]\["…"\]\.tolist\(\)'):
        Pick("p").tolist()
    with pytest.raises(TypeError, match="window=n is 1 or more"):
        X.tolist(window=0)
    with pytest.raises(TypeError, match="mod.input.nest"):     # the canonical form has no methods
        SHARE[mod.calls.each_row()](x=X, ys=Y.tolist())


# ── against pandas ──────────────────────────────────────────────────────────
@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.lists(st.tuples(st.sampled_from("ab"), st.floats(-9, 9), st.floats(1, 9)),
                min_size=1, max_size=8), st.integers(1, 4))
def test_tolist_matches_pandas(data, n):
    f = pd.DataFrame(data, columns=["k", "x", "y"])
    close = lambda a, b: len(a) == len(b) and all(abs(p - q) < 1e-9 for p, q in zip(a, b))  # noqa: E731
    assert close(ran(SHARE[mod.map()](X, ys=Y.tolist()), f), (f["x"] / f["y"].sum()).tolist())
    assert close(ran(SHARE[mod.map()](X, ys=Y.tolist(by="k")), f),
                 (f["x"] / f.groupby("k")["y"].transform("sum")).tolist())
    assert close(ran(TOTAL[mod.map()](xs=X.tolist(window=n)), f),
                 f["x"].rolling(n, min_periods=1).sum().tolist())
    assert close(ran(TOTAL[mod.map()](xs=X.tolist(window=n, by="k")), f),
                 f.groupby("k")["x"].transform(lambda s: s.rolling(n, min_periods=1).sum()).tolist())
