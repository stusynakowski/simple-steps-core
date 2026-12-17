"""The app's basic example table-tools, in the new core's syntax: one assignment per
step. Its saved workflow is ``examples.saved('table-tools')``, made from this."""

from __future__ import annotations

from ...lang import Tool, mod, wf
from .. import Example
from . import tools as T
from ._expected import EXPECTED

TOOLS = (T.make_range, T.slow_double, T.sometimes_fails, T.make_series, T.sample_people, T.classify_age, T.bucket_score, T.top_n, T.count_by, T.add_computed, T.describe_table, T.split_text, T.word_count, T.to_upper, T.reverse_text, T.build_record, T.empty_table,)
(make_range, slow_double, sometimes_fails, make_series, sample_people, classify_age, bucket_score, top_n, count_by, add_computed, describe_table, split_text, word_count, to_upper, reverse_text, build_record, empty_table,) = (Tool.of(f) for f in TOOLS)


def write(w) -> None:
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


EXAMPLE = Example(
    name='table-tools',
    title='Table tools',
    about=("The app's basic example, table-tools, in the new core's syntax (2026-12-01). Changed spellings: mod.table() is mod.pipe(); identity[mod.rename(...)](...) is the table verb mod.rename(...)(...)."),
    tools=TOOLS,
    write=write,
    expected=EXPECTED.get('table-tools', {}),
)
