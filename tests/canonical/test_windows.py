"""Windows (owner, 2026-11-30: window(n), window(), by=) against pandas, and
seeded sampling (take.md §G.2)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical import Pick, Tool, Window, core, mod
from simple_steps_core.canonical.run import run
from simple_steps_core.canonical.table import Table

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402


def total(xs: list[float]) -> float:
    return float(sum(x for x in xs if x is not None))


def windowed(t, w):
    e = Tool.of(total)[mod.input.nest("xs", over=w), mod.calls.each_row()](xs=Pick("p", columns="x"))
    r = run(e, {"p": t}, "s")
    assert r.output is not None and not r.problems, r.problems
    return r.output.frame()["s"].tolist()


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.lists(st.tuples(st.sampled_from("ab"), st.floats(-9, 9)), min_size=1, max_size=8),
       st.integers(0, 3))
def test_windows_are_pandas_cumsum_and_rolling(data, n):
    f = pd.DataFrame(data, columns=["k", "x"])
    t = Table.of(f, id="P")
    by = Pick("p", columns="k")
    close = lambda a, b: all(abs(x - y) < 1e-9 for x, y in zip(a, b)) and len(a) == len(b)  # noqa: E731
    assert close(windowed(t, Window()), f["x"].cumsum().tolist())
    assert close(windowed(t, Window(None, by)), f.groupby("k")["x"].cumsum().tolist())
    assert close(windowed(t, Window(n)), f["x"].rolling(n + 1, min_periods=1).sum().tolist())
    assert close(windowed(t, Window(n, by)),
                 f.groupby("k")["x"].rolling(n + 1, min_periods=1).sum().reset_index(level=0, drop=True)
                 .sort_index().tolist())


def test_a_window_by_a_key_from_other_rows_is_refused():
    other = Table.of(pd.DataFrame({"k": ["a"]}), id="Q")
    e = Tool.of(total)[mod.input.nest("xs", over=Window(None, Pick("q", columns="k"))), mod.calls.each_row()](
        xs=Pick("p", columns="x"))
    r = run(e, {"p": Table.of(pd.DataFrame({"x": [1.0]}), id="P"), "q": other}, "s")
    assert r.problems[0].condition == "R17"


# ── sampling: seeded ────────────────────────────────────────────────────────
T = Table.of(pd.DataFrame({"i": list(range(10))}), id="P")


def sample(**s):
    return run(core.take[mod.calls.once()](table=Pick("p"), **s), {"p": T}, "s")


def test_a_sample_is_seeded_the_same_seed_the_same_rows_in_table_order():
    a, b = sample(sample=4, seed=7), sample(sample=4, seed=7)
    rows = a.output.frame()["i"].tolist()
    assert rows == b.output.frame()["i"].tolist() and rows == sorted(rows) and len(rows) == 4


def test_a_sample_needs_a_seed_and_no_more_rows_than_there_are():
    assert sample(sample=4).problems[0].condition == "TK27"
    assert sample(sample=11, seed=1).problems[0].condition == "TK27"
    assert sample(seed=1).problems[0].condition == "RF8"
