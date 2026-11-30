"""Core's names in Python (app-surface.md §8, piece 1): wf["p"][rows][columns]
and res["name"] build exactly what the reader reads from the same text."""

from __future__ import annotations

import pytest

from simple_steps_core.canonical import Pick, Resource, from_text, res, wf
from simple_steps_core.canonical.rows import cols, row
from simple_steps_core.canonical.text import _Reader
import ast

PICKS = [
    'wf["p"]', 'wf["p"]["x"]', 'wf["p"][["x", "y"]]', 'wf["p"][0]', 'wf["p"][0]["x"]',
    'wf["p"][1:3]', 'wf["p"][:2]["x"]', 'wf["p"][[0, 2]][["x", "y"]]',
    'wf["p"][cols["x"] > 1]', 'wf["p"][(cols["x"] > 1) & (cols["k"] == "a")]["x"]',
    'wf["p"][~(cols["k"].isin(["a", "b"]))]', 'wf["p"][row["q"] < 3]["x"]',
]


def read_source(text: str):
    return _Reader({}).value(ast.parse(text, mode="eval").body)


@pytest.mark.parametrize("text", PICKS)
def test_a_pick_in_python_is_the_pick_read(text):
    assert eval(text, {"wf": wf, "cols": cols, "row": row}) == read_source(text)


def test_res_and_the_parts_order():
    assert res["llm"] == Resource("llm") == read_source('res["llm"]')
    assert wf["p"] == Pick("p")
    with pytest.raises(TypeError, match="rows first"):
        wf["p"]["x"][0]
    with pytest.raises(TypeError, match="rows first"):
        wf["p"][0][1]
    with pytest.raises(TypeError, match="text"):
        wf[3]
