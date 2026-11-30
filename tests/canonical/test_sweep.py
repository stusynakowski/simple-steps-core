"""One call per combination of settings (D23: the values in the call)."""

from __future__ import annotations

import itertools

import pandas as pd

from simple_steps_core.canonical import Literal, Pick, Tool, from_text, mod, to_text
from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.canonical.workflow import Workflow
from simple_steps_core.canonical.run import Cancel, run
from simple_steps_core.canonical.table import CellId, Table


def fit(model: str, window: int, data: list[float]) -> float:
    if model == "bad":
        raise ValueError("no such model")
    return float(sum(data[-window:]))


P = Table.of(pd.DataFrame({"x": [1.0, 2.0, 3.0]}), id="P")


def sweep(of, **b):
    e = Tool.of(fit)[mod.input.nest("data"), mod.calls.each_combination(of)](
        data=Pick("p", columns="x"), **b)
    return run(e, {"p": P}, "s")


def test_one_row_per_combination_the_first_named_outermost():
    r = sweep(["model", "window"], model=Literal(["a", "b"]), window=Literal([1, 2]))
    f = r.output.frame()
    assert list(zip(f["model"], f["window"])) == list(itertools.product(["a", "b"], [1, 2]))
    assert f["s"].tolist() == [3.0, 5.0, 3.0, 5.0] and r.calls == 4
    assert r.plan.schema.rows.exact == 4


def test_only_named_parameters_are_swept_a_list_elsewhere_is_one_value():
    r = sweep(["window"], model=Literal("a"), window=Literal([1, 3]))
    assert r.output.frame()["s"].tolist() == [3.0, 6.0]


def test_a_failed_combination_fails_its_cell_and_lineage_names_the_nested_column():
    r = sweep(["model"], model=Literal(["a", "bad"]), window=Literal(1))
    o = r.output
    assert o.state(o.cell(1, "s")).reason == "ValueError: no such model"
    assert o.came_from(o.cell(0, "s")) == tuple(CellId("P", i, 0) for i in range(3))


def test_its_expression_conditions():
    assert sweep(["model"], model=Literal("a"), window=Literal(1)).problems[0].condition == "RF5"
    assert sweep([], model=Literal(["a"]), window=Literal(1)).problems[0].condition == "RF8"
    per_row = Tool.of(fit)[mod.calls.each_combination(["model"])](
        model=Literal(["a"]), window=Literal(1), data=Pick("p", columns="x"))
    assert run(per_row, {"p": P}, "s").problems[0].condition in ("R15",)


def test_it_cancels_between_calls_and_its_text_reads_back():
    c = Cancel()
    r = sweep(["window"], model=Literal("a"), window=Literal([1, 2, 3]))
    e = Tool.of(fit)[mod.input.nest("data"), mod.calls.each_combination(["window"])](
        data=Pick("p", columns="x"), model=Literal("a"), window=Literal([1, 2, 3]))
    r = run(e, {"p": P}, "s", cancel=c, on_event=lambda ev: c.cancel())
    assert r.cancelled and r.calls == 1
    assert from_text(to_text(e), [fit]) == e
    assert to_text(e).startswith('fit[mod.input.nest("data"), mod.calls.each_combination(["window"])]')


def test_in_a_kernel_a_rerun_keeps_each_combinations_row():
    k = Kernel(Workflow(tools=[fit]))
    k.workflow["p"] = P.frame()
    k.workflow["s"] = 'fit[mod.input.nest("data"), mod.calls.each_combination(["window"])](data=wf["p"]["x"], model="a", window=[1, 2])'
    assert k.run("s").state == "completed"
    first = k.table("s")
    k.workflow["s"] = 'fit[mod.input.nest("data"), mod.calls.each_combination(["window"])](data=wf["p"]["x"], model="a", window=[2, 1, 3])'
    k.run("s")
    again = k.table("s")
    assert again.row_id(1) == first.row_id(0)                 # window=1 keeps its row's id
