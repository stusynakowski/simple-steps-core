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


# ── the methods that compute: core's cell tools, each method a step of its own ─
from simple_steps_core.canonical import core, from_text  # noqa: E402
from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.canonical.workflow import Workflow

AGGREGATES = ("sum", "mean", "min", "max", "count")


def step(computed, frame=P):
    r = run(opened(computed, frame).expression, {"p": Table.of(frame, id="P")}, "s")
    assert r.output is not None and not r.problems, r.problems
    return r.output.frame()


def test_an_aggregate_is_one_row_or_one_per_group():
    assert to_text(opened(X.sum()).expression) == \
        'core.total[mod.input.nest("values", over="all"), mod.calls.once()](values=wf["p"]["x"])'
    assert to_text(opened(X.mean(by="k")).expression) == (
        'core.mean[mod.input.nest("values", over="group"), mod.calls.each_group(by=wf["p"]["k"]), '
        'mod.output.place("new_row")](values=wf["p"]["x"])')
    assert step(X.sum())["s"].tolist() == [6.0]


def test_the_per_row_ones_keep_the_rows():
    assert to_text(opened(X.cumsum()).expression) == (
        'core.total[mod.input.nest("values", over=window()), mod.calls.each_row(), '
        'mod.output.place("row")](values=wf["p"]["x"])')
    assert to_text(opened(X.rank(by="k")).expression) == (
        'core.rank[mod.input.nest("values", over=group(by=wf["p"]["k"])), mod.calls.each_row(), '
        'mod.output.place("row")](value=wf["p"]["x"], values=wf["p"]["x"])')
    assert to_text(opened(X.shift(2)).expression) == (
        'core.shift[mod.input.nest("values", over=window(2)), mod.calls.each_row(), '
        'mod.output.place("row")](values=wf["p"]["x"], n=2)')
    o = opened(X.cumsum(window=2))
    assert 'over=window(1)' in to_text(o.expression)
    assert any("pandas gives a gap" in s for s in o.said)            # where it differs, said


def test_the_canonical_text_reads_back():
    for c in (X.sum(), X.mean(by="k"), X.cumsum(window=3, by="k"), X.rank(), X.shift(by="k")):
        e = opened(c).expression
        assert from_text(to_text(e)) == e


def test_as_a_kernel_step():
    k = Kernel(Workflow())
    k.workflow["p"] = P
    k.workflow["q"] = Pick("p", columns="x").cumsum()
    k.run("q")
    assert k.table("q").frame()["q"].tolist() == [1.0, 3.0, 6.0]


def test_methods_refuse_what_they_cant_do():
    with pytest.raises(TypeError, match=r'one column'):
        Pick("p").sum()
    with pytest.raises(TypeError, match="shift"):
        X.shift(0)
    o = open_(SCALE[mod.map()](X, s=Y.cumsum()), {"p": schema_of(P)}, "s")   # keeps the rows: R17 (a)
    assert to_text(o.expression).endswith('(x=wf["p"]["x"], s=wf["s__s"]["s__s"])')
    with pytest.raises(TypeError, match="step of its own"):
        core.total[mod.calls.once()](values=X.sum())


def _same(a, b):
    na = lambda v: v is None or v != v  # noqa: E731
    return len(a) == len(b) and all((na(p) and na(q)) or (not na(p) and not na(q) and abs(p - q) < 1e-9)
                                    for p, q in zip(a, b))


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.lists(st.tuples(st.sampled_from("ab"), st.one_of(st.none(), st.integers(-5, 5).map(float))),
                min_size=1, max_size=8), st.integers(1, 3))
def test_methods_match_pandas(data, n):
    f = pd.DataFrame(data, columns=["k", "x"]).astype({"x": float})
    g = f.groupby("k", sort=False)["x"]
    for m in AGGREGATES:
        assert _same(step(getattr(X, m)(), f)["s"].tolist(), [getattr(f["x"], m)()]), m
        mine = step(getattr(X, m)(by="k"), f).set_index("k")["s"]
        assert _same(mine.tolist(), getattr(g, m)().reindex(mine.index).tolist()), m
    assert _same(step(X.rank(), f)["s"].tolist(), f["x"].rank().tolist())
    assert _same(step(X.rank(by="k"), f)["s"].tolist(), g.rank().tolist())
    assert _same(step(X.shift(n), f)["s"].tolist(), f["x"].shift(n).tolist())
    assert _same(step(X.shift(n, by="k"), f)["s"].tolist(), g.shift(n).tolist())
    rolled = f["x"].rolling(n, min_periods=1).sum().fillna(0.0)   # only gaps: 0 here, a gap in pandas
    assert _same(step(X.cumsum(window=n), f)["s"].tolist(), rolled.tolist())
    full = f.dropna()                    # a gap row: pandas' cumsum gives a gap there, ours the total so far
    assert _same(step(X.cumsum(), full)["s"].tolist(), full["x"].cumsum().tolist())
    assert _same(step(X.cumsum(by="k"), full)["s"].tolist(), full.groupby("k")["x"].cumsum().tolist())


