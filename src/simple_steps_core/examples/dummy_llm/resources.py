"""The app's dummy_llm example, resources: resources given to tools as
arguments, tools bound to named instances, and a ready-made resource with a
saved override. Every resource is a deterministic dummy, so every answer is
exact. (Its ``inferred`` step, a plain call reading the workflow, waits for
plain calls: simple_steps_core.planned. Its local-llm workflow needs a real
model and isn't here.)"""

from __future__ import annotations

from ...lang import Loaded, mod, res, wf, zip_
from .. import Example
from ..standard import to_rows
from . import tools as T
from ._expected import EXPECTED

TOOLS = (to_rows, T.enrich, T.summarize)
TYPES = (T.FakeDB, T.FakeLLM, T.TinyLLM)


def ready_made() -> dict:
    """What the deployment provides: house_llm, a FakeLLM (no network: the
    tools module's ready_made() also offers a local model when Ollama runs)."""
    return {"house_llm": Loaded(T.FakeLLM, model="house-1")}


def write(w) -> None:
    w.define("db", "FakeDB")
    w.define("llm", "FakeLLM", model="fake-1")
    w.define("tiny", "TinyLLM", model="tiny-1")
    w.define("house_llm", model="house-2")                  # ready-made: its saved override
    w["readings"] = to_rows[mod.source()](data='{"city": ["SF", "NYC", "SF", "LA"], "n": [1, 2, 3, 2]}')
    w["notes"] = to_rows[mod.source()](data='{"text": ["a", "b"]}')
    w["keys"] = mod.rename(columns={"city": "key"})(wf["readings"])
    w["regions"] = T.enrich[mod.map()](wf["readings"], db=res["db"])
    w["summaries"] = T.summarize[mod.map()](wf["notes"], llm=res["llm"])
    w["tiny_summaries"] = T.summarize[mod.map()](wf["notes"], res["tiny"])
    w["regions_bound"] = res["db"].lookup[mod.map()](wf["keys"])
    w["hello"] = res["llm"].complete[mod.source()](prompt="hi")
    w["region_table"] = zip_(wf["readings"], wf["regions"])
    w["house_summaries"] = T.summarize[mod.map()](wf["notes"], llm=res["house_llm"])


EXAMPLE = Example(
    name="resources",
    title="Resources",
    about="The app's dummy_llm example: resources as arguments, bound tools on named "
          "instances, a ready-made resource with a saved override.",
    tools=TOOLS,
    write=write,
    expected=EXPECTED.get("resources", {}),
    types=TYPES,
    loaded=ready_made,
)
