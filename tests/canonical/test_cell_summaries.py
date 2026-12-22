"""Cell types and summaries (the app's M11; owner, 2026-12-22: name and
summary in core, the app keeps drawing; new fields, nothing changes shape).
A value richer than text or a number has a cell type and a short line, the
app's own texts; the kernel's own types are tried first; plain values have
none. ``Cell.cell_type``/``.summary``, ``CellOf``, ``Sheet.summaries``."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import pytest

from simple_steps_core import examples
from simple_steps_core.canonical.cell_types import BUILT_IN, summary_of
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import CellType, simple_step_tool
from simple_steps_core.messages import GetCell, GetSheet


@dataclass
class Point:
    x: int
    y: int


@pytest.mark.parametrize("value, expected", [
    (np.zeros((64, 64, 3), np.uint8), ("image", "64×64 RGB image")),
    (np.zeros((48, 64, 4), np.uint8), ("image", "64×48 RGBA image")),
    (np.zeros((10, 12), np.uint8), ("image", "12×10 grey image")),
    (np.zeros((2, 2), np.uint8), ("json", "[[0 0]\n [0 0]]")),            # a tiny byte array is data
    (np.zeros((100, 3)), ("json", "array 100×3 float64")),
    (pd.DataFrame({"a": [1, 2], "b": [3, 4]}), ("table", "table 2×2")),
    ({"a": 1}, ("json", "{'a': 1}")),
    ({f"k{i}": i for i in range(20)}, ("json", "{20 keys}")),
    (list(range(40)), ("json", "[40 items]")),
    (Point(1, 2), ("json", "Point(x=1, y=2)")),
    (object, ("text", "<class 'object'>")),
    ("text", (None, None)), (3, (None, None)), (2.5, (None, None)), (None, (None, None)),
    (pd.NA, (None, None)), (np.float64("nan"), (None, None)), (pd.Timestamp("2026-01-01"), (None, None)),
])
def test_the_built_ins_say_what_the_app_says(value, expected):
    assert summary_of(value, BUILT_IN) == expected


def test_a_chart():
    go = pytest.importorskip("plotly.graph_objects")
    fig = go.Figure([go.Bar(x=[1], y=[2])], layout={"title": {"text": "Sales"}})
    assert summary_of(fig, BUILT_IN) == ("chart", "bar chart · 1 trace · Sales")


@simple_step_tool
def point(n: int) -> dict:
    return {"x": n, "y": n * 2}


@simple_step_tool
def boom(n: int) -> int:
    raise ValueError("no")


def session(types=()):
    k = Kernel(tools=[point, boom], cell_types=types)
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1, 2]})
    w["pts"] = 'point[mod.map(), mod.name("pt")](wf["p"])'
    w["bad"] = 'boom[mod.map(), mod.try_except()](wf["p"])'
    w.run()
    return k, w


def test_a_cell_says_its_type_and_summary():
    k, w = session()
    c = w["pts"].data.cell(0, "pt")
    assert (c.cell_type, c.summary) == ("json", "{'x': 1, 'y': 2}")
    plain = w["p"].data.cell(0, "n")
    assert (plain.cell_type, plain.summary) == (None, None)
    failed = w["bad"].data.cell(0, "bad")
    assert failed.state == "failed" and (failed.cell_type, failed.summary) == (None, None)


def test_the_kernel_s_own_types_come_first_and_are_its_own():
    mine = CellType("point", lambda v: isinstance(v, dict) and set(v) == {"x", "y"},
                    lambda v: f"point at ({v['x']}, {v['y']})")
    k, w = session([mine])
    assert w["pts"].data.cell(1, "pt").summary == "point at (2, 4)"
    k2, w2 = session()                                                 # another kernel: not its type
    assert w2["pts"].data.cell(1, "pt").cell_type == "json"
    assert k.cell_types[0] is mine and k.cell_types[1:] == BUILT_IN


def test_a_type_that_can_t_tell_is_passed_and_one_that_fails_says_so():
    unsure = CellType("unsure", lambda v: 1 / 0, str)
    failing = CellType("failing", lambda v: isinstance(v, dict), lambda v: v["nope"])
    assert summary_of({"a": 1}, (unsure, *BUILT_IN)) == ("json", "{'a': 1}")
    assert summary_of({"a": 1}, (failing, *BUILT_IN)) == ("failing", "<dict: 'nope'>")


def test_only_cell_types_are_taken():
    with pytest.raises(TypeError, match="CellType"):
        Kernel(cell_types=[lambda v: "x"])


def test_the_messages_carry_them_and_nothing_changes_shape():
    k, w = session()
    sid = w["pts"].identity
    cell = k.handle(GetCell(step=sid, row=0, column="pt"))
    assert (cell.cell_type, cell.summary) == ("json", "{'x': 1, 'y': 2}") and cell.value == {"x": 1, "y": 2}
    sheet = k.handle(GetSheet(step=sid, start=0, stop=2))
    assert sheet.rows[0][-1] == {"x": 1, "y": 2}                        # rows as before
    assert sheet.summaries[1] == {"row": 1, "column": "pt", "cell_type": "json",
                                  "summary": "{'x': 2, 'y': 4}"}
    assert k.handle(GetSheet(step=w["p"].identity, start=0, stop=2)).summaries == ()
    wire = k.handle({"type": "GetSheet", "step": sid, "start": 0, "stop": 1})
    assert wire["summaries"][0]["summary"] == "{'x': 1, 'y': 2}"


def test_the_images_example():
    k = examples.open("images")
    k.workflow.run()
    sheet = k.handle(GetSheet(step=k.workflow["thumbs"].identity, start=0, stop=1))
    assert sheet.summaries[0]["summary"] == "32×32 RGB image"
