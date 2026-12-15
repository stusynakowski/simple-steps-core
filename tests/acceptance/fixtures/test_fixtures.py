"""The app's saved fixture workflows (Simple_Steps tests/fixtures/
selection_workflows and table_workflows) on the new core (D13, D61): each
workflow as the app saved it, the steps written in the old engine's syntax
given their new spelling here (clean slate: syntax may break, no
migration), and every answer the app's tests (test_tabular_selection.py,
test_table_manipulations.py) expect; then saved and loaded back, the same."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog

from . import tools

HERE = Path(__file__).parent
TOOLS = [tools.make_table, tools.expand_cell]

#: the old engine's spellings, and the new core's for the same step
SPELLED = {
    'identity[mod.select(columns=["score"], rows=1)](wf["step_table"])':
        'mod.select(columns=["score"], rows=1)(wf["step_table"])',
    'identity[mod.select(columns=["name", "score"])](wf["step_table"])':
        'mod.select(columns=["name", "score"])(wf["step_table"])',
    'identity[mod.select(rows=[0, 2])](wf["step_table"])': 'mod.select(rows=[0, 2])(wf["step_table"])',
    'identity[mod.slice()](wf["step_table"])': 'mod.slice()(wf["step_table"])',
    'expand_cell[mod.table()](wf["step_var"])': 'expand_cell[mod.pipe()](wf["step_var"])',
}

PEOPLE = {"name": ["alice", "bob", "carol"], "score": [90, 75, 88], "age": [30, 25, 28]}
#: the last step's table, as the app's tests expect it
EXPECT = {
    "select-table": PEOPLE,
    "select-columns": {"name": PEOPLE["name"], "score": PEOPLE["score"]},
    "select-rows": {"name": ["alice", "carol"], "score": [90, 88], "age": [30, 28]},
    "select-cell": {"score": [75]},
    "expand-list-scalars": {"value": [1, 2, 3, 4, 5]},
    "expand-list-of-dicts": {"name": PEOPLE["name"], "score": PEOPLE["score"]},
    "expand-flat-dict": {"name": ["alice"], "age": [30], "active": [True]},
    "expand-nested-dict": {"user.name": ["alice"], "user.age": [30], "meta.version": [1],
                           "meta.active": [True]},
    "expand-list-nested-dicts": {"name": PEOPLE["name"], "address.city": ["NYC", "LA", "Chicago"],
                                 "address.zip": ["10001", "90001", "60601"]},
    "make-table-direct": {"product": ["apple", "banana", "cherry"], "qty": [10, 6, 100],
                          "price": [1.5, 0.75, 3.0]},
}


def build(name: str) -> tuple[Kernel, str]:
    saved = json.loads((HERE / f"{name}.simple-steps-workflow").read_text())
    k = Kernel(Catalog(tools=TOOLS))
    for step in saved["steps"]:
        k.workflow[step["name"]] = SPELLED.get(step["expression"], step["expression"])
    return k, saved["steps"][-1]["name"]


@pytest.mark.parametrize("name", sorted(EXPECT))
def test_each_workflow(name, tmp_path):
    k, last = build(name)
    k.workflow.run()
    w = k.workflow
    assert {n: str(w[n].status) for n in w.steps} == {n: "completed" for n in w.steps}
    assert w[last].data.sheet.to_dict("list") == EXPECT[name]
    k.save(tmp_path)
    back = Kernel.load(tmp_path, tools=TOOLS).workflow
    assert back[last].status == "completed"
    assert back[last].data.sheet.to_dict("list") == EXPECT[name]


def test_a_value_written_as_text_is_the_value_given_in_python():
    """The fixtures' first steps (`[1, 2, 3]`, `{'name': …}`) are values written
    as text; read, each is what Python gives for it (D38)."""
    for text in ("[1, 2, 3, 4, 5]", "{'name': 'alice', 'age': 30, 'active': True}", "38.0"):
        k = Kernel(Catalog(tools=TOOLS))
        k.workflow["t"] = text
        k.workflow["p"] = eval(text)
        named = {n: k.workflow[n].expression.text.replace(f'\\"{n}\\"', "NAME") for n in ("t", "p")}
        assert named["t"] == named["p"] and "NAME" in named["t"]
