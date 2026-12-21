"""The app's dummy_llm example (resources workflow) on the new core (D13,
D61): resources given to tools as arguments, bound tools on named
instances, and a ready-made resource with a saved override; every answer
its runme.py expects, then saved and loaded back. Its local-llm workflow
needs a real model (Ollama) and isn't ported: the app's runme skips it too."""
from __future__ import annotations

import pytest

from simple_steps_core import examples
from simple_steps_core.engine import Kernel
from simple_steps_core.examples.dummy_llm import resources as example

SAVED = examples.saved("resources")
TOOLS = list(example.TOOLS)
TYPES = list(example.TYPES)

#: from the app's examples/dummy_llm/runme.py
EXPECT = {
    "regions": ["west", "east", "west", "west"],
    "summaries": ["[fake-1] A", "[fake-1] B"],
    "tiny_summaries": ["[tiny-1] A", "[tiny-1] B"],
    "regions_bound": ["west", "east", "west", "west"],
    "hello": ["[fake-1] HI"],
    "house_summaries": ["[house-2] A", "[house-2] B"],     # the saved override wins
}
#: a plain call reading the workflow is a step (D38): contradiction X1, not built yet
WAITING = {"inferred": ('res["db"].lookup(wf["keys"])',
                        "X1: a plain call with a pick is a step (D38), not built yet")}


def build() -> Kernel:
    """The example from its saved text (resources, then steps)."""
    return examples.from_saved(SAVED, TOOLS, TYPES, example.ready_made())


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


@pytest.mark.parametrize("step", sorted(WAITING))
def test_waiting_on_x1(step):
    k = build()
    text, why = WAITING[step]
    k.workflow[step] = text                                  # refused today: kept, invalid (D52)
    if k.workflow[step].status == "invalid":
        pytest.xfail(why)
    k.workflow.run()
    assert k.workflow[step].data.sheet[step].tolist() == EXPECT["regions_bound"]


def test_saved_and_loaded_the_same(ran, tmp_path):
    ran.save(tmp_path)
    w = Kernel.load(tmp_path, tools=TOOLS, resources=TYPES, loaded=example.ready_made()).workflow
    for step in EXPECT:
        assert w[step].status == "completed", step
        assert w[step].data.sheet[step].tolist() == EXPECT[step], step
