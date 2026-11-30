"""Core's other table tools as steps, each against pandas where pandas is
right, and against its page where core is stricter (canonical.md §6.1)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical import Pick, core, mod
from simple_steps_core.canonical.run import run
from simple_steps_core.canonical.table import CellId, CellState, Table

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402


def step(kind, table, **s):
    r = run(getattr(core, kind)[mod.calls.once()](table=Pick("p"), **s), {"p": table}, "s")
    assert r.output is not None, r.problems
    assert not r.problems, r.problems
    return r


def refused(kind, table, condition, **s):
    r = run(getattr(core, kind)[mod.calls.once()](table=Pick("p"), **s), {"p": table}, "s")
    assert r.output is None and r.problems[0].condition == condition, r.problems


def rows_of(frame: pd.DataFrame, cols) -> list:
    return sorted((tuple("gap" if (not isinstance(v, (list, dict)) and pd.isna(v)) else v for v in row)
                   for row in frame[list(cols)].itertuples(index=False)), key=repr)


LONG = Table.of(pd.DataFrame({"who": ["Ada", "Ada", "Ben"], "when": ["pm", "am", "am"],
                              "temp": [37.4, 37.0, 39.5]}), id="P")


# ── rename, convert ─────────────────────────────────────────────────────────
def test_rename_as_pandas_and_its_conditions():
    r = step("rename", LONG, to={"temp": "t"})
    pd.testing.assert_frame_equal(r.output.frame(), LONG.frame().rename(columns={"temp": "t"}))
    assert r.output.came_from(r.output.cell(0, "t")) == (CellId("P", 0, 2),)
    refused("rename", LONG, "RP5", to={"nope": "x"})
    refused("rename", LONG, "RP5", to={"temp": "who"})


def test_convert_keeps_a_values_meaning_or_the_cell_fails():
    t = Table.of(pd.DataFrame({"a": ["1", "2.5", "x"], "b": [1.0, 2.0, 1.7]}), id="P")
    r = step("convert", t, to={"a": float, "b": int})
    o = r.output
    assert o.frame()["a"].tolist()[:2] == [1.0, 2.5] and o.frame()["b"].tolist()[:2] == [1, 2]
    assert o.state(o.cell(2, "a")).state == "failed" and "CV14" in o.state(o.cell(2, "a")).reason
    assert "whole number" in o.state(o.cell(2, "b")).reason                          # CV5
    assert step("convert", t, to={"b": int}, round="nearest").output.frame()["b"].tolist() == [1, 2, 2]
    clean = Table.of(pd.DataFrame({"n": [1, 2, 3]}), id="P")
    assert step("convert", clean, to={"n": float}).output.frame()["n"].tolist() == \
        clean.frame()["n"].astype(float).tolist()
    refused("convert", t, "CV15", to={"a": complex})


# ── nest, unnest ────────────────────────────────────────────────────────────
def test_nest_a_rows_columns_a_gap_a_missing_key():
    t = Table.of(pd.DataFrame({"id": [1, 2], "a": [1.0, None], "b": ["x", "y"]}), id="P")
    r = step("nest", t, columns=["a", "b"], into="info")
    assert r.output.frame().to_dict("list") == {"id": [1, 2], "info": [{"a": 1.0, "b": "x"}, {"b": "y"}]}


def test_nest_rows_then_unnest_gives_the_rows_back_a_gap_absent_again():
    t = Table.of(pd.DataFrame({"g": ["a", "b", "a"], "x": [1.0, None, 3.0]}), id="P")
    nested = step("nest", t, by=["g"], columns=["x"]).output
    extra = Table.of(pd.DataFrame({"g": ["a"], "x": [1.0], "y": [2]}), id="P")
    refused("nest", extra, "NS23", by=["g"], columns=["x"])          # owner: an error, never assumed
    back = run(core.unnest[mod.calls.once()](table=Pick("n"), column="x", into="rows"), {"n": nested}, "s").output
    assert rows_of(back.frame(), ["g", "x"]) == rows_of(t.frame(), ["g", "x"])
    assert back.state(back.cell(2, "x")).state == "absent"                            # NS10


def test_unnest_into_rows_is_pandas_explode():
    t = Table.of(pd.DataFrame({"id": [1, 2, 3], "v": [[1, 2], [], [3]]}), id="P")
    r = step("unnest", t, column="v", into="rows")
    theirs = t.frame().explode("v")
    assert rows_of(r.output.frame(), ["id", "v"]) == rows_of(theirs, ["id", "v"])     # V4: kept, as pandas


def test_unnest_into_columns_is_json_normalize_one_level():
    t = Table.of(pd.DataFrame({"id": [1, 2], "d": [{"a": 1, "b": 2}, {"a": 3}]}), id="P")
    r = step("unnest", t, column="d", into="columns")
    assert r.output.frame().to_dict("list") == {"id": [1, 2], "a": [1, 3], "b": [2, None]}
    theirs = pd.json_normalize(t.frame()["d"].tolist())
    assert r.output.frame()["a"].tolist() == theirs["a"].tolist()


# ── pivot, unpivot ──────────────────────────────────────────────────────────
def test_pivot_is_pandas_pivot_its_missing_combination_absent():
    r = step("pivot", LONG, rows="who", names_from="when", values_from="temp")
    mine = {(w, n): v for w, row in zip(r.output.frame()["who"], r.output.frame()[["pm", "am"]].to_dict("records"))
            for n, v in row.items() if not pd.isna(v)}
    theirs = LONG.frame().pivot(index="who", columns="when", values="temp")
    assert mine == {(w, n): v for w in theirs.index for n, v in theirs.loc[w].items() if not pd.isna(v)}
    assert list(r.output.names) == ["who", "pm", "am"]                                 # PV2: first seen


def test_pivot_two_rows_for_one_combination_refused_unless_combined():
    t = Table.of(pd.DataFrame({"who": ["Ada", "Ada"], "when": ["am", "am"], "temp": [1.0, 2.0]}), id="P")
    refused("pivot", t, "PV5", rows="who", names_from="when", values_from="temp")
    r = step("pivot", t, rows="who", names_from="when", values_from="temp", agg="list")
    assert r.output.frame()["am"].tolist() == [[1.0, 2.0]]


def test_pivot_declared_names_known_before_the_run():
    r = step("pivot", LONG, rows="who", names_from="when", values_from="temp", names=["am", "pm"])
    assert list(r.output.names) == ["who", "am", "pm"] and r.plan.schema.columns_known


def test_unpivot_is_pandas_melt_rows_then_columns():
    wide = Table.of(pd.DataFrame({"who": ["Ada", "Ben"], "am": [37.0, 39.5], "pm": [37.4, None]}), id="P")
    r = step("unpivot", wide, keep=["who"], names_to="when", values_to="temp")
    theirs = wide.frame().melt(id_vars=["who"], var_name="when", value_name="temp")
    assert rows_of(r.output.frame(), ["who", "when", "temp"]) == rows_of(theirs, ["who", "when", "temp"])
    assert r.output.frame()["who"].tolist() == ["Ada", "Ada", "Ben", "Ben"]           # UP1
    assert r.output.came_from(r.output.cell(1, "temp")) == (CellId("P", 0, 2),)        # Ada's pm


def test_pivot_then_unpivot_gives_the_rows_back():
    wide = step("pivot", LONG, rows="who", names_from="when", values_from="temp").output
    back = run(core.unpivot[mod.calls.once()](table=Pick("w"), keep=["who"], names_to="when", values_to="temp"),
               {"w": wide}, "s").output
    got = rows_of(back.frame(), ["who", "when", "temp"])
    assert set(map(repr, rows_of(LONG.frame(), ["who", "when", "temp"]))) <= set(map(repr, got))
    assert all(r[2] == "gap" for r in got if repr(r) not in set(map(repr, rows_of(LONG.frame(), ["who", "when", "temp"]))))


# ── fill ────────────────────────────────────────────────────────────────────
def test_fill_is_pandas_ffill_and_bfill_with_limit_and_groups():
    t = Table.of(pd.DataFrame({"g": ["a", "a", "a", "b", "b"], "x": [1.0, None, None, None, 5.0]}), id="P")
    f = t.frame()
    assert step("fill", t, columns=["x"]).output.frame()["x"].tolist()[:3] == f["x"].ffill().tolist()[:3]
    assert step("fill", t, columns=["x"], direction="up").output.frame()["x"].tolist() == \
        [1.0, 5.0, 5.0, 5.0, 5.0] == f["x"].bfill().tolist()
    lim = step("fill", t, columns=["x"], limit=1).output.frame()["x"].tolist()
    assert [None if pd.isna(v) else v for v in lim] == [None if pd.isna(v) else v for v in f["x"].ffill(limit=1)]
    grouped = step("fill", t, columns=["x"], by=["g"]).output
    assert [None if pd.isna(v) else v for v in grouped.frame()["x"]] == \
        [None if pd.isna(v) else v for v in f.groupby("g")["x"].ffill()]
    o = grouped
    assert o.came_from(o.cell(1, "x")) == (CellId("P", 1, 1), CellId("P", 0, 1))       # FL7: copied from row 0


def test_fill_never_fills_a_failure():
    t = Table.of(pd.DataFrame({"x": [1.0, None, None]}), id="P")
    t = t.with_states({t.cell(1, "x"): CellState("failed", "bad")})
    o = step("fill", t, columns=["x"]).output
    assert o.state(o.cell(1, "x")).state == "failed" and pd.isna(o.frame()["x"][2])


# ── the property: every step is its plan ────────────────────────────────────
@st.composite
def step_cases(draw):
    n = draw(st.integers(0, 5))
    t = Table.of(pd.DataFrame({
        "k": [draw(st.sampled_from(["a", "b"])) for _ in range(n)],
        "n": [draw(st.sampled_from(["x", "y", "z"])) for _ in range(n)],
        "v": [draw(st.one_of(st.none(), st.floats(0, 9))) for _ in range(n)],
        "l": [draw(st.lists(st.integers(0, 3), max_size=2)) for _ in range(n)]}), id="P")
    kind = draw(st.sampled_from(["rename", "convert", "nest_cols", "nest_rows", "unnest", "unpivot",
                                 "fill", "pivot"]))
    s = {"rename": dict(to={"v": "w"}), "convert": dict(to={"v": int}, round="down"),
         "nest_cols": dict(columns=["n", "v"], into="info"), "nest_rows": dict(by=["k"], columns=["n", "v", "l"]),
         "unnest": dict(column="l", into=draw(st.sampled_from(["rows", "columns"]))),
         "unpivot": dict(keep=["k", "n"], names_to="col", values_to="val"),
         "fill": dict(columns=["v"], direction=draw(st.sampled_from(["down", "up"])),
                      by=draw(st.sampled_from([[], ["k"]])) or None),
         "pivot": dict(rows="k", names_from="n", values_from="v", agg="list")}[kind]
    if kind == "unpivot":
        t = Table.of(t.frame()[["k", "n", "v"]], id="P")
    s = {a: b for a, b in s.items() if b is not None}
    return kind.split("_")[0], t, s


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(step_cases())
def test_every_step_conforms_to_its_plan_its_lineage_real(case):
    kind, t, s = case
    r = step(kind, t, **s)
    o = r.output
    for row in range(len(o)):
        for name in o.names:
            for src in o.came_from(o.cell(row, name)):
                assert src.table == "P" and t.row_number(src.row) is not None and t.name_of(src.column)
