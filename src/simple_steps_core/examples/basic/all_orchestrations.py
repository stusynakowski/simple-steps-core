"""The app's basic example all-orchestrations (44 steps), in the new core's syntax: one assignment per
step. Its saved workflow is ``examples.saved('all-orchestrations')``, made from this."""

from __future__ import annotations

from ...lang import Tool, core, join, load_table, mod, stack, wf, zip_
from .. import Example
from . import tools as T
from ._expected import EXPECTED

TOOLS = (T.scale, T.is_big, T.label_city, T.fan_out, T.make_coords, T.grid_cell, T.risky, T.make_pair,)
(scale, is_big, label_city, fan_out, make_coords, grid_cell, risky, make_pair,) = (Tool.of(f) for f in TOOLS)


def write(w) -> None:
    w["readings"] = load_table(data='{"city": ["SF", "NYC", "SF", "LA"], "n": [1, 2, 3, 2]}')
    w["records"] = load_table(data='{"value": [{"city": "SF", "temp": 18.0}, {"city": "NYC", "temp": 31.0}]}')
    w["score"] = scale[mod.map()](wf["readings"])
    w["scored"] = zip_(wf["readings"], wf["score"])
    w["kept"] = is_big[mod.filter()](wf["scored"])
    w["head2"] = mod.slice(stop=2)(wf["scored"])
    w["ranked"] = mod.sort(by="score", ascending=False)(wf["scored"])
    w["unique_city"] = mod.distinct(columns=["city"])(wf["scored"])
    w["picked"] = mod.select(columns=["city", "score"])(wf["scored"])
    w["dropped"] = mod.drop(columns=["score"])(wf["scored"])
    w["renamed"] = mod.rename(columns={"n": "count"})(wf["scored"])
    w["bucket"] = label_city[mod.assign()](wf["scored"])
    w["per_city"] = wf["bucket"]["n"].sum(by="bucket")
    w["n_rows"] = wf["readings"]["n"].count()
    w["sum_n"] = wf["readings"]["n"].sum()
    w["bursts"] = fan_out[mod.expand()](wf["readings"])
    w["coords"] = make_coords[mod.expand()](wf["readings"])
    w["spread"] = mod.widen(column="coords")(wf["coords"])
    w["wide"] = mod.widen(column="value")(wf["records"])
    w["grid_search"] = grid_cell[mod.sweep(model=["a", "b"], window=[7, 30])]()
    w["robust"] = scale[mod.map(), mod.retry(times=2)](wf["readings"])
    w["auto_map"] = scale[mod.auto()](wf["readings"])
    w["auto_filter"] = is_big[mod.auto()](wf["readings"])
    w["auto_expand"] = fan_out[mod.auto()](wf["readings"])
    w["a_list"] = load_table(data='{"a_list": [[1, 2, 3, 4]]}')
    w["a_dict"] = load_table(data='{"a_dict": [{"x": 10, "y": 20}]}')
    w["a_scalar"] = load_table(data='{"a_scalar": [7]}')
    w["from_list"] = core.identity[mod.expand()](value=wf["a_list"]["a_list"])
    w["from_dict"] = mod.widen(column="a_dict")(wf["a_dict"])
    w["pairs"] = make_pair[mod.map()](wf["readings"])
    w["split"] = mod.widen(column="pairs")(wf["pairs"])
    w["ns"] = mod.select(columns=["n"])(wf["readings"])
    w["gathered"] = core.gather[mod.collapse()](values=wf["ns"]["n"])
    w["total_n"] = wf["ns"]["n"].sum()
    w["first_n"] = mod.slice(stop=1)(wf["ns"])
    w["last_n"] = mod.slice(start=-1)(wf["ns"])
    w["again"] = scale[mod.map()](wf["scored"])
    w["city_info"] = load_table(data='{"city": ["SF", "NYC", "LA"], "region": ["west", "east", "west"]}')
    w["more"] = load_table(data='{"city": ["BOS", "SEA"], "n": [5, 6]}')
    w["enriched"] = join(wf["readings"], wf["city_info"], on="city", how="left", expect="many_to_one")
    w["all_readings"] = stack(wf["readings"], wf["more"])
    w["scores_only"] = mod.select(columns=["score"])(wf["scored"])
    w["zipped"] = zip_(wf["ns"], wf["scores_only"])
    w["failure"] = risky[mod.map(), mod.try_except(), mod.retry(times=1)](wf["readings"])


EXAMPLE = Example(
    name='all-orchestrations',
    title='All orchestrations',
    about=("The app's basic example, all-orchestrations, in the new core's syntax (2026-12-01): one line per step, nothing redundant. Changed: to_rows is load_table(data=...); identity[mod.<verb>(...)] is the table verb mod.<verb>(...)(...); group is assign; the fold add_n(acc, n) is the methods .sum(by=), .sum(); a bare call is mod.auto(); timeout waits for phase 5; first/last are mod.slice; gather is core.gather with collapse. auto_collapse (a fold under auto) is refused in the new core."),
    tools=TOOLS,
    write=write,
    expected=EXPECTED.get('all-orchestrations', {}),
)
