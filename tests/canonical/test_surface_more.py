"""The rest of today's shorthands, each opening into one canonical form and
running as today's engine runs it (roadmap phase 4; shorthands.md)."""

from __future__ import annotations

import pandas as pd

import simple_steps_core as old
from simple_steps_core.canonical import Pick, Tool, mod, to_text
from simple_steps_core.canonical.run import run
from simple_steps_core.canonical.surface import cross, join, open_, stack, zip_
from simple_steps_core.canonical.table import Table
from simple_steps_core.canonical.types import schema_of

P = pd.DataFrame({"k": ["b", "a", "b"], "t": [3.0, 1.0, 2.0], "d": [{"x": 1}, {"x": 2, "y": 3}, {"x": 4}]})
Q = pd.DataFrame({"k": ["a", "b"], "w": [10, 20]})
FRAMES = {"p": P, "q": Q}


def mine(written, frames=FRAMES):
    tables = {n: Table.of(f, id=n.upper()) for n, f in frames.items()}
    o = open_(written, {n: schema_of(f) for n, f in frames.items()}, "s")
    assert o.expression is not None, o.problems
    r = run(o.expression, tables, "s")
    assert r.output is not None and not r.problems, r.problems
    return r.output.frame(), to_text(o.expression)


def today(make, tools=(), frames=FRAMES):
    k = old.Kernel(old.Catalog(tools=[old.tool(t) for t in tools]))
    for n, f in frames.items():
        k[n] = f
    k["s"] = make()
    k.run("s")
    data = k.step("s").output.data
    return data[[c for c in data.columns if not str(c).startswith("#")]].reset_index(drop=True)


def same(a: pd.DataFrame, b: pd.DataFrame, *cols):
    cols = cols or tuple(b.columns)
    for c in cols:
        assert [None if (not isinstance(x, (dict, list)) and pd.isna(x)) else x for x in a[c]] == \
               [None if (not isinstance(x, (dict, list)) and pd.isna(x)) else x for x in b[c]], c


def double(t: float) -> float:
    return t * 2


def flaky_maker():
    seen = {"n": 0}

    def flaky(t: float) -> float:
        seen["n"] += 1
        if seen["n"] % 2:
            raise RuntimeError("again")
        return t
    return flaky


def scaled(t: float, by: int) -> float:
    return t * by


# ── in the brackets ─────────────────────────────────────────────────────────
def test_assign_is_todays_group_a_column_beside_the_others():
    got, text = mine(Tool.of(double)[mod.assign()](Pick("p")))
    assert text.endswith('mod.output.keep_input()](t=wf["p"]["t"])')
    theirs = today(lambda: old.tool(double)[old.mod.group()](old.wf["p"]), [double])
    same(got, theirs, "k", "t")                     # today's group names its column "group";
    assert got["s"].tolist() == theirs["group"].tolist()   # D2: the step's name


def test_sweep_values_in_the_brackets_as_today():
    got, text = mine(Tool.of(scaled)[mod.sweep(by=[1, 2])](Pick("p", columns="t")))
    assert "mod.calls.each_combination" in text


def test_the_wrappers_open_into_executions_primitives():
    _, text = mine(Tool.of(flaky_maker())[mod.map(), mod.retry(times=1)](Pick("p", columns="t")))
    assert 'mod.run.on_failure(retry=1, per="call")' in text
    _, text = mine(Tool.of(double)[mod.retry(times=2), mod.map(), mod.name("doubled")](Pick("p", columns="t")))
    assert text.index("mod.calls") < text.index("mod.run") < text.index("mod.output.rename")   # O1


def test_cast_converts_the_input():
    got, text = mine(Tool.of(double)[mod.map(), mod.cast(t="float")](Pick("p", columns="t")))
    assert 'mod.input.convert("t", to=float)' in text


# ── the table verbs ─────────────────────────────────────────────────────────
def test_select_drop_slice_as_today():
    same(mine(mod.select(columns=["t", "k"])(Pick("p")))[0], today(lambda: old.mod.select(columns=["t", "k"])(old.wf["p"])))
    same(mine(mod.drop(columns=["d"])(Pick("p")))[0], today(lambda: old.mod.drop(columns=["d"])(old.wf["p"])))
    same(mine(mod.slice(start=1, stop=3)(Pick("p")))[0], today(lambda: old.mod.slice(start=1, stop=3)(old.wf["p"])))


def test_sort_distinct_rename_as_today():
    same(mine(mod.sort(by="t")(Pick("p")))[0], today(lambda: old.mod.sort(by=["t"])(old.wf["p"])))
    same(mine(mod.sort(by="t", ascending=False)(Pick("p")))[0],
         today(lambda: old.mod.sort(by=["t"], ascending=False)(old.wf["p"])))
    same(mine(mod.distinct(columns=["k"])(Pick("p")))[0], today(lambda: old.mod.distinct(columns=["k"])(old.wf["p"])))
    same(mine(mod.rename(columns={"t": "temp"})(Pick("p")))[0],
         today(lambda: old.mod.rename(columns={"t": "temp"})(old.wf["p"])))


def test_widen_and_pack_as_today():
    got, _ = mine(mod.widen(column="d")(Pick("p")))
    same(got, today(lambda: old.mod.widen("d")(old.wf["p"])), "x", "y")
    got, _ = mine(mod.widen()(Pick("p")))                              # D31: the one dict column
    assert list(got.columns) == ["k", "t", "x", "y"]
    got, _ = mine(mod.pack(columns=["k", "t"], name="info")(Pick("p")))
    assert got["info"].tolist() == [{"k": "b", "t": 3.0}, {"k": "a", "t": 1.0}, {"k": "b", "t": 2.0}]


# ── the combines ────────────────────────────────────────────────────────────
def test_join_stack_as_today():
    got, _ = mine(join(Pick("p", columns=("k", "t")), Pick("q"), on="k", expect="many_to_one"))
    theirs = today(lambda: old.join(old.wf["p"][["k", "t"]], old.wf["q"], on="k"))
    assert sorted(zip(got["k"], got["t"], got["w"])) == sorted(zip(theirs["k"], theirs["t"], theirs["w"]))
    got, _ = mine(stack(Pick("p", columns="k"), Pick("q", columns="k")))
    same(got, today(lambda: old.stack(old.wf["p"][["k"]], old.wf["q"][["k"]])), "k")


def test_zip_and_cross():
    got, text = mine(zip_(Pick("p", columns="k"), Pick("q", columns="w"), match_ids=True))
    assert "match_ids=True" in text and got["w"].tolist()[:2] == [10, 20]
    got, _ = mine(cross(Pick("p", columns="k"), Pick("q", columns="w")))
    assert len(got) == 6


def test_what_comes_later_says_so():
    o = open_(Tool.of(double)[mod.pipe()](Pick("p")), {"p": schema_of(P)}, "s")
    assert o.problems[0].condition == "RP0" and "owner" in o.problems[0].message
