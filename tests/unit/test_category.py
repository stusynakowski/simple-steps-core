"""@simple_step_tool(category=...) (D64): optional, carried with the UI's
notes under extras["simple_steps.ui"], unchecked, never part of a run key."""
from __future__ import annotations

import pandas as pd

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog, simple_step_tool


def half(x: float) -> float:
    return x / 2


def test_category_is_carried_and_never_hashed():
    plain = simple_step_tool(half)
    listed = simple_step_tool(category="Math", ui={"x": "slider"})(half)
    assert listed.extras["simple_steps.ui"] == {"x": "slider", "category": "Math"}
    assert "simple_steps.ui" not in plain.extras
    keys = []
    for t in (plain, listed):
        k = Kernel(Catalog(tools=[t]))
        k.workflow["p"] = pd.DataFrame({"x": [2.0]})
        k.workflow["h"] = 'half[mod.map()](x=wf["p"]["x"])'
        k.workflow.run()
        keys.append(k._run_key("h"))
    assert keys[0] == keys[1]
