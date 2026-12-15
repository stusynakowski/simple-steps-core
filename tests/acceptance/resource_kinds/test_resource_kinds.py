"""The app's resource_kinds example on the new core (D13; owner, 2026-12-14:
"import the example workflows ... to stress test what we are doing"): the
saved workflow, its formulas as the app wrote them, run, and every step
checked against the answers its runme.py expects; then saved and loaded
back, the same."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog

from . import tools
from .tools import WeatherAPI

HERE = Path(__file__).parent
SAVED = json.loads((HERE / "resource-kinds.simple-steps-workflow").read_text())

weather = WeatherAPI()
#: from the app's examples/resource_kinds/runme.py
EXPECT = {
    "regions": ["west", "east", "west"],
    "temps": [weather.temperature(c) for c in ("SF", "NYC", "LA")],
    "texts": ["hello", "load, refresh, clear"],
    "sizes": [5, 20],
    "squares": [1, 4, 9],
    "answer": ["[echo-1] HELLO"],
    "policy": ["read only"],
}


def build() -> Kernel:
    """The saved workflow, as the app would open it: its resources defined,
    each step's formula as written."""
    k = Kernel(Catalog(tools=[tools.to_rows], resources=tools.TYPES, loaded=tools.ready_made()))
    w = k.workflow
    for name, spec in SAVED["resources"].items():
        if spec["source"] == "defined":
            w.define(name, spec["type"], **spec.get("settings", {}))
    for step in SAVED["steps"]:
        w[step["name"]] = step["expression"]
    return k


@pytest.fixture(scope="module")
def ran() -> Kernel:
    k = build()
    k.workflow.run()
    return k


def test_every_step_completes(ran):
    w = ran.workflow
    assert {n: str(w[n].status) for n in w.steps} == {n: "completed" for n in w.steps}


@pytest.mark.parametrize("step", sorted(EXPECT))
def test_each_answer(ran, step):
    assert ran.workflow[step].data.sheet[step].tolist() == EXPECT[step]


def test_pool_info_names_its_build(ran):
    assert str(ran.workflow["pool_info"].data.sheet["pool_info"].iloc[0]).endswith(": 2 workers")


def test_saved_and_loaded_the_same(ran, tmp_path):
    ran.save(tmp_path)
    back = Kernel.load(tmp_path, tools=[tools.to_rows], resources=tools.TYPES,
                       loaded=tools.ready_made())
    w = back.workflow
    for step in EXPECT:
        assert w[step].expression.text == ran.workflow[step].expression.text, step
        assert w[step].status == "completed", step
        assert w[step].data.sheet[step].tolist() == EXPECT[step], step
