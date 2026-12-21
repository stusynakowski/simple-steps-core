"""The app's plotly_charts example on the new core (D13, D61): rich cells
(images, tables, a Plotly figure) and a filter; every answer its runme.py
expects, then saved and loaded. Needs plotly: skipped, said, without it.

Two of its steps don't run as written, each said: city_chart declares no
return type, so as a source its value is read as a table (D59) and the run
names the fix, declaring it; bar_chart is a reducer, and folds are phase 7."""
from __future__ import annotations

import numpy as np
import pytest

go = pytest.importorskip("plotly.graph_objects", reason="the charts example draws with plotly (D61)")

from simple_steps_core.engine import Kernel  # noqa: E402
from simple_steps_core.lang import Catalog, simple_step_tool  # noqa: E402

from simple_steps_core import examples  # noqa: E402
from simple_steps_core.examples.charts import tools as T  # noqa: E402
from simple_steps_core.examples.standard import to_rows  # noqa: E402

TOOLS = [to_rows, T.swatch, T.brightness, T.profile, T.city_chart, T.above_one, T.bar_chart]


def build(name: str, tools: list = TOOLS) -> Kernel:
    """Example *name* (simple_steps_core.examples) from its saved text, run."""
    saved = examples.saved(name)
    k = Kernel(Catalog(tools=tools))
    for step in saved["steps"]:
        k.workflow[step["name"]] = step["expression"]
    k.workflow.run()
    return k


def bar(figure, x, y, title):
    """The app's runme check: one bar trace of *x* against *y*, titled *title*."""
    return (hasattr(figure, "to_plotly_json") and [t.type for t in figure.data] == ["bar"]
            and list(figure.data[0].x) == x and list(figure.data[0].y) == y
            and figure.layout.title.text == title)


@pytest.fixture(scope="module")
def rich() -> Kernel:
    return build("rich-cells")


def test_swatches_are_images(rich):
    swatches = rich.workflow["swatches"].data.sheet["swatch"].tolist()
    assert all(isinstance(s, np.ndarray) and s.shape == (16, 16, 3) and s.dtype == np.uint8
               for s in swatches)
    assert [s[0, 0, 0] for s in swatches] == [min(255, 60 * n) for n in [1, 2, 3, 2]]


def test_brightness_and_tables_in_cells(rich):
    w = rich.workflow
    assert w["bright"].data.sheet["brightness"].tolist() == [62.67, 82.67, 102.67, 82.67]
    assert all(list(t.columns) == ["city", "n", "double"] for t in w["profiles"].data.sheet["profile"])


def test_an_undeclared_chart_says_to_declare_it(rich):
    st = rich.workflow["chart"].status
    assert st == "failed" and "declare it: def city_chart(…) -> Figure" in rich.workflow["chart"].data.cell(0, "chart").why


def test_declared_the_chart_is_one_cell():
    @simple_step_tool
    def city_chart(cities: list, counts: list) -> go.Figure:       # the app's, its return declared
        return T.city_chart.fn(cities, counts)
    k = build("rich-cells", [t for t in TOOLS if t.name != "city_chart"] + [city_chart])
    figure = k.workflow["chart"].data.sheet["chart"].iloc[0]
    assert bar(figure, ["SF", "NYC", "LA"], [2, 1, 1], "Readings per city")


def test_the_filter():
    k = build("table-filter-chart")
    assert k.workflow["big"].data.sheet.to_dict("list") == \
        {"city": ["NYC", "LA", "Austin", "Denver"], "n": [4, 2, 5, 3]}
    if k.workflow["chart"].status != "completed":
        pytest.xfail("bar_chart(acc, city, n) is a reducer: folds are phase 7")


def test_rich_cells_saved_and_loaded(rich, tmp_path):
    report = rich.save(tmp_path)
    # a cell holding a table can't be kept yet (cell types: phase 7): said, and it re-runs
    assert [(r["step"], "a DataFrame can't be kept" in r["reasons"][0]) for r in report] == \
        [("profiles", True)]
    w = Kernel.load(tmp_path, tools=TOOLS).workflow
    assert w["bright"].data.sheet["brightness"].tolist() == [62.67, 82.67, 102.67, 82.67]
    assert [s.shape for s in w["swatches"].data.sheet["swatch"]] == [(16, 16, 3)] * 4
    assert w["profiles"].status == "staged"
    w["profiles"].run()
    assert all(list(t.columns) == ["city", "n", "double"] for t in w["profiles"].data.sheet["profile"])
