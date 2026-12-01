"""R17, (a) (owner, 2026-11-30: "a) is fine"): a step whose rows are the
call's rows one to one, as core recorded them, is read row by row, matched
through relate; any other step's rows are still refused."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical import Pick, Tool, Window, core, mod
from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.canonical.workflow import Workflow
from simple_steps_core.canonical.rows import Col, Test

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402

P = pd.DataFrame({"k": ["a", "b", "a"], "x": [1.0, 2.0, 3.0]})
X = Pick("p", columns="x")


def minus(x: float | None, s: float | None) -> float | None:
    return None if x is None or s is None or s != s else x - s


def double(x: float) -> float:
    return 2 * x


def hot(x: float) -> bool:
    return x > 1


def kernel():
    k = Kernel(tools=[minus, double, hot])
    k.workflow["p"] = P
    return k


def test_a_step_made_row_by_row_is_read_row_by_row():
    k = kernel()
    k.workflow["q"] = core.total[mod.input.nest("values", over=Window()), mod.calls.each_row(),
                        mod.output.place("row")](values=X)
    k.workflow["s"] = Tool.of(minus)[mod.calls.each_row(), mod.output.place("row")](x=X, s=Pick("q", columns="q"))
    assert k._planned("s").valid, k._planned("s").problems
    k._run("s")
    assert k._table("s").frame()["s"].tolist() == [0.0, -1.0, -3.0]


def test_through_a_chain_and_from_the_call_s_row_part():
    k = kernel()
    k.workflow["d"] = Tool.of(double)[mod.calls.each_row(), mod.output.place("row")](x=X)
    k.workflow["dd"] = Tool.of(double)[mod.calls.each_row(), mod.output.place("row")](x=Pick("d", columns="d"))
    k.workflow["s"] = Tool.of(minus)[mod.calls.each_row(), mod.output.place("row")](
        x=Pick("p", Test(Col("k"), "==", "a"), "x"), s=Pick("dd", columns="dd"))
    k._run("s")
    assert k._table("s").frame()["s"].tolist() == [-3.0, -9.0]           # rows 0 and 2: 1-4, 3-12


def test_rows_that_arent_one_to_one_are_still_refused():
    k = kernel()
    k.workflow["f"] = Tool.of(hot)[mod.calls.each_row(), mod.output.keep_if()](x=X)      # drops a row
    k.workflow["s"] = Tool.of(minus)[mod.calls.each_row(), mod.output.place("row")](x=X, s=Pick("f", columns="x"))
    assert [p.condition for p in k._planned("s").problems] == ["R17"]
    k.workflow["d"] = Tool.of(double)[mod.calls.each_row(), mod.output.place("row")](x=X)
    k.workflow["s2"] = Tool.of(minus)[mod.calls.each_row(), mod.output.place("row")](     # a row part on it
        x=X, s=Pick("d", Test(Col("d"), ">", 2.0), "d"))
    assert [p.condition for p in k._planned("s2").problems] == ["R17"]


def test_planned_before_run_and_after_alike():
    k = kernel()
    k.workflow["d"] = Tool.of(double)[mod.calls.each_row(), mod.output.place("row")](x=X)
    k.workflow["s"] = Tool.of(minus)[mod.calls.each_row(), mod.output.place("row")](x=X, s=Pick("d", columns="d"))
    before = k._planned("s")
    k._run("d")
    assert before.valid and k._planned("s").valid


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.lists(st.tuples(st.sampled_from("ab"), st.one_of(st.none(), st.integers(-5, 5).map(float))),
                min_size=1, max_size=8), st.sampled_from(["cumsum", "rank", "shift"]), st.booleans())
def test_the_methods_that_keep_the_rows_as_an_argument_are_pandas(data, m, grouped):
    f = pd.DataFrame(data, columns=["k", "x"]).astype({"x": float})
    k = Kernel(tools=[minus])
    k.workflow["p"] = f
    if k._state("p").state == "invalid":                 # only in memory (D16): saved, then read
        import tempfile
        k.save(tempfile.mkdtemp())
    by = "k" if grouped else None
    k.workflow["s"] = Tool.of(minus)[mod.map()](X, s=getattr(X, m)(by=by))
    assert k.workflow.steps == ("p", "s__s", "s")
    k._run("s")
    g = f.groupby("k")["x"] if grouped else f["x"]
    theirs = {"cumsum": lambda: (g.transform(lambda v: v.fillna(0).cumsum()) if grouped
                                 else f["x"].fillna(0).cumsum()),
              "rank": lambda: g.rank(), "shift": lambda: g.shift(1)}[m]()
    expected = [None if (x != x or t != t) else x - t for x, t in zip(f["x"], theirs)]
    mine = k._table("s").frame()["s"].tolist()
    na = lambda v: v is None or v != v  # noqa: E731
    assert len(mine) == len(expected) and all(
        (na(a) and na(b)) or (not na(a) and not na(b) and abs(a - b) < 1e-9) for a, b in zip(mine, expected))


def test_lineage_names_the_cell_each_call_read_in_the_other_step():
    k = Kernel(tools=[minus, double])
    k.workflow["p"] = pd.DataFrame({"k": ["z", "a", "b", "a"], "x": [9.0, 1.0, 2.0, 3.0]})
    k.workflow.edit("p", lambda t: t.delete_rows([0]))                 # p's row ids are no longer d's
    k.workflow["d"] = Tool.of(double)[mod.calls.each_row(), mod.output.place("row")](x=X)
    k.workflow["q"] = pd.DataFrame({"y": [100.0, 200.0]})
    k.workflow["s"] = Tool.of(minus)[mod.calls.each_row(), mod.output.place("row")](x=X, s=Pick("d", columns="d"))
    k.workflow["f"] = Tool.of(minus)[mod.calls.each_row(), mod.output.place("row")](x=X, s=Pick("q", 1, "y"))
    k._run("s")
    k._run("f")
    tables = {k._table(n).id: k._table(n) for n in ("p", "d", "q")}
    for step, other in (("s", {2.0, 4.0, 6.0}), ("f", {200.0})):
        out = k._table(step)
        for i in range(len(out.row_ids)):
            read = [tables[c.table].value(c) for c in out.came_from(out.cell(i, step))
                    if c.table != k._table("p").id]
            assert len(read) == 1 and read[0] in other, (step, i, read)
            assert read[0] == {"s": [2.0, 4.0, 6.0], "f": [200.0] * 3}[step][i]


# ── loosened (owner, 2026-11-30: "yes, build it"): every row the call goes
# over has exactly one row there ────────────────────────────────────────────
def parts(name: str) -> list[str]:
    return name.split("-")


def add(a: float, b: float) -> float:
    return a + b


def tot(xs: list[float]) -> float:
    return float(sum(xs))


def wide():
    k = Kernel(tools=[minus, double, hot, parts, add, tot])
    k.workflow["p"] = pd.DataFrame({"k": ["a", "b", "a"], "x": [1.0, 2.0, 3.0], "name": ["a-b", "c", "d-e"]})
    k.workflow["d"] = Tool.of(double)[mod.calls.each_row(), mod.output.place("row")](x=X)
    k.workflow["f"] = Tool.of(hot)[mod.calls.each_row(), mod.output.keep_if()](x=X)
    k.workflow["e"] = Tool.of(parts)[mod.calls.each_row(), mod.output.unnest(into="rows"),
                            mod.output.keep_input()](name=Pick("p", columns="name"))
    k.workflow["g"] = Tool.of(tot)[mod.input.nest("xs", over="group"), mod.calls.each_group(by=Pick("p", columns="k")),
                          mod.output.place("new_row")](xs=X)
    return k


EACH = (mod.calls.each_row(), mod.output.place("row"))


def test_over_a_filtered_step_reading_where_its_rows_came_from():
    for run_first in (False, True):
        k = wide()
        if run_first:
            k._run("f")
        k.workflow["s"] = Tool.of(add)[EACH](a=Pick("f", columns="x"), b=Pick("p", columns="x"))
        assert k._planned("s").valid, k._planned("s").problems
        k._run("s")
        assert k._table("s").frame()["s"].tolist() == [4.0, 6.0]          # f keeps 2.0 and 3.0


def test_over_an_expanded_step_and_through_a_step_made_row_by_row():
    k = wide()
    k.workflow["s"] = Tool.of(add)[EACH](a=Pick("e", columns="x"), b=Pick("d", columns="d"))
    k._run("s")
    assert k._table("s").frame()["s"].tolist() == [3.0, 3.0, 6.0, 9.0, 9.0]  # x + 2x, each part of its row
    k.workflow["t"] = Tool.of(add)[EACH](a=Pick("f", columns="x"), b=Pick("d", columns="d"))
    k._run("t")
    assert k._table("t").frame()["t"].tolist() == [6.0, 9.0]


def test_still_refused_where_a_row_would_have_nothing_or_several():
    k = wide()
    k.workflow["s1"] = Tool.of(add)[EACH](a=X, b=Pick("f", columns="x"))          # p's row 0 has no row in f
    k.workflow["s2"] = Tool.of(add)[EACH](a=X, b=Pick("e", columns="x"))          # p's rows have several in e
    k.workflow["s3"] = Tool.of(add)[EACH](a=Pick("g", columns="g"), b=X)          # a group has many rows of p
    for s in ("s1", "s2", "s3"):
        assert [p.condition for p in k._planned(s).problems] == ["R17"], s


def test_lineage_names_the_row_read():
    k = wide()
    k.workflow["s"] = Tool.of(add)[EACH](a=Pick("e", columns="x"), b=Pick("d", columns="d"))
    k._run("s")
    s, d = k._table("s"), k._table("d")
    read = [[d.value(c) for c in s.came_from(s.cell(i, "s")) if c.table == d.id] for i in range(5)]
    assert read == [[2.0], [2.0], [4.0], [6.0], [6.0]]
