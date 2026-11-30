"""A step declared on an input that hasn't run (owner, 2026-12-01: "bind by
name, re-check later"): each required parameter binds to the column of its
name, said; the kernel keeps the shorthand and opens it again once the
input's columns are known, so a missing column (R5) or a clash (R6) shows as
a problem then. Never silent before the run."""

from __future__ import annotations

import pandas as pd

from simple_steps_core.canonical import Tool, mod, to_text, wf
from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.canonical.surface import open_
from simple_steps_core.canonical.types import Rows, Schema


def numbers(n: int = 3) -> pd.DataFrame:
    return pd.DataFrame({"n": list(range(n))})


def other() -> pd.DataFrame:
    return pd.DataFrame({"m": [1], "step": [2]})


def double(n: int, step: int = 1) -> int:
    return n * 2 * step


def test_bound_by_name_and_said_when_the_columns_arent_known():
    unknown = {"p": Schema((), Rows(0, None), columns_known=False)}
    o = open_(Tool.of(double)[mod.map()](wf["p"]), unknown, "s")
    assert to_text(o.expression).endswith('(n=wf["p"]["n"])') and o.provisional
    assert any("hasn't run" in s and "'n'" in s for s in o.said)


def test_a_workflow_declared_whole_then_run():
    k = Kernel(tools=[numbers, double])
    k["p"] = "numbers[mod.source()]()"
    k["d"] = 'double[mod.map()](wf["p"])'
    assert k.state("d").state == "staged"
    k.run("d")
    assert k.table("d").frame()["d"].tolist() == [0, 2, 4]


def test_once_known_a_missing_column_or_a_clash_is_a_problem():
    k = Kernel(tools=[other, double])
    k["p"] = "other[mod.source()]()"
    k["d"] = 'double[mod.map()](wf["p"])'               # p will have no 'n', and a 'step' column
    k.run("p")
    assert {p.condition for p in k.state("d").problems} == {"R5", "R6"}
    assert k.state("d").state == "invalid"


def test_table_verbs_on_an_input_that_hasn_t_run_are_checked_when_it_runs():
    k = Kernel(tools=[numbers])
    k["p"] = "numbers[mod.source()]()"
    k["r"] = 'mod.rename(columns={"n": "m"})(wf["p"])'
    k["bad"] = 'mod.rename(columns={"nope": "m"})(wf["p"])'
    assert k.state("r").state == k.state("bad").state == "staged"
    k.run("r")
    assert list(k.table("r").frame().columns) == ["m"]
    k.run("p")
    assert [p.condition for p in k.state("bad").problems] == ["RP5"]


def test_sort_and_distinct_are_staged_drop_says_why_it_waits():
    k = Kernel(tools=[numbers])
    k["p"] = "numbers[mod.source()]()"
    k["s"] = 'mod.sort(by="n")(wf["p"])'
    k["d"] = 'mod.distinct(columns=["n"])(wf["p"])'
    assert k.state("s").state == k.state("d").state == "staged"
    import pytest
    with pytest.raises(ValueError, match="aren't known until it runs.*run 'p' first"):
        k["x"] = 'mod.drop(columns=["n"])(wf["p"])'
