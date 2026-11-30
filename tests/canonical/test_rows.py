"""Conditions: the row part of a pick (take.md §B: TK7, TK8, TK9, TK20)."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.canonical import Pick, Tool, from_text, mod, to_text
from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.canonical.workflow import Workflow
from simple_steps_core.canonical.plan import plan
from simple_steps_core.canonical.rows import cols, evaluate, row
from simple_steps_core.canonical.run import run
from simple_steps_core.canonical.table import Table
from simple_steps_core.canonical.types import schema_of


def to_f(temp_c: float) -> float:
    return temp_c * 9 / 5 + 32


P = Table.of(pd.DataFrame({"name": ["Ann", "Bob", "Cy", "Di"], "age": [70, 40, None, 65],
                           "ward": ["a", "b", "a", "c"], "tags": [[1], [2], [3], [4]],
                           "t": [1.0, 2.0, 3.0, 4.0]}), id="P")


def names(cond) -> list[str]:
    taken = evaluate(cond, P, list(P.row_ids), "p")
    return [P.frame().at[P.row_number(r), "name"] for r in taken.kept]


def test_tk7_a_condition_keeps_the_rows_where_it_is_true_in_order():
    assert names(cols["age"] > 60) == ["Ann", "Di"]
    assert names((cols["age"] > 60) & (cols["ward"] == "a")) == ["Ann"]
    assert names((cols["ward"] == "b") | (cols["ward"] == "c")) == ["Bob", "Di"]
    assert names(~(cols["ward"] == "a")) == ["Bob", "Di"]
    assert names(cols["ward"].isin(["a", "c"])) == ["Ann", "Cy", "Di"]
    assert names(row["p"] < 2) == ["Ann", "Bob"]


def test_tk9_a_gap_cant_be_decided_so_its_row_is_dropped_and_said():
    taken = evaluate(cols["age"] > 60, P, list(P.row_ids), "p")
    assert taken.undecided == (2,)
    assert names(~(cols["age"] > 60)) == ["Bob"]            # not undecided is still undecided
    assert names(cols["age"] == None) == ["Cy"]             # noqa: E711  == None asks for the gap
    r = run(Tool.of(to_f)[mod.calls.each_row()](temp_c=Pick("p", cols["age"] > 60, "t")),
            {"p": P}, "s")
    assert r.output.frame().to_dict("list") == {"s": [33.8, 39.2]}
    assert any(w.startswith("TK9") and "row 2" in w for w in r.warnings)


def test_tk8_types_that_cant_be_compared_are_refused_when_known():
    pl = plan(Tool.of(to_f)[mod.calls.each_row()](temp_c=Pick("p", cols["ward"] > 1, "t")),
              {"p": schema_of(P.frame())}, "s")
    assert pl.problems[0].condition == "TK8" and "ward" in str(pl.problems[0])
    mixed = Table.of(pd.DataFrame({"v": pd.Series([1, "x"], dtype=object), "t": [1.0, 2.0]}), id="M")
    r = run(Tool.of(to_f)[mod.calls.each_row()](temp_c=Pick("m", cols["v"] > 0, "t")), {"m": mixed}, "s")
    assert r.output is None and r.problems[0].condition == "TK8" and "'x'" in str(r.problems[0])


def test_tk20_a_list_column_is_compared_by_key_which_comes_later():
    pl = plan(Tool.of(to_f)[mod.calls.each_row()](temp_c=Pick("p", cols["tags"] == 1, "t")),
              {"p": schema_of(P.frame())}, "s")
    assert pl.problems[0].condition == "TK20"


def test_a_condition_reads_columns_that_are_there_and_its_own_rows():
    pl = plan(Tool.of(to_f)[mod.calls.each_row()](temp_c=Pick("p", cols["nope"] > 1, "t")),
              {"p": schema_of(P.frame())}, "s")
    assert pl.problems[0].condition == "C2" and "nope" in str(pl.problems[0])
    pl = plan(Tool.of(to_f)[mod.calls.each_row()](temp_c=Pick("p", row["q"] < 1, "t")),
              {"p": schema_of(P.frame())}, "s")
    assert pl.problems[0].condition == "C2" and "'q'" in str(pl.problems[0])   # no step q to trace to


def test_a_conditions_text_reads_and_prints_back():
    text = ('to_f[mod.calls.each_row()](temp_c=wf["p"][(cols["age"] > 60) & '
            '(cols["ward"].isin(["a", "c"]))]["t"])')
    assert to_text(from_text(text, [to_f])) == text
    with pytest.raises(TypeError, match="&, | and ~"):
        (cols["a"] > 1) and (cols["b"] > 1)


def test_a_condition_follows_a_renamed_column():
    k = Kernel(Workflow(tools=[to_f]))
    k.workflow["p"] = P.frame()[["name", "age", "t"]]
    k.workflow["s"] = 'to_f[mod.calls.each_row()](temp_c=wf["p"][cols["age"] > 60]["t"])'
    k.workflow.edit("p", lambda t: t.rename_column("age", "years"))
    assert k.text("s") == 'to_f[mod.calls.each_row()](temp_c=wf["p"][cols["years"] > 60]["t"])'
    assert k.run("s").state == "completed"
    assert k.table("s").frame().to_dict("list") == {"s": [33.8, 39.2]}


# ── row tests on another step's row numbers, through lineage ───────────────
def test_a_row_test_traces_each_row_back_to_the_step_it_came_from():
    k = Kernel(Workflow(tools=[to_f]))
    k.workflow["p"] = P.frame()[["name", "t"]]
    k.workflow["f"] = 'to_f[mod.calls.each_row(), mod.output.keep_input()](temp_c=wf["p"]["t"])'
    k.workflow["sorted"] = 'core.take[mod.calls.once()](table=wf["f"], sort=["t"], descending=True)'
    k.workflow["first2"] = 'core.take[mod.calls.once()](table=wf["sorted"][row["p"] < 2])'   # through two steps
    assert k.run("first2").state == "completed"
    assert k.table("first2").frame()["name"].tolist() == ["Bob", "Ann"]               # p's rows 0, 1


def test_a_row_test_through_a_join_follows_its_side():
    k = Kernel(Workflow())
    k.workflow["a"] = pd.DataFrame({"id": [1, 2, 3], "x": ["p", "q", "r"]})
    k.workflow["b"] = pd.DataFrame({"id": [3, 2], "y": [30, 20]})
    k.workflow["j"] = 'core.join[mod.calls.once()](left=wf["a"], right=wf["b"], on="id")'
    k.workflow["firstb"] = 'core.take[mod.calls.once()](table=wf["j"][row["b"] == 0])'
    k.run("firstb")
    assert k.table("firstb").frame()["y"].tolist() == [30]


def test_a_row_that_traces_to_several_rows_cant_be_decided_and_is_said():
    def total(xs: list[float]) -> float:
        return float(sum(xs))
    k = Kernel(Workflow(tools=[total]))
    k.workflow["p"] = pd.DataFrame({"g": ["a", "a", "b"], "x": [1.0, 2.0, 3.0]})
    k.workflow["s"] = 'total[mod.input.nest("xs", over="group"), mod.calls.each_group(by=wf["p"]["g"])](xs=wf["p"]["x"])'
    k.workflow["t"] = 'core.take[mod.calls.once()](table=wf["s"][row["p"] == 0])'
    st_ = k.run("t")
    assert st_.state == "completed" and len(k.table("t")) == 0 and any("TK9" in w for w in st_.warnings)
