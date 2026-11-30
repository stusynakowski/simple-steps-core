"""A step declared on an input that hasn't run (owner, 2026-12-01: "bind by
name, re-check later"): each required parameter binds to the column of its
name, said; the kernel keeps the shorthand and opens it again once the
input's columns are known, so a missing column (R5) or a clash (R6) shows as
a problem then. Never silent before the run."""

from __future__ import annotations

import pandas as pd

from simple_steps_core.canonical import Tool, mod, to_text, wf
from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.canonical.workflow import Workflow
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
    k = Kernel(Workflow(tools=[numbers, double]))
    k.workflow["p"] = "numbers[mod.source()]()"
    k.workflow["d"] = 'double[mod.map()](wf["p"])'
    assert k.state("d").state == "staged"
    k.run("d")
    assert k.table("d").frame()["d"].tolist() == [0, 2, 4]


def test_once_known_a_missing_column_or_a_clash_is_a_problem():
    k = Kernel(Workflow(tools=[other, double]))
    k.workflow["p"] = "other[mod.source()]()"
    k.workflow["d"] = 'double[mod.map()](wf["p"])'               # p will have no 'n', and a 'step' column
    k.run("p")
    assert {p.condition for p in k.state("d").problems} == {"R5", "R6"}
    assert k.state("d").state == "invalid"


def test_table_verbs_on_an_input_that_hasn_t_run_are_checked_when_it_runs():
    k = Kernel(Workflow(tools=[numbers]))
    k.workflow["p"] = "numbers[mod.source()]()"
    k.workflow["r"] = 'mod.rename(columns={"n": "m"})(wf["p"])'
    k.workflow["bad"] = 'mod.rename(columns={"nope": "m"})(wf["p"])'
    assert k.state("r").state == k.state("bad").state == "staged"
    k.run("r")
    assert list(k.table("r").frame().columns) == ["m"]
    k.run("p")
    assert [p.condition for p in k.state("bad").problems] == ["RP5"]


def test_sort_and_distinct_are_staged():
    k = Kernel(Workflow(tools=[numbers]))
    k.workflow["p"] = "numbers[mod.source()]()"
    k.workflow["s"] = 'mod.sort(by="n")(wf["p"])'
    k.workflow["d"] = 'mod.distinct(columns=["n"])(wf["p"])'
    assert k.state("s").state == k.state("d").state == "staged"


# ── D17 (owner, 2026-12-01): drop, and widen with no column, on a step that
# hasn't run: accepted, staged, opened once it runs ─────────────────────────
def records() -> pd.DataFrame:
    return pd.DataFrame({"n": [1, 2], "info": [{"a": 1}, {"a": 2}]})


def test_drop_and_widen_wait_for_their_input_then_open():
    k = Kernel(Workflow(tools=[records]))
    k.workflow["p"] = "records[mod.source()]()"
    k.workflow["d"] = 'mod.drop(columns=["info"])(wf["p"])'
    k.workflow["w"] = 'mod.widen()(wf["p"])'
    for s in ("d", "w"):
        st = k.state(s)
        assert st.state == "staged" and "waits for 'p'" in st.reason, (s, st)
    assert k.text("d") == 'mod.drop(columns=["info"])(wf["p"])'             # what was written
    k.run("d")                                                              # runs p, then opens it
    assert list(k.table("d").frame().columns) == ["n"]
    assert k.text("d").startswith("core.take[")                             # now canonical
    k.run("w")
    assert list(k.table("w").frame().columns) == ["n", "a"]


def test_once_open_a_missing_column_is_a_problem():
    k = Kernel(Workflow(tools=[records]))
    k.workflow["p"] = "records[mod.source()]()"
    k.workflow["d"] = 'mod.drop(columns=["nope"])(wf["p"])'
    k.run("p")
    assert [p.condition for p in k.state("d").problems] == ["TK23"]


def test_saved_before_running_a_waiting_or_provisional_step_keeps_what_was_written(tmp_path):
    k = Kernel(Workflow(tools=[records, double]))
    k.workflow["p"] = "records[mod.source()]()"
    k.workflow["d"] = 'mod.drop(columns=["info"])(wf["p"])'
    k.workflow["x"] = 'double[mod.map()](wf["p"])'                                   # bound by name (D12)
    k.save(tmp_path)
    loaded = Kernel.load(tmp_path, tools=[records, double])
    assert loaded.state("d").state == "staged" and loaded.text("d") == k.text("d")
    loaded.run("d")
    assert list(loaded.table("d").frame().columns) == ["n"]
    loaded.run("p")
    assert {p.condition for p in loaded.state("x").problems} == set()       # p has n: fine
    loaded.workflow["p"] = "records[mod.source()]()"                                 # still checked once known
    assert loaded.state("x").state in ("staged", "stale")
