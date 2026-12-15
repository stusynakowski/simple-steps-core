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
        k.workflow[n] = f
    k.workflow["s"] = make()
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


# ── a returned table (owner, 2026-11-30): the step's, or each a cell ────────
from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.canonical.workflow import Workflow
from simple_steps_core.canonical.surface import load_table  # noqa: E402


def test_load_table_lands_a_file_as_the_step(tmp_path):
    f = tmp_path / "patients.csv"
    pd.DataFrame({"name": ["Ann", "Bob"], "0": [1, 2]}).to_csv(f, index=False)
    k = Kernel()
    k.workflow["p"] = load_table(str(f))
    assert k._text("p") == (f'core.load_table[mod.calls.once(), mod.output.unnest(into="table")]'
                           f'(path="{f}")')
    st_ = k._run("p")
    assert st_.state == "completed" and list(k._table("p").names) == ["name", "var1"]
    assert any("C1" in w for w in st_.warnings)                         # a numeric name, tidied, said


def test_several_tables_are_each_a_cell(tmp_path):
    for i in range(2):
        pd.DataFrame({"x": [i]}).to_csv(tmp_path / f"part{i}.csv", index=False)
    k = Kernel()
    k.workflow["parts"] = load_table(str(tmp_path / "part*.csv"))
    k._run("parts")
    t = k._table("parts").frame()
    assert len(t) == 2 and t["key"].tolist()[0].endswith("part0.csv")
    assert isinstance(t["parts"][0], pd.DataFrame)


def test_source_and_pipe_land_a_returned_table():
    def make() -> pd.DataFrame:
        return pd.DataFrame({"a": [1, 2]})

    def summary(table: pd.DataFrame) -> pd.DataFrame:
        return table.describe().reset_index()
    k = Kernel(tools=[make, summary])
    k.workflow["m"] = Tool.of(make)[mod.source()]()
    k.workflow["d"] = Tool.of(summary)[mod.pipe()](Pick("m"))
    assert k._run("d").state == "completed"
    theirs = pd.DataFrame({"a": [1, 2]}).describe().reset_index()
    assert k._table("d").frame()["a"].tolist() == theirs["a"].tolist()
    assert 'mod.input.nest("table", over="all", form="table")' in k._text("d")


def test_a_returned_table_needs_one_call_and_must_be_a_table():
    def not_table() -> int:
        return 3
    k = Kernel(tools=[not_table])
    k.workflow["x"] = Tool.of(not_table)[mod.source()]()       # a value: one cell (D59)
    assert k._run("x").state == "completed" and k._table("x").frame()["x"].tolist() == [3]
    assert "not a table: one cell" in k.workflow["x"].expression.said[0]
    o = run(Tool.of(double)[mod.calls.each_row(), mod.output.unnest(into="table")](t=Pick("p", columns="t")),
            {"p": Table.of(P, id="P")}, "s")
    assert o.problems[0].condition == "UT1"


def test_a_file_edited_on_disk_makes_its_step_stale(tmp_path):
    import os
    f = tmp_path / "x.csv"
    pd.DataFrame({"a": [1]}).to_csv(f, index=False)
    k = Kernel()
    k.workflow["p"] = load_table(str(f))
    k._run("p")
    pd.DataFrame({"a": [1, 2]}).to_csv(f, index=False)
    os.utime(f, ns=(os.stat(f).st_atime_ns, os.stat(f).st_mtime_ns + 1_000_000))
    assert k._state("p").state == "stale"
    k._run("p")
    assert k._table("p").frame()["a"].tolist() == [1, 2]


def test_a_file_s_contents_not_its_clock_make_its_step_stale(tmp_path):
    # owner, 2026-12-01 (D22): the spec stays as written; the file's content hash is an
    # input version in the run key
    import os
    f = tmp_path / "x.csv"
    pd.DataFrame({"a": [1]}).to_csv(f, index=False)
    k = Kernel()
    k.workflow["p"] = load_table(str(f))
    k._run("p")
    spec = k._spec_id("p")
    os.utime(f, ns=(os.stat(f).st_atime_ns, os.stat(f).st_mtime_ns + 5_000_000_000))   # touched only
    assert k._state("p").state == "completed"
    pd.DataFrame({"a": [7]}).to_csv(f, index=False)
    st = k._state("p")
    assert st.state == "stale" and st.reason == f"the file {str(f)!r} changed"
    assert k._spec_id("p") == spec
