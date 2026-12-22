"""The app's agent_demo example without its agent (owner, 2026-12-14: the
agent is phase 6): the orders tools and the reference workflow a good agent
builds, each step checked the way the app's tasks.py checks an answer (by
its output, not its formula); then saved and loaded. And the mistakes the
app's runme.py feeds its checks: w.check refuses each, naming why, and
records nothing (what the agent will lean on, phase 6)."""
from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core import examples
from simple_steps_core.engine import Kernel
from simple_steps_core.examples.orders import reference as example
from simple_steps_core.lang import Catalog

SAVED = examples.saved("reference")
TOOLS = list(example.TOOLS)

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
    """The reference workflow from its saved text."""
    return examples.from_saved(SAVED, TOOLS)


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


def test_the_app_s_fold_gives_the_same_revenue_as_the_sum():
    """The app's per_city, sum_totals(acc, total) folded per city with
    collapse(by=, initial=0), is a fold now (D73): the same revenue as the
    reference workflow's sum."""
    k = Kernel(Catalog(tools=TOOLS))
    k.workflow["orders"] = SAVED["steps"][0]["expression"]
    k.workflow["totals"] = 'line_total[mod.map(), mod.name("total")](wf["orders"])'
    k.workflow["with_totals"] = 'zip_(wf["orders"], wf["totals"])'
    k.workflow["per_city"] = 'sum_totals[mod.collapse(by="city", initial=0)](wf["with_totals"])'
    k.workflow.run()
    assert k.workflow["per_city"].status == "completed"
    assert sorted(k.workflow["per_city"].data.sheet["per_city"]) == CITY_REVENUE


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
