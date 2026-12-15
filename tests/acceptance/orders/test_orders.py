"""The app's agent_demo example without its agent (owner, 2026-12-14: the
agent is phase 6): the orders tools and the reference workflow a good agent
builds, each step checked the way the app's tasks.py checks an answer (by
its output, not its formula); then saved and loaded. And the mistakes the
app's runme.py feeds its checks: w.check refuses each, naming why, and
records nothing (what the agent will lean on, phase 6)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog

from . import tools as T

HERE = Path(__file__).parent
SAVED = json.loads((HERE / "reference.simple-steps-workflow").read_text())
TOOLS = [T.sample_orders, T.line_total, T.is_large_order, T.month_of, T.with_discount, T.sum_totals]

#: the old engine's spellings, and the new core's for the same step
SPELLED = {
    'identity[mod.sort(by="total", ascending=False)](wf["large"])':
        'mod.sort(by="total", ascending=False)(wf["large"])',
    # a reducer folded with collapse(initial=…) is phase 7's (folds); the same
    # answer, the revenue per city, written with core's sum
    'sum_totals[mod.collapse(by="city", initial=0)](wf["with_totals"])':
        'wf["with_totals"]["total"].sum(by="city")',
}

# ── the app's checks (examples/agent_demo/tasks.py), as they are ─────────────
TOTALS = [140.0, 112.0, 13.5, 60.0, 72.0, 13.5, 140.0, 28.0, 234.0, 78.0, 9.0, 60.0]
MONTHS = ["2026-02", "2026-02", "2026-03", "2026-01", "2026-02", "2026-02",
          "2026-02", "2026-02", "2026-01", "2026-03", "2026-03", "2026-01"]
CITY_REVENUE = [94.5, 213.5, 234.0, 418.0]


def _column_equal(data: pd.DataFrame, values: list) -> bool:
    return any(list(data[c]) == values for c in data.columns)


def _totals(data):
    return _column_equal(data, TOTALS) or "no column holds price × quantity for every order"


def _with_totals(data):
    if "order_id" not in data or "city" not in data:
        return f"columns {list(data.columns)}: want each order (order_id, city, …) beside its total"
    return _column_equal(data, TOTALS) or "no column holds price × quantity for every order"


def _large(data):
    found = sorted(data["order_id"]) if "order_id" in data else None
    return found == [1001, 1002, 1007, 1009] or f"kept orders {found}, not 1001, 1002, 1007, 1009"


def _ranked(data):
    found = list(data["order_id"]) if "order_id" in data else None
    return (bool(found) and len(found) == 4 and found[0] == 1009 and found[-1] == 1002) \
        or f"order {found}: want the 4 large orders, 1009 first and 1002 last"


def _per_city(data):
    numeric = [sorted(data[c]) for c in data.columns if pd.api.types.is_numeric_dtype(data[c])]
    return (len(data) == 4 and CITY_REVENUE in numeric) \
        or f"{len(data)} rows; want 4 cities with revenue {CITY_REVENUE}"


def _months(data):
    return _column_equal(data, MONTHS) or "no column holds each order's YYYY-MM month"



CHECKS = {"totals": _totals, "with_totals": _with_totals, "large": _large, "ranked": _ranked,
          "per_city": _per_city, "months": _months}


def build() -> Kernel:
    k = Kernel(Catalog(tools=TOOLS))
    for step in SAVED["steps"]:
        k.workflow[step["name"]] = SPELLED.get(step["expression"], step["expression"])
    return k


@pytest.fixture(scope="module")
def ran() -> Kernel:
    k = build()
    k.workflow.run()
    return k


def test_every_step_completes(ran):
    w = ran.workflow
    assert {n: str(w[n].status) for n in w.steps} == {n: "completed" for n in w.steps}


@pytest.mark.parametrize("step", sorted(CHECKS))
def test_each_answer(ran, step):
    assert CHECKS[step](ran.workflow[step].data.sheet) is True


def test_saved_and_loaded_the_same(ran, tmp_path):
    ran.save(tmp_path)
    w = Kernel.load(tmp_path, tools=TOOLS).workflow
    for step, check in CHECKS.items():
        assert check(w[step].data.sheet) is True, step


def test_the_reducer_waits_for_folds():
    k = Kernel(Catalog(tools=TOOLS))
    k.workflow["orders"] = SAVED["steps"][0]["expression"]
    with pytest.raises(Exception, match="collapse takes by, not 'initial'"):
        k.workflow["per_city"] = 'sum_totals[mod.collapse(by="city", initial=0)](wf["orders"])'


#: from the app's runme.py: what a model writes, and what the check must say
MISTAKES = [
    ('line_total[mod.map()](orders)', "a source is a pick"),
    ('order_total[mod.map()](wf["orders"])', "no tool 'order_total'"),
    ('is_large_order[mod.filter()](wf["totals"])', "no step 'totals'"),
    ('summarize[mod.map()](wf["orders"], llm=res["llm"])', "no tool 'summarize'"),
]


@pytest.mark.parametrize("formula,says", MISTAKES)
def test_check_refuses_each_mistake_and_records_nothing(formula, says):
    k = Kernel(Catalog(tools=TOOLS))
    w = k.workflow
    w["orders"] = SAVED["steps"][0]["expression"]
    version = w.version
    try:
        c = w.check(formula)
        said = repr(c.status)
        assert c.status == "invalid"
    except Exception as e:                         # raised when written today; D52 makes it invalid
        said = str(e)
    assert says in said
    assert (w.version, w.steps) == (version, ("orders",))
