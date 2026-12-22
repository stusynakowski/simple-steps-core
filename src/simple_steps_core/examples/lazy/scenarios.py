"""Workflows changed over time, to see lazy runs (D51, D58, D60) from
outside (owner, 2026-12-21): a function applied to the first row, then to
every row; data that grows or is updated; a source that, run again, fetches
more rows or changed ones. Each stage is k.handle's messages; the record
says what every step gives after it and how many tool calls it made."""

from __future__ import annotations

import pandas as pd

from ...lang import simple_step_resource, simple_step_tool
from .. import Scenario
from ._expected import EXPECTED


@simple_step_tool
def double(n: int) -> int:
    """Twice n."""
    return n * 2


@simple_step_resource
class Feed:
    """A source whose world changes: each fetch has one row more than the
    last, and from the third on its first value is updated to 100."""

    def __init__(self, start: int = 3):
        self.start, self.fetches = start, 0

    @simple_step_tool
    def rows(self) -> pd.DataFrame:
        """What the feed holds now."""
        self.fetches += 1
        values = list(range(1, self.start + self.fetches))
        if self.fetches >= 3:
            values[0] = 100
        return pd.DataFrame({"n": values})


def _data(values: list) -> str:
    return f"load_table(data='{{\"n\": {values}}}')"


def _run() -> dict:
    return {"type": "Run"}


SCENARIOS = (
    Scenario(
        name="first-row-then-every-row",
        title="First row, then every row",
        about="A function applied to the first row only, then changed to apply to every row: the "
              "first row's value is reused, the others computed; changed back, nothing is called.",
        tools=(double,),
        stages=(
            ("the first row", (
                {"type": "AddStep", "name": "p", "text": _data([1, 2, 3, 4, 5])},
                {"type": "AddStep", "name": "f", "text": 'double[mod.map()](wf["p"][0:1]["n"])'},
                _run())),
            ("every row", (
                {"type": "SetExpression", "step": "f", "text": 'double[mod.map()](wf["p"]["n"])'},
                _run())),
            ("the first row again", (
                {"type": "SetExpression", "step": "f", "text": 'double[mod.map()](wf["p"][0:1]["n"])'},
                _run())),
        ),
        expected=EXPECTED.get("first-row-then-every-row", {}),
    ),
    Scenario(
        name="the-data-grows",
        title="The data grows, and is updated",
        about="A data step given a row more, then one value changed: the step reading it calls the "
              "tool for the new row, then for the changed one.",
        tools=(double,),
        stages=(
            ("three rows", (
                {"type": "AddStep", "name": "p", "text": _data([1, 2, 3])},
                {"type": "AddStep", "name": "d", "text": 'double[mod.map()](wf["p"])'},
                _run())),
            ("a row appended", (
                {"type": "SetExpression", "step": "p", "text": _data([1, 2, 3, 4])}, _run())),
            ("a value updated", (
                {"type": "SetExpression", "step": "p", "text": _data([1, 20, 3, 4])}, _run())),
        ),
        expected=EXPECTED.get("the-data-grows", {}),
    ),
    Scenario(
        name="run-again-fetches-more",
        title="Run again, it fetches more",
        about="A source whose world changes (a feed), refreshed: the first time it has a row more, "
              "the second a row more and its first value updated; the step reading it calls the tool "
              "only for the rows that are new or changed.",
        tools=(double,),
        types=(Feed,),
        stages=(
            ("first fetch", (
                {"type": "DefineResource", "name": "feed", "resource_type": "Feed", "settings": {}},
                {"type": "AddStep", "name": "fetched", "text": 'res["feed"].rows[mod.source()]()'},
                {"type": "AddStep", "name": "d", "text": 'double[mod.map()](wf["fetched"])'},
                _run())),
            ("refreshed: a row more", (
                {"type": "Refresh", "step": "fetched"}, _run())),
            ("refreshed: a row more, the first updated", (
                {"type": "Refresh", "step": "fetched"}, _run())),
        ),
        expected=EXPECTED.get("run-again-fetches-more", {}),
    ),
)