def test_each_group_with_no_key_is_refused_for_every_cell_tool_never_a_crash():
    from simple_steps_core.canonical.cells import CELL_TOOLS
    from simple_steps_core.canonical.plan import plan
    for name in CELL_TOOLS:
        problems = plan(getattr(core, name)[mod.calls.each_group()](), {}, "s").problems
        assert any(p.condition == "RF2" for p in problems), name


# ── a method as an argument: a step of its own, named <step>__<parameter> ──
def scale(x: float, s: float) -> float:
    return x / s


SCALE = Tool.of(scale)


def test_an_aggregate_as_an_argument_is_its_own_step_read_as_one_fixed_cell():
    o = opened(SCALE[mod.map()](X, s=Y.sum()))
    assert [(n, to_text(e)) for n, e in o.steps] == [
        ("s__s", 'core.total[mod.input.nest("values", over="all"), mod.calls.once()](values=wf["p"]["y"])')]
    assert to_text(o.expression) == ('scale[mod.calls.each_row(), mod.output.place("row")]'
                                     '(x=wf["p"]["x"], s=wf["s__s"][0]["s__s"])')
    assert any("s__s" in line for line in o.said)


def test_by_group_it_is_looked_up_on_the_key():
    o = opened(SCALE[mod.map()](X, s=Y.sum(by="k")))
    assert to_text(o.steps[0][1]).startswith('core.total[mod.input.nest("values", over="group"), '
                                             'mod.calls.each_group(by=wf["p"]["k"])')
    assert to_text(o.expression) == ('scale[mod.input.lookup("s", on="k"), mod.calls.each_row(), '
                                     'mod.output.place("row")](x=wf["p"]["x"], s=wf["s__s"]["s__s"])')


def test_in_a_kernel_against_pandas():
    k = Kernel(Workflow(tools=[scale]))
    k.workflow["p"] = P
    k.workflow["s"] = SCALE[mod.map()](X, s=Y.sum())
    k.workflow["g"] = SCALE[mod.map()](X, s=Y.mean(by="k"))
    assert k.steps == ("p", "s__s", "s", "g__s", "g")
    k.run("s")
    k.run("g")
    assert k.table("s").frame()["s"].tolist() == (P["x"] / P["y"].sum()).tolist()
    assert k.table("g").frame()["g"].tolist() == (P["x"] / P.groupby("k")["y"].transform("mean")).tolist()
    k.workflow["s"] = SCALE[mod.map()](X, s=Y.max())                 # given again: its step changes, in place
    assert k.steps == ("p", "s__s", "s", "g__s", "g")
    k.run("s")
    assert k.table("s").frame()["s"].tolist() == (P["x"] / 2.0).tolist()


def test_a_step_of_yours_by_that_name_is_never_replaced():
    k = Kernel(Workflow(tools=[scale]))
    k.workflow["p"] = P
    k.workflow["s__s"] = pd.DataFrame({"mine": [1]})
    with pytest.raises(ValueError, match="'s__s' is a step of yours"):
        k.workflow["s"] = SCALE[mod.map()](X, s=Y.sum())
    assert k.table("s__s").frame()["mine"].tolist() == [1]


def minus(x: float | None, s: float | None) -> float | None:
    return None if x is None or s is None or s != s else x - s


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.lists(st.tuples(st.sampled_from("ab"), st.one_of(st.none(), st.integers(-5, 5).map(float))),
                min_size=1, max_size=8), st.sampled_from(AGGREGATES), st.booleans())
def test_an_aggregate_as_an_argument_is_pandas_transform(data, m, grouped):
    f = pd.DataFrame(data, columns=["k", "x"]).astype({"x": float})
    k = Kernel(Workflow(tools=[minus]))
    k.workflow["p"] = f
    if k.state("p").state == "invalid":                 # only in memory (D16): saved, then read
        import tempfile
        k.save(tempfile.mkdtemp())
    k.workflow["s"] = Tool.of(minus)[mod.map()](X, s=getattr(X, m)(by="k" if grouped else None))
    k.run("s")
    theirs = f.groupby("k")["x"].transform(m) if grouped else pd.Series([getattr(f["x"], m)()] * len(f))
    expected = [None if (x != x or t != t) else x - t for x, t in zip(f["x"], theirs)]
    assert _same(k.table("s").frame()["s"].tolist(), expected)
