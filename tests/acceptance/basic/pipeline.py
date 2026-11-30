"""The table-tools workflow written in Python, one line per step: its saved
formulas are exactly these right-hand sides (the app's basic_pipeline.py's
twin, in the new core's syntax)."""

from __future__ import annotations

from simple_steps_core.canonical import Tool, core, mod, wf
from simple_steps_core.canonical.surface import join, load_table, stack, zip_
from simple_steps_core.canonical.kernel import Kernel

from . import tools as T

TOOLS = [T.make_range, T.slow_double, T.sometimes_fails, T.make_series, T.sample_people,
         T.classify_age, T.bucket_score, T.top_n, T.count_by, T.add_computed, T.describe_table,
         T.split_text, T.word_count, T.to_upper, T.reverse_text, T.build_record, T.empty_table]
(make_range, slow_double, sometimes_fails, make_series, sample_people, classify_age, bucket_score,
 top_n, count_by, add_computed, describe_table, split_text, word_count, to_upper, reverse_text,
 build_record, empty_table) = (Tool.of(f) for f in TOOLS)


def build_table_tools() -> Kernel:
    k = Kernel(tools=TOOLS)
    k["numbers"] = make_range[mod.source()](n=6, start=1)
    k["doubled"] = slow_double[mod.map()](wf["numbers"], delay_ms=0)
    k["checked"] = sometimes_fails[mod.map(), mod.try_except(default=-1)](wf["numbers"])
    k["series"] = make_series[mod.expand(), mod.name("item")](wf["numbers"], length=2)
    k["people"] = sample_people[mod.source()](count=8, seed=0)
    k["staged"] = classify_age[mod.map(), mod.name("stage")](wf["people"])
    k["banded"] = bucket_score[mod.map(), mod.name("band")](wf["people"], scheme="halves")
    k["top3"] = top_n[mod.pipe()](wf["people"], column="score", n=3)
    k["per_city"] = count_by[mod.pipe()](wf["people"], column="city")
    k["ages"] = add_computed[mod.pipe()](wf["people"], source_column="age", new_column="age_x2", operation="double")
    k["described"] = describe_table[mod.pipe()](wf["people"])
    k["words"] = split_text[mod.source()](text="alpha beta,gamma,delta epsilon zeta")
    k["counted"] = word_count[mod.map(), mod.name("words")](wf["words"])
    k["shout"] = to_upper[mod.map(), mod.name("upper")](wf["words"])
    k["backward"] = reverse_text[mod.map(), mod.name("reversed")](wf["words"])
    k["as_values"] = mod.rename(columns={"text": "value"})(wf["words"])
    k["records"] = build_record[mod.map(), mod.name("record")](wf["as_values"])
    k["empty"] = empty_table[mod.source()](columns="a,b")
    k["empty_described"] = describe_table[mod.pipe()](wf["empty"])
    return k


VERB_TOOLS = [T.scale, T.is_big, T.label_city, T.fan_out, T.make_coords, T.grid_cell, T.risky, T.make_pair]
(scale, is_big, label_city, fan_out, make_coords, grid_cell, risky, make_pair) = (
    Tool.of(f) for f in VERB_TOOLS)


def build_all_orchestrations() -> Kernel:
    k = Kernel(tools=VERB_TOOLS)
    k["readings"] = load_table(data='{"city": ["SF", "NYC", "SF", "LA"], "n": [1, 2, 3, 2]}')
    k["records"] = load_table(data='{"value": [{"city": "SF", "temp": 18.0}, {"city": "NYC", "temp": 31.0}]}')
    k["score"] = scale[mod.map()](wf["readings"])
    k["scored"] = zip_(wf["readings"], wf["score"])
    k["kept"] = is_big[mod.filter()](wf["scored"])
    k["head2"] = mod.slice(stop=2)(wf["scored"])
    k["ranked"] = mod.sort(by="score", ascending=False)(wf["scored"])
    k["unique_city"] = mod.distinct(columns=["city"])(wf["scored"])
    k["picked"] = mod.select(columns=["city", "score"])(wf["scored"])
    k["dropped"] = mod.drop(columns=["score"])(wf["scored"])
    k["renamed"] = mod.rename(columns={"n": "count"})(wf["scored"])
    k["bucket"] = label_city[mod.assign()](wf["scored"])
    k["per_city"] = wf["bucket"]["n"].sum(by="bucket")
    k["n_rows"] = wf["readings"]["n"].count()
    k["sum_n"] = wf["readings"]["n"].sum()
    k["bursts"] = fan_out[mod.expand()](wf["readings"])
    k["coords"] = make_coords[mod.expand()](wf["readings"])
    k["spread"] = mod.widen(column="coords")(wf["coords"])
    k["wide"] = mod.widen(column="value")(wf["records"])
    k["grid_search"] = grid_cell[mod.sweep(model=["a", "b"], window=[7, 30])]()
    k["robust"] = scale[mod.map(), mod.retry(times=2)](wf["readings"])
    k["auto_map"] = scale[mod.auto()](wf["readings"])
    k["auto_filter"] = is_big[mod.auto()](wf["readings"])
    k["auto_expand"] = fan_out[mod.auto()](wf["readings"])
    k["a_list"] = load_table(data='{"a_list": [[1, 2, 3, 4]]}')
    k["a_dict"] = load_table(data='{"a_dict": [{"x": 10, "y": 20}]}')
    k["a_scalar"] = load_table(data='{"a_scalar": [7]}')
    k["from_list"] = core.identity[mod.expand()](value=wf["a_list"]["a_list"])
    k["from_dict"] = mod.widen(column="a_dict")(wf["a_dict"])
    k["pairs"] = make_pair[mod.map()](wf["readings"])
    k["split"] = mod.widen(column="pairs")(wf["pairs"])
    k["ns"] = mod.select(columns=["n"])(wf["readings"])
    k["gathered"] = core.gather[mod.collapse()](values=wf["ns"]["n"])
    k["total_n"] = wf["ns"]["n"].sum()
    k["first_n"] = mod.slice(stop=1)(wf["ns"])
    k["last_n"] = mod.slice(start=-1)(wf["ns"])
    k["again"] = scale[mod.map()](wf["scored"])
    k["city_info"] = load_table(data='{"city": ["SF", "NYC", "LA"], "region": ["west", "east", "west"]}')
    k["more"] = load_table(data='{"city": ["BOS", "SEA"], "n": [5, 6]}')
    k["enriched"] = join(wf["readings"], wf["city_info"], on="city", how="left", expect="many_to_one")
    k["all_readings"] = stack(wf["readings"], wf["more"])
    k["scores_only"] = mod.select(columns=["score"])(wf["scored"])
    k["zipped"] = zip_(wf["ns"], wf["scores_only"])
    k["failure"] = risky[mod.map(), mod.try_except(), mod.retry(times=1)](wf["readings"])
    return k
