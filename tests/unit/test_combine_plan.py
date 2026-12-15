"""A combine's planned columns are known only when every side's are
(found porting the app's agent_demo example): zip_ of a source not run yet
and a step reading it said 'total' was all it would hold, so a filter
reading it took the whole table for one column."""
from __future__ import annotations

import pandas as pd

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog, simple_step_tool


@simple_step_tool
def orders() -> pd.DataFrame:
    return pd.DataFrame({"id": [1, 2], "total": [50.0, 150.0]})


@simple_step_tool
def double(total: float) -> float:
    return total * 2


@simple_step_tool
def large(total: float, threshold: float = 100) -> bool:
    return total > threshold


def test_a_side_not_run_leaves_the_combined_columns_unknown():
    k = Kernel(Catalog(tools=[orders, double, large]))
    w = k.workflow
    w["o"] = "orders[mod.source()]()"
    w["d"] = 'double[mod.map()](total=wf["o"]["total"])'
    w["z"] = 'zip_(wf["o"], wf["d"])'
    assert not dict(w._schemas_before("x"))["z"].columns_known
    w["big"] = 'large[mod.filter()](wf["z"], threshold=100)'          # bound by name, then checked
    w.run()
    assert w["big"].status == "completed" and w["big"].data.sheet["id"].tolist() == [2]
