"""The app's agent_demo example without its agent (the agent lives in the
app; owner, 2026-12-21): the reference workflow a good agent builds from the
orders tools. The app's per_city folds sum_totals(acc, total) with
collapse(initial=0); folds are planned, so it's written with core's sum, the
same answer."""

from __future__ import annotations

from ...lang import mod, wf, zip_
from .. import Example
from . import tools as T
from ._expected import EXPECTED

TOOLS = (T.sample_orders, T.line_total, T.is_large_order, T.month_of, T.with_discount, T.sum_totals)


def write(w) -> None:
    w["orders"] = T.sample_orders[mod.source()]()
    w["totals"] = T.line_total[mod.map(), mod.name("total")](wf["orders"])
    w["with_totals"] = zip_(wf["orders"], wf["totals"])
    w["large"] = T.is_large_order[mod.filter()](wf["with_totals"], threshold=100)
    w["ranked"] = mod.sort(by="total", ascending=False)(wf["large"])
    w["per_city"] = wf["with_totals"]["total"].sum(by="city")
    w["months"] = T.month_of[mod.map(), mod.name("month")](wf["orders"])


EXAMPLE = Example(
    name="reference",
    title="Reference: what a good agent builds",
    about="The app's agent_demo reference workflow, from the orders tools, without the agent.",
    tools=TOOLS,
    write=write,
    expected=EXPECTED.get("reference", {}),
)
