"""The app's saved fixture workflows (Simple_Steps tests/fixtures/
selection_workflows and table_workflows) on the new core (D13, D61), from
simple_steps_core.examples (their 2.0 spelling there), and every answer the app's tests (test_tabular_selection.py,
test_table_manipulations.py) expect; then saved and loaded back, the same."""
from __future__ import annotations

import pytest

from simple_steps_core import examples
from simple_steps_core.engine import Kernel
from simple_steps_core.examples.fixtures import fixtures
from simple_steps_core.lang import Catalog

TOOLS = list(fixtures.TOOLS)
LAST = {name: steps[-1][0] for name, _, steps in fixtures.WORKFLOWS}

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
    """The fixture (simple_steps_core.examples) from its saved text."""
    return examples.from_saved(examples.saved(name), TOOLS), LAST[name]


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
