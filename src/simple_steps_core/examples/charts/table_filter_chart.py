"""The app's plotly_charts example table-filter-chart: load a table, filter
it, chart what is left. bar_chart(acc, city, n) is a fold's step (rules.md §0.D): folds are
planned (simple_steps_core.planned, "folds"), and until then the step says so."""

from __future__ import annotations

from ...lang import mod, wf
from .. import Example
from ..standard import to_rows
from . import tools as T
from ._expected import EXPECTED

TOOLS = (to_rows, T.above_one, T.bar_chart)


def write(w) -> None:
    w["readings"] = to_rows[mod.source()](
        data='{"city": ["SF", "NYC", "LA", "Austin", "Boston", "Denver"], "n": [1, 4, 2, 5, 1, 3]}')
    w["big"] = T.above_one[mod.filter()](wf["readings"])
    w["chart"] = T.bar_chart[mod.collapse()](wf["big"])


EXAMPLE = Example(
    name="table-filter-chart",
    title="Table, filter, chart",
    about="The app's plotly_charts example: load a table, filter it, chart what is left.",
    tools=TOOLS,
    write=write,
    expected=EXPECTED.get("table-filter-chart", {}),
    needs=("plotly",),
)
