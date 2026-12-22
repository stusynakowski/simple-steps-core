"""The app's basic example, all-orchestrations (44 steps), run three ways
that must agree: built in Python (simple_steps_core.examples), from its saved text, and
saved and loaded as a session. Each step is compared with the old engine
running the app's original formula, every difference named by why."""

from __future__ import annotations

import re

import pandas as pd
import pytest

import simple_steps_core as old
from simple_steps_core.canonical.kernel import Kernel

from simple_steps_core import examples
from simple_steps_core.examples.basic import all_orchestrations
from simple_steps_core.examples.basic import tools as T

VERB_TOOLS = list(all_orchestrations.TOOLS)
WORKFLOW = examples.saved("all-orchestrations")
STEPS = [s["name"] for s in WORKFLOW["steps"]]

#: the app's formulas (old syntax), where the old engine can run them
ORIGINAL = {
    "score": 'scale[mod.map(), mod.name("score")](wf["readings"])',
    "scored": 'zip_(wf["readings"], wf["score"])',
    "kept": 'is_big[mod.filter()](wf["scored"])',
    "head2": 'identity[mod.slice(stop=2)](wf["scored"])',
    "ranked": 'identity[mod.sort(by="score", ascending=False)](wf["scored"])',
    "unique_city": 'identity[mod.distinct(columns=["city"])](wf["scored"])',
    "picked": 'identity[mod.select(columns=["city", "score"])](wf["scored"])',
    "dropped": 'identity[mod.drop(columns=["score"])](wf["scored"])',
    "renamed": 'identity[mod.rename(columns={"n": "count"})](wf["scored"])',
    "bucket": 'label_city[mod.group(), mod.name("bucket")](wf["scored"])',
    "n_rows": 'count[mod.collapse()](wf["readings"])',
    "bursts": 'fan_out[mod.expand(), mod.name("item")](wf["readings"])',
    "coords": 'make_coords[mod.expand()](wf["readings"])',
    "spread": 'identity[mod.widen(columns=["axis", "val"])](wf["coords"])',
    "wide": 'identity[mod.widen(columns=["city", "temp"])](wf["records"])',
    "grid_search": 'grid_cell[mod.sweep(model=["a", "b"], window=[7, 30])]',
    "robust": 'scale[mod.map(), mod.name("score"), mod.retry(times=2), mod.timeout(seconds=5)](wf["readings"])',
    "auto_map": 'scale(wf["readings"])',
    "auto_filter": 'is_big(wf["readings"])',
    "auto_expand": 'fan_out(wf["readings"])',
    "from_list": 'identity[mod.expand()](wf["a_list"])',
    "from_dict": 'identity[mod.widen(columns=["x", "y"])](wf["a_dict"])',
    "pairs": 'make_pair[mod.map()](wf["readings"])',
    "split": 'identity[mod.widen()](wf["pairs"])',
    "ns": 'identity[mod.select(columns=["n"])](wf["readings"])',
    "gathered": 'gather[mod.collapse()](wf["ns"])',
    "total_n": 'total[mod.collapse()](wf["ns"])',
    "first_n": 'first[mod.collapse()](wf["ns"])',
    "last_n": 'last[mod.collapse()](wf["ns"])',
    "again": 'scale[mod.map(), mod.name("again")](wf["scored"])',
    "enriched": 'join(wf["readings"], wf["city_info"], on="city", how="left")',
    "all_readings": 'stack(wf["readings"], wf["more"])',
    "scores_only": 'identity[mod.select(columns=["score"])](wf["scored"])',
    "zipped": 'zip_(wf["ns"], wf["scores_only"])',
    "failure": 'risky[mod.map(), mod.name("out"), mod.try_except(), mod.retry(times=1)](wf["readings"])',
}
DATA = {"readings", "records", "a_list", "a_dict", "a_scalar", "city_info", "more"}

#: why a step's shape differs from the old engine's, each decided; compared by values then
#: (the old engine's '#step' lineage columns are dropped first: lineage isn't data unless copied)
NAMED_BY_STEP = {"robust", "gathered", "total_n", "first_n", "last_n"}        # a step names its column
EXPAND_KEEPS_INPUT = {"bursts": "item", "coords": "coords", "auto_expand": "auto_expand",
                      "from_list": "from_list"}                            # V10: the input beside
