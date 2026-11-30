"""Spreads: a cell's dict into a tool's keywords, its tuple into its
positions (names.md §2.3: as_keywords, as_positions)."""

from __future__ import annotations

import pandas as pd

from simple_steps_core.canonical import Pick, Tool, from_text, mod, to_text
from simple_steps_core.canonical.run import run
from simple_steps_core.canonical.table import Table


def bmi(weight: float, height: float) -> float:
    return round(weight / height ** 2, 1)


T = Table.of(pd.DataFrame({"info": [{"weight": 70.0, "height": 1.75}, {"weight": 80.0},
                                    {"weight": 1.0, "height": 1.0, "age": 3}, [1, 2]],
                           "pair": [(70.0, 1.75), (80.0, 2.0), (1.0,), "x"]}), id="P")


def spread(word, column, **more):
    e = Tool.of(bmi)[getattr(mod.input, word)("row"), mod.calls.each_row()](
        row=Pick("p", columns=column), **more)
    return run(e, {"p": T}, "s")


def reasons(r):
    o = r.output
    return [o.state(o.cell(i, "s")).reason if o.state(o.cell(i, "s")).state != "known" else None
            for i in range(len(o))]


def test_as_keywords_spreads_a_dict_each_rows_failures_named():
    r = spread("as_keywords", "info")
    assert r.output.frame()["s"].tolist()[0] == 22.9
    why = reasons(r)
    assert "height" in why[1]                                   # a parameter left without a value
    assert "age" in why[2]                                      # a key that isn't a parameter
    assert "not a dict" in why[3]


def test_as_positions_spreads_a_tuple():
    r = spread("as_positions", "pair")
    assert r.output.frame()["s"].tolist()[:2] == [22.9, 20.0]
    assert "not a list or tuple" in reasons(r)[3]


def test_a_key_also_bound_by_name_is_refused_for_that_row():
    r = spread("as_keywords", "info", weight=1.0)
    assert "bound" in reasons(r)[0]


def test_the_text_reads_back_and_the_checks_give_way():
    e = Tool.of(bmi)[mod.input.as_keywords("row"), mod.calls.each_row()](row=Pick("p", columns="info"))
    assert from_text(to_text(e), [bmi]) == e
    assert run(e, {"p": T}, "s").output is not None              # RF3 and R7 give way to the run


def test_a_failure_from_a_spread_says_how_it_was_bound():
    # owner, 2026-12-01 (D19): "it should be explicit how it was inferred"
    why = reasons(spread("as_keywords", "info"))
    assert "row's cell spread into keywords: weight" in why[1]              # height missing
    assert "row's cell spread into keywords: weight, height, age" in why[2]  # age not a parameter
    pos = reasons(spread("as_positions", "pair"))
    assert "row's cell spread into 1 position" in pos[2]                    # (1.0,): height missing
