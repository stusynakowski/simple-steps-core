"""key(…, read=…): how a key holding lists is read (nest.md §A.1)."""

from __future__ import annotations

import pandas as pd

from simple_steps_core.canonical import Key, Pick, Tool, core, from_text, mod, to_text
from simple_steps_core.canonical.run import run
from simple_steps_core.canonical.table import Table

T = Table.of(pd.DataFrame({"tags": [["a", "b"], ["b", "a"], ["a", "b"], ["a"]], "x": [1.0, 2.0, 3.0, 4.0]}),
             id="P")


def total(xs: list[float]) -> float:
    return float(sum(xs))


def grouped(read=None):
    by = Pick("p", columns="tags")
    e = Tool.of(total)[mod.input.nest("xs", over="group"),
                       mod.calls.each_group(by=Key(by, read) if read else by)](xs=Pick("p", columns="x"))
    return run(e, {"p": T}, "s")


def test_with_no_reading_a_key_of_lists_is_refused_naming_the_readings():
    r = grouped()
    assert r.output is None and r.problems[0].condition == "NS6" and "each" in str(r.problems[0])


def test_the_three_readings_as_nest_md_runs_them():
    assert grouped("each").output.frame().to_dict("list") == {"tags": ["a", "b"], "s": [10.0, 6.0]}
    assert grouped("exact").output.frame()["s"].tolist() == [4.0, 2.0, 4.0]
    assert grouped("set").output.frame().to_dict("list") == {"tags": [["a", "b"], ["a"]], "s": [6.0, 4.0]}


def test_each_puts_a_row_in_several_groups_its_lineage_says_so():
    o = grouped("each").output
    assert len(o.came_from(o.cell(0, "s"))) == 4 and len(o.came_from(o.cell(1, "s"))) == 3


def test_sort_and_distinct_read_a_key_exact_or_set_never_each():
    take = lambda **s: run(core.take[mod.calls.once()](table=Pick("p"), **s), {"p": T}, "s")  # noqa: E731
    assert take(distinct=[Key("tags", "set")]).output.frame()["x"].tolist() == [1.0, 4.0]
    assert take(distinct=[Key("tags", "exact")]).output.frame()["x"].tolist() == [1.0, 2.0, 4.0]
    assert take(sort=[Key("tags", "exact")]).output.frame()["x"].tolist() == [4.0, 1.0, 3.0, 2.0]
    assert take(sort=[Key("tags", "each")]).problems[0].condition == "TK17"
    assert take(distinct=["tags"]).problems[0].condition == "TK20"          # no reading: refused


def test_a_join_on_a_key_read_as_a_set():
    other = Table.of(pd.DataFrame({"tags": [["b", "a"]], "y": [9]}), id="Q")
    e = core.join[mod.calls.once()](left=Pick("p"), right=Pick("q"), on=[Key("tags", "set")],
                                    expect="many_to_one")
    r = run(e, {"p": T, "q": other}, "s")
    assert r.output.frame()["x"].tolist() == [1.0, 2.0, 3.0]
    assert run(core.join[mod.calls.once()](left=Pick("p"), right=Pick("q"), on="tags"),
               {"p": T, "q": other}, "s").problems[0].condition == "JN14"


def test_its_text_reads_back():
    e = Tool.of(total)[mod.input.nest("xs", over="group"),
                       mod.calls.each_group(by=Key(Pick("p", columns="tags"), "each"))](xs=Pick("p", columns="x"))
    text = to_text(e)
    assert 'key(wf["p"]["tags"], read="each")' in text and from_text(text, [total]) == e
