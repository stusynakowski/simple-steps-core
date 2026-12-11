"""The app's basic example, table-tools (owner, 2026-12-01: "start with the
basic expressions and test comparing the outputs"), run three ways that must
agree: built in Python (pipeline.py), from the saved formulas (what the UI
sends), and saved as a session and loaded back. Each step is also compared
with the old engine running the app's original formula: the meaning kept."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

import simple_steps_core as old
from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.canonical.markers import Gap
from simple_steps_core.canonical.workflow import Workflow

from .pipeline import TOOLS, build_table_tools

HERE = Path(__file__).parent
WORKFLOW = json.loads((HERE / "table-tools.simple-steps-workflow").read_text())
STEPS = [s["name"] for s in WORKFLOW["steps"]]

#: the app's formulas, as saved in its workspace, in the old engine's syntax
ORIGINAL = {
    "numbers": 'make_range[mod.source()](n=6, start=1)',
    "doubled": 'slow_double[mod.map(), mod.name("doubled")](wf["numbers"], delay_ms=0)',
    "checked": 'sometimes_fails[mod.map(), mod.name("checked"), mod.try_except(default=-1)](wf["numbers"])',
    "series": 'make_series[mod.expand(), mod.name("item")](wf["numbers"], length=2)',
    "people": 'sample_people[mod.source()](count=8, seed=0)',
    "staged": 'classify_age[mod.map(), mod.name("stage")](wf["people"])',
    "banded": 'bucket_score[mod.map(), mod.name("band")](wf["people"], scheme="halves")',
    "top3": 'top_n[mod.table()](wf["people"], column="score", n=3)',
    "per_city": 'count_by[mod.table()](wf["people"], column="city")',
    "ages": 'add_computed[mod.table()](wf["people"], source_column="age", new_column="age_x2", operation="double")',
    "described": 'describe_table[mod.table()](wf["people"])',
    "words": 'split_text[mod.source()](text="alpha beta,gamma,delta epsilon zeta")',
    "counted": 'word_count[mod.map(), mod.name("words")](wf["words"])',
    "shout": 'to_upper[mod.map(), mod.name("upper")](wf["words"])',
    "backward": 'reverse_text[mod.map(), mod.name("reversed")](wf["words"])',
    "as_values": 'identity[mod.rename(columns={"text": "value"})](wf["words"])',
    "records": 'build_record[mod.map(), mod.name("record")](wf["as_values"])',
    "empty": 'empty_table[mod.source()](columns="a,b")',
    "empty_described": 'describe_table[mod.table()](wf["empty"])',
}

#: where the new core means something else on purpose, and why
DIFFERENT = {
    # expand repeats the input's values beside each item (V10); the old engine
    # showed lineage as a column of row numbers ('#numbers')
    "series": ["n", "item"],
}


def run_all(k: Kernel) -> Kernel:
    for name in k.workflow.steps:
        k.workflow[name].run()
    return k


def from_text() -> Kernel:
    k = Kernel(tools=TOOLS)
    for s in WORKFLOW["steps"]:
        k.workflow[s["name"]] = s["expression"]
    return k


def shown(frame: pd.DataFrame) -> tuple:
    return list(frame.columns), frame.reset_index(drop=True).astype(str).values.tolist()


@pytest.fixture(scope="module")
def three():
    python, text = run_all(build_table_tools()), run_all(from_text())
    return python, text


def test_declared_whole_every_step_is_staged_then_completes(three):
    k = build_table_tools()
    assert k.workflow.steps == tuple(STEPS)
    assert {k.workflow[n].state.step for n in STEPS} == {"staged"}
    python, _ = three
    assert {n: python.workflow[n].state.step for n in STEPS} == {n: "completed" for n in STEPS}


def test_python_and_text_are_the_same_workflow(three):
    python, text = three
    for n in STEPS:
        assert python.workflow[n].expression.text == text.workflow[n].expression.text, n
        assert shown(python.workflow[n].data.sheet) == shown(text.workflow[n].data.sheet), n


def test_saved_and_loaded_it_is_the_same(three, tmp_path):
    python, _ = three
    python.save(tmp_path)
    loaded = Kernel.load(tmp_path, tools=TOOLS)
    assert loaded.workflow.steps == python.workflow.steps
    for n in STEPS:
        assert loaded.workflow[n].expression.text == python.workflow[n].expression.text, n
        assert loaded.workflow[n].state.step == "completed", n
        assert shown(loaded.workflow[n].data.sheet) == shown(python.workflow[n].data.sheet), n


def test_each_step_means_what_the_app_s_formula_meant(three):
    python, _ = three
    k = old.Kernel(old.Catalog(tools=[old.tool(f) for f in TOOLS]))
    names = {"mod": old.mod, "wf": old.wf, "identity": old.op("identity"),
             **{f.__name__: old.tool(f) for f in TOOLS}}
    for n in STEPS:
        k.workflow[n] = eval(ORIGINAL[n], dict(names))
        k.run(n)
        sheet = python.workflow[n].data.sheet.map(lambda v: float("nan") if isinstance(v, Gap) else v)
        mine, theirs = shown(sheet), shown(k.step(n).output.data)   # the old engine's NaN is a Gap
        if n in DIFFERENT:
            assert mine[0] == DIFFERENT[n] and [r[1:] for r in mine[1]] == [r[1:] for r in theirs[1]], n
        else:
            assert mine == theirs, n
