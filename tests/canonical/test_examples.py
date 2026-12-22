"""The examples (simple_steps_core.examples; owner, 2026-12-17): workflows
written in Python that core checks and the app imports to check its own
layer. Each gives what it should in core, its saved text reads back as the
same workflow, and a difference from any layer is said step by step."""

from __future__ import annotations

import ast
import inspect

import pytest

from simple_steps_core import examples


@pytest.mark.parametrize("name", examples.names())
def test_each_example_gives_what_it_should_in_core(name):
    if examples.missing(name):
        pytest.skip(f"{name} needs {', '.join(examples.missing(name))}")
    assert examples.get(name).expected, f"{name} has nothing recorded: scripts/examples.py --record"
    assert examples.check(name) == []


@pytest.mark.parametrize("name", examples.names())
def test_its_saved_text_reads_back_as_the_same_workflow(name):
    if examples.missing(name):
        pytest.skip(f"{name} needs {', '.join(examples.missing(name))}")
    doc = examples.saved(name)
    example = examples.get(name)
    python = examples.open(name).workflow
    text = examples.from_saved(doc, example.tools, example.types,
                               example.loaded() if example.loaded else None).workflow
    assert doc["format_version"] == 2 and doc["core"] == "2.0" and doc["id"] == name   # D71
    assert text.steps == python.steps
    for n in python.steps:
        assert text[n].expression.text == python[n].expression.text, n
    assert {r: text.spec(r) for r in text.resources} == {r: python.spec(r) for r in python.resources}


@pytest.mark.parametrize("name", examples.names())
def test_every_recorded_step_is_a_step_and_every_step_recorded(name):
    assert set(examples.get(name).expected) == set(examples.open(name).workflow.steps)


def test_a_difference_is_said_step_by_step():
    name = "table-tools"
    got = examples.run(name)
    got["doubled"] = {**got["doubled"], "rows": [[2], [4], [7], [8], [10], [12]]}
    got["checked"] = {**got["checked"], "status": "failed"}
    del got["empty"]
    assert examples.compare(name, got) == [
        "empty: missing",
        "doubled: row 2 [7], should be [6]",
        "checked: status 'failed', should be 'completed'",
    ]


def test_a_value_compares_as_json_carries_it():
    import numpy as np
    import pandas as pd
    assert examples.plain((np.int64(3), np.float64(2.5), float("nan"), pd.NA, np.bool_(True))) == [
        3, 2.5, None, None, True]
    assert examples.plain({"a": np.array([1, 2])}) == {"a": [1, 2]}


def test_a_rich_value_is_described_by_its_kind_and_a_withheld_one_matches_it():
    import numpy as np
    import pandas as pd
    image = np.zeros((2, 2, 3), dtype=np.uint8)
    assert examples.plain(image) == {"kind": "array", "shape": [2, 2, 3], "dtype": "uint8",
                                     "sha1": examples.plain(np.zeros((2, 2, 3), dtype=np.uint8))["sha1"]}
    assert examples.plain(image) != examples.plain(image + 1)
    assert examples.plain(pd.DataFrame({"a": [1]})) == {"kind": "table", "columns": ["a"], "rows": [[1]]}
    assert examples.plain(object())["kind"] == "object"                # never a memory address
    if examples.missing("rich-cells"):
        pytest.skip("rich-cells needs plotly")
    got = examples.run("rich-cells")
    got["swatches"]["rows"] = [[{examples.WITHHELD: "image"}] for _ in got["swatches"]["rows"]]
    assert examples.compare("rich-cells", got) == []
    got["bright"]["rows"] = [[{examples.WITHHELD: "image"}] for _ in got["bright"]["rows"]]
    assert examples.compare("rich-cells", got)[0].startswith("bright: row 0")   # a plain value isn't withheld


def test_an_unknown_example_is_refused_naming_the_ones_there_are():
    with pytest.raises(KeyError, match="no example 'tabel-tools'.*table-tools"):
        examples.get("tabel-tools")


def test_core_itself_never_imports_the_examples():
    import simple_steps_core
    source = inspect.getsource(simple_steps_core)
    names = {n.module or "" for n in ast.walk(ast.parse(source)) if isinstance(n, ast.ImportFrom)}
    assert not any("examples" in n for n in names)


@pytest.mark.parametrize("name", examples.scenarios())
def test_each_scenario_gives_what_it_should_stage_by_stage(name):
    """Workflows changed over time (owner, 2026-12-21): each stage's steps and
    the tool calls it made (D58: only new or changed cells)."""
    assert examples.scenario(name).expected, f"{name} has nothing recorded"
    assert examples.compare_scenario(name, examples.play(name)) == []


def test_a_scenario_s_difference_is_said_stage_by_stage():
    got = examples.play("the-data-grows")
    got["a row appended"]["d"]["calls"] = 4                       # as if every row ran again
    assert examples.compare_scenario("the-data-grows", got) == [
        "a row appended: d calls 4, should be 1"]
