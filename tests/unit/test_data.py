"""Step.data (direction.md piece 4; reference.md §Data, §Cell, §Markers):
the sheet shows values and markers, the block the cells alone, a cell its
value, state, why and call; where() and narrowing carry through."""
from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.canonical.markers import Failed, Pending
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog, simple_step_tool


@simple_step_tool
def to_f(temp: float) -> float:
    """Celsius to Fahrenheit; refuses anything over 25."""
    if temp > 25:
        raise ValueError("too hot")
    return temp * 9 / 5 + 32


def session():
    k = Kernel(Catalog(tools=[to_f]))
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [10.0, 30.0, 20.0]})
    w["f"] = 'to_f[mod.map()](temp=wf["p"]["temp"])'
    return w, w["f"]


def test_before_a_run_the_sheet_is_pending():
    w, f = session()
    assert f.data.sheet["f"].tolist() == [Pending()] * 3
    assert repr(Pending()) == "· pending"
    assert f.data.cell(0, "f").state == "pending"


def test_a_failed_cell_holds_a_marker_not_nan():
    w, f = session()
    f.run()
    sheet = f.data.sheet
    assert sheet["f"].tolist() == [50.0, Failed("ValueError: too hot"), 68.0]
    assert repr(sheet.loc[1, "f"]) == "✗ ValueError: too hot"
    assert Failed("x") != "x" and Pending() != "pending"      # an object, never the text


def test_block_is_the_cells_alone_markers_kept():
    w, f = session()
    f.run()
    assert f.data.block.tolist() == [[50.0], [Failed("ValueError: too hot")], [68.0]]


def test_a_cell_its_value_state_why_and_call():
    w, f = session()
    f.run()
    c = f.data.cell(1, "f")
    assert (c.value, c.state, c.why) == (Failed("ValueError: too hot"), "failed", "ValueError: too hot")
    assert c.call.tool == "to_f" and c.call.read == (("p[1].temp", 30.0),)
    assert c.call.outcome == "failed"
    assert f.data.cell(0, "f").value == 50.0
    with pytest.raises(KeyError, match="3 rows"):
        f.data.cell(5, "f")


def test_where_and_narrowing_carry_through():
    w, f = session()
    f.run()
    failed = f.data.where(state="failed")
    assert failed.sheet["f"].tolist() == [Failed("ValueError: too hot")]
    assert failed.cell(0, "f").call.read == (("p[1].temp", 30.0),)
    assert f[0:2].data.sheet["f"].tolist() == [50.0, Failed("ValueError: too hot")]
    assert f.data[2].sheet["f"].tolist() == [68.0]
    assert f.data.where(state="known").sheet["f"].sum() == 118.0
