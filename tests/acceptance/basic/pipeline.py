"""The table-tools workflow written in Python, one line per step: its saved
formulas are exactly these right-hand sides (the app's basic_pipeline.py's
twin, in the new core's syntax)."""

from __future__ import annotations

from simple_steps_core.canonical import Tool, mod, wf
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