SPREAD_KEEPS_INPUT = {"spread": ["axis", "val"]}
#: try_except() keeps each call's error in its cell (D72), where the old engine left NaN
CAUGHT_KEEPS_ERROR = {"failure"}


def run_all(k: Kernel) -> Kernel:
    for name in k.workflow.steps:
        k.workflow[name].run()
    return k


def shown(frame: pd.DataFrame) -> tuple:
    return list(frame.columns), frame.reset_index(drop=True).astype(str).values.tolist()


@pytest.fixture(scope="module")
def python():
    return run_all(examples.open("all-orchestrations"))


def test_every_step_completes(python):
    assert python.workflow.steps == tuple(STEPS)
    assert {n: python.workflow[n].status for n in STEPS} == {n: "completed" for n in STEPS}


def test_text_and_saved_and_loaded_are_the_same(python, tmp_path):
    text = Kernel(tools=VERB_TOOLS)
    for s in WORKFLOW["steps"]:
        text.workflow[s["name"]] = s["expression"]
    run_all(text)
    python.save(tmp_path)
    loaded = Kernel.load(tmp_path, tools=VERB_TOOLS)
    for n in STEPS:
        assert text.workflow[n].expression.text == python.workflow[n].expression.text == loaded.workflow[n].expression.text, n
        assert shown(text.workflow[n].data.sheet) == shown(python.workflow[n].data.sheet) == shown(
            loaded.workflow[n].data.sheet), n


def test_the_fold_is_the_sum_methods_and_auto_refuses_it(python):
    readings = pd.DataFrame({"city": ["SF", "NYC", "SF", "LA"], "n": [1, 2, 3, 2]})
    per_city = python.workflow["per_city"].data.sheet
    assert dict(zip(per_city["bucket"], per_city["per_city"])) == readings.groupby("city")["n"].sum().to_dict()
    assert python.workflow["sum_n"].data.sheet["sum_n"].tolist() == [readings["n"].sum()]
    k = Kernel(tools=VERB_TOOLS + [T.add_n])
    k.workflow["readings"] = readings
    k.workflow["auto_collapse"] = 'add_n[mod.auto()](wf["readings"])'   # refused: kept, invalid (D52)
    st = k.workflow["auto_collapse"].status
    assert st == "invalid" and re.search("RP0.*accumulator", str(st.problems[0]))


def test_each_step_means_what_the_app_s_formula_meant(python):
    k = old.Kernel(old.Catalog(tools=[old.tool(f) for f in VERB_TOOLS]))
    names = {"mod": old.mod, "wf": old.wf, "join": old.join, "stack": old.stack, "zip_": old.zip_,
             **{n: old.op(n) for n in ("identity", "count", "gather", "total", "first", "last")},
             **{f.__name__: old.tool(f) for f in VERB_TOOLS}}
    for n in STEPS:
        if n in DATA:
            k.workflow[n] = python.workflow[n].data.sheet
        elif n in ORIGINAL:
            k.workflow[n] = eval(ORIGINAL[n], dict(names))
        else:
            continue
        k.run(n)
        theirs = k.step(n).output.data.reset_index(drop=True)
        theirs = theirs[[c for c in theirs.columns if not str(c).startswith("#")]]
        mine = python.workflow[n].data.sheet.reset_index(drop=True)
        if n in EXPAND_KEEPS_INPUT:
            assert mine[n].astype(str).tolist() == theirs[EXPAND_KEEPS_INPUT[n]].astype(str).tolist(), n
        elif n in SPREAD_KEEPS_INPUT:
            spread_columns = SPREAD_KEEPS_INPUT[n]
            assert shown(mine[spread_columns]) == shown(theirs[spread_columns]), n
        elif n in CAUGHT_KEEPS_ERROR:
            for m_row, t_row in zip(shown(mine)[1], shown(theirs)[1]):
                assert m_row == t_row or ([str(v) for v in t_row] == ["nan"] and m_row[0].startswith("✗ ")), (n, m_row, t_row)
        elif n in NAMED_BY_STEP:
            assert shown(mine)[1] == shown(theirs)[1], n
        else:
            assert shown(mine) == shown(theirs), n
