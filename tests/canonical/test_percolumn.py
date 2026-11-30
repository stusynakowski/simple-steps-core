"""One call per column (pivot-fill-columns.md §3, PC1–PC7), against pandas."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical import Pick, Tool, mod
from simple_steps_core.canonical.run import Cancel, run
from simple_steps_core.canonical.table import CellId, CellState, Table

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402


def mean(values: list[float]) -> float:
    return float(sum(values) / len(values))


def centre(values: list[float]) -> list[float]:
    m = sum(values) / len(values)
    return [v - m for v in values]


def rank(values: list[float]) -> list[float]:
    return pd.Series(values).rank().tolist()


def named(values: list, column: str) -> str:
    return f"{column}:{len(values)}"


def short(values: list[float]) -> list[float]:
    return values[:1]


def boom(values: list[float]) -> float:
    if values[0] > 5:
        raise ValueError("too big")
    return 0.0


def untyped(values):
    return sum(values)


def each(tool, table, pick=None):
    e = Tool.of(tool)[mod.calls.each_column()](values=pick or Pick("p", columns=("a", "b")))
    r = run(e, {"p": table}, "s")
    assert r.output is not None and not [p for p in r.problems if p.condition == "PL1"], r.problems
    return r


T = Table.of(pd.DataFrame({"a": [1.0, 2.0, 6.0], "b": [10.0, 20.0, 30.0]}), id="P")


def test_pc2_one_value_a_summary_row():
    r = each(mean, T)
    assert r.output.frame().to_dict("list") == {"a": [3.0], "b": [20.0]} and r.calls == 2
    o = r.output
    assert o.came_from(o.cell(0, "b")) == tuple(CellId("P", i, 1) for i in range(3))     # PC7


def test_pc3_a_value_per_row_on_the_rows():
    r = each(centre, T)
    assert r.output.frame().to_dict("list") == {"a": [-2.0, -1.0, 3.0], "b": [-10.0, 0.0, 10.0]}
    assert r.output.came_from(r.output.cell(2, "a")) == (CellId("P", 2, 0),)             # PC7


def test_pc1_a_column_parameter_gets_the_name():
    assert each(named, T).output.frame().to_dict("list") == {"a": ["a:3"], "b": ["b:3"]}


def test_pc4_another_length_fails_its_column():
    o = each(short, T).output
    assert "returned 1 values for 3 rows (PC4)" in o.state(o.cell(0, "a")).reason


def test_pc6_a_failure_fails_its_own_column_the_others_run():
    o = each(boom, Table.of(pd.DataFrame({"a": [1.0], "b": [9.0]}), id="P")).output
    assert o.frame()["a"].tolist() == [0.0] and o.state(o.cell(0, "b")).state == "failed"


def test_an_input_failure_blocks_its_column():
    t = T.with_states({T.cell(1, "a"): CellState("failed", "x")})
    o = each(mean, t).output
    assert o.state(o.cell(0, "a")).state == "blocked" and o.frame()["b"].tolist() == [20.0]


def test_with_no_return_type_the_result_decides():
    assert each(untyped, T).output.frame().to_dict("list") == {"a": [9.0], "b": [60.0]}


def test_it_cancels_between_columns():
    c = Cancel()
    r = run(Tool.of(mean)[mod.calls.each_column()](values=Pick("p", columns=("a", "b"))), {"p": T}, "s",
            cancel=c, on_event=lambda e: c.cancel())
    assert r.cancelled and r.output.state(r.output.cell(0, "b")).state == "pending"


def test_its_expression_conditions():
    two = Tool.of(mean)[mod.calls.each_column()](values=Pick("p"), extra=Pick("p"))
    assert run(two, {"p": T}, "s").problems[0].condition in ("PC1", "RF3")
    placed = Tool.of(mean)[mod.calls.each_column(), mod.output.place("row")](values=Pick("p"))
    assert run(placed, {"p": T}, "s").problems[0].condition in ("R18", "PC1")     # its own row: each row


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.lists(st.tuples(st.floats(-9, 9), st.floats(-9, 9)), min_size=1, max_size=6))
def test_it_is_pandas_agg_and_apply_column_by_column(data):
    f = pd.DataFrame(data, columns=["a", "b"])
    t = Table.of(f, id="P")
    close = lambda x, y: all(abs(p - q) < 1e-9 for p, q in zip(x, y)) and len(x) == len(y)  # noqa: E731
    got = each(mean, t).output.frame()
    assert close(got.iloc[0].tolist(), f.agg("mean").tolist())
    got = each(centre, t).output.frame()
    assert all(close(got[c].tolist(), (f[c] - f[c].mean()).tolist()) for c in "ab")
    got = each(rank, t).output.frame()
    assert all(close(got[c].tolist(), f[c].rank().tolist()) for c in "ab")
