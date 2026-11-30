"""The table-tools workflow written in Python, one line per step: its saved
formulas are exactly these right-hand sides (the app's basic_pipeline.py's
twin, in the new core's syntax)."""

from __future__ import annotations

from simple_steps_core.canonical import Tool, core, mod, wf
from simple_steps_core.canonical.surface import join, load_table, stack, zip_
from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.canonical.workflow import Workflow

from . import tools as T

TOOLS = [T.make_range, T.slow_double, T.sometimes_fails, T.make_series, T.sample_people,
         T.classify_age, T.bucket_score, T.top_n, T.count_by, T.add_computed, T.describe_table,
         T.split_text, T.word_count, T.to_upper, T.reverse_text, T.build_record, T.empty_table]
(make_range, slow_double, sometimes_fails, make_series, sample_people, classify_age, bucket_score,
 top_n, count_by, add_computed, describe_table, split_text, word_count, to_upper, reverse_text,
 build_record, empty_table) = (Tool.of(f) for f in TOOLS)


def build_table_tools() -> Kernel:
    w = Workflow(tools=TOOLS)
    w["numbers"] = make_range[mod.source()](n=6, start=1)
    w["doubled"] = slow_double[mod.map()](wf["numbers"], delay_ms=0)
    w["checked"] = sometimes_fails[mod.map(), mod.try_except(default=-1)](wf["numbers"])
    w["series"] = make_series[mod.expand(), mod.name("item")](wf["numbers"], length=2)
    w["people"] = sample_people[mod.source()](count=8, seed=0)
    w["staged"] = classify_age[mod.map(), mod.name("stage")](wf["people"])
    w["banded"] = bucket_score[mod.map(), mod.name("band")](wf["people"], scheme="halves")
    w["top3"] = top_n[mod.pipe()](wf["people"], column="score", n=3)
    w["per_city"] = count_by[mod.pipe()](wf["people"], column="city")
    w["ages"] = add_computed[mod.pipe()](wf["people"], source_column="age", new_column="age_x2", operation="double")
    w["described"] = describe_table[mod.pipe()](wf["people"])
    w["words"] = split_text[mod.source()](text="alpha beta,gamma,delta epsilon zeta")
    w["counted"] = word_count[mod.map(), mod.name("words")](wf["words"])
    w["shout"] = to_upper[mod.map(), mod.name("upper")](wf["words"])
    w["backward"] = reverse_text[mod.map(), mod.name("reversed")](wf["words"])
    w["as_values"] = mod.rename(columns={"text": "value"})(wf["words"])
    w["records"] = build_record[mod.map(), mod.name("record")](wf["as_values"])
    w["empty"] = empty_table[mod.source()](columns="a,b")
    w["empty_described"] = describe_table[mod.pipe()](wf["empty"])
    return Kernel(w)


VERB_TOOLS = [T.scale, T.is_big, T.label_city, T.fan_out, T.make_coords, T.grid_cell, T.risky, T.make_pair]
(scale, is_big, label_city, fan_out, make_coords, grid_cell, risky, make_pair) = (
    Tool.of(f) for f in VERB_TOOLS)


def build_all_orchestrations() -> Kernel:
    w = Workflow(tools=VERB_TOOLS)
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
    return Kernel(w)
