"""The app's saved fixture workflows (its tests/fixtures/selection_workflows
and table_workflows, which its test_tabular_selection.py and
test_table_manipulations.py open): selecting a table, its columns, rows or
one cell, and expanding a value (a list, a dict, nested) into a table, in
the new core's syntax. Each is two steps, written as the text the app saves
(a value as text is what Python gives for it, D38)."""

from __future__ import annotations

from .. import Example
from . import tools as T
from ._expected import EXPECTED

TOOLS = (T.make_table, T.expand_cell)

#: (name, title, [(step, its text)])
WORKFLOWS = [
    ('expand-flat-dict', 'Expand — Flat Dictionary', [
        ('step_var', "{'name': 'alice', 'age': 30, 'active': True}"),
        ('step_expand', 'expand_cell[mod.pipe()](wf["step_var"])'),
    ]),
    ('expand-list-nested-dicts', 'Expand — List of Nested Dicts', [
        ('step_var', "[{'name': 'alice', 'address': {'city': 'NYC', 'zip': '10001'}}, {'name': 'bob', 'address': {'city': 'LA', 'zip': '90001'}}, {'name': 'carol', 'address': {'city': 'Chicago', 'zip': '60601'}}]"),
        ('step_expand', 'expand_cell[mod.pipe()](wf["step_var"])'),
    ]),
    ('expand-list-of-dicts', 'Expand — List of Flat Dicts', [
        ('step_var', "[{'name': 'alice', 'score': 90}, {'name': 'bob', 'score': 75}, {'name': 'carol', 'score': 88}]"),
        ('step_expand', 'expand_cell[mod.pipe()](wf["step_var"])'),
    ]),
    ('expand-list-scalars', 'Expand — List of Scalars', [
        ('step_var', '[1, 2, 3, 4, 5]'),
        ('step_expand', 'expand_cell[mod.pipe()](wf["step_var"])'),
    ]),
    ('expand-nested-dict', 'Expand — Nested Dictionary', [
        ('step_var', "{'user': {'name': 'alice', 'age': 30}, 'meta': {'version': 1, 'active': True}}"),
        ('step_expand', 'expand_cell[mod.pipe()](wf["step_var"])'),
    ]),
    ('make-table-direct', 'Make Table — Direct Creation', [
        ('step_table', 'make_table[mod.source()](rows=\'[{"product":"apple","qty":10,"price":1.5},{"product":"banana","qty":6,"price":0.75},{"product":"cherry","qty":100,"price":3.0}]\')'),
    ]),
    ('select-cell', 'Select Cell', [
        ('step_table', 'make_table[mod.source()](rows=\'[{"name":"alice","score":90,"age":30},{"name":"bob","score":75,"age":25},{"name":"carol","score":88,"age":28}]\')'),
        ('step_select_cell', 'mod.select(columns=["score"], rows=1)(wf["step_table"])'),
    ]),
    ('select-columns', 'Select Columns', [
        ('step_table', 'make_table[mod.source()](rows=\'[{"name":"alice","score":90,"age":30},{"name":"bob","score":75,"age":25},{"name":"carol","score":88,"age":28}]\')'),
        ('step_select_columns', 'mod.select(columns=["name", "score"])(wf["step_table"])'),
    ]),
    ('select-rows', 'Select Rows', [
        ('step_table', 'make_table[mod.source()](rows=\'[{"name":"alice","score":90,"age":30},{"name":"bob","score":75,"age":25},{"name":"carol","score":88,"age":28}]\')'),
        ('step_select_rows', 'mod.select(rows=[0, 2])(wf["step_table"])'),
    ]),
    ('select-table', 'Select Table', [
        ('step_table', 'make_table[mod.source()](rows=\'[{"name":"alice","score":90,"age":30},{"name":"bob","score":75,"age":25},{"name":"carol","score":88,"age":28}]\')'),
        ('step_select_table', 'mod.slice()(wf["step_table"])'),
    ]),
]


def _writer(steps):
    def write(w) -> None:
        for name, text in steps:
            w[name] = text
    return write


EXAMPLES = tuple(
    Example(name=name, title=title, about=f"The app's fixture workflow {title!r}.", tools=TOOLS,
            write=_writer(steps), expected=EXPECTED.get(name, {}))
    for name, title, steps in WORKFLOWS)
