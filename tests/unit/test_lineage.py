"""Lineage (direction.md piece 8; reference.md §Data, §Cell): which cells
map to which, back and forward, one Data per step; read off what each cell
recorded when it was made, so a filter, a total or two inputs are exact."""
from __future__ import annotations

import pandas as pd

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog, simple_step_tool


@simple_step_tool
def times(a: float, b: float) -> float:
    return a * b


@simple_step_tool
def total(xs: list) -> float:
    return sum(xs)


def session():
    k = Kernel(Catalog(tools=[times, total]))
    w = k.workflow
    w["p"] = pd.DataFrame({"price": [1.0, 2.0, 3.0], "rate": [10.0, 20.0, 30.0]})
    w["g"] = 'times[mod.map()](a=wf["p"]["price"], b=wf["p"]["rate"])'
    w["t"] = 'total[mod.collapse()](xs=wf["g"]["g"])'
    w.run()
    return w


def test_a_cell_back_to_each_input():
    w = session()
    c = w["g"].data.cell(1, "g")
    back = c.came_from
    assert list(back) == ["p"]
    assert back["p"].sheet.values.tolist() == [[2.0, 20.0]]                  # its row, both columns
    assert sorted(back.cells) == [(("g", 1, "g"), ("p", 1, "price")), (("g", 1, "g"), ("p", 1, "rate"))]
    assert "p: rows [1], columns ['price', 'rate']" in repr(back)


def test_a_cell_forward_into_a_total():
    w = session()
    fwd = w["p"].data.cell(1, "price").used_by
    assert list(fwd) == ["g"]                                         # directly; t through g
    assert fwd["g"].sheet["g"].tolist() == [40.0]
    total_from = w["t"].data.cell(0, "t").came_from
    assert total_from["g"].sheet["g"].tolist() == [10.0, 40.0, 90.0]    # every cell of g fed it


def test_walking_back_two_steps():
    w = session()
    via_g = w["t"].data.cell(0, "t").came_from["g"]
    assert via_g.came_from["p"].sheet.values.tolist() == [[1.0, 10.0], [2.0, 20.0], [3.0, 30.0]]


def test_a_selection_s_lineage():
    w = session()
    assert w["g"][0:2].data.came_from["p"].sheet["price"].tolist() == [1.0, 2.0]
    assert list(w["g"].data.used_by) == ["t"]


def test_nothing_before_a_run():
    k = Kernel(Catalog(tools=[times, total]))
    w = k.workflow
    w["p"] = pd.DataFrame({"price": [1.0], "rate": [1.0]})
    w["g"] = 'times[mod.map()](a=wf["p"]["price"], b=wf["p"]["rate"])'
    assert dict(w["g"].data.came_from) == {} and repr(w["g"].data.came_from) == "none"
