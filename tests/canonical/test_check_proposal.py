"""Checking a whole proposal (owner, 2026-12-22: the agent's need):
``w.check_proposal(steps, remove)`` and ``CheckProposal``. A step that
exists changes in place; a new one goes after the step listed before it, or
at the end; each is read in that final order; a removal that leaves another
step reading it is said, naming the reader. Nothing is recorded, nothing
runs."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import simple_step_tool
from simple_steps_core.messages import CheckProposal, Snapshot

CALLS: list = []


@simple_step_tool
def double(n: int) -> int:
    CALLS.append(n)
    return n * 2


@pytest.fixture(autouse=True)
def _clear():
    CALLS.clear()


def session():
    k = Kernel(tools=[double])
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1, 2, 3]})
    w["a"] = 'double[mod.map()](wf["p"])'
    w["b"] = 'double[mod.map()](wf["a"])'
    w.run()
    CALLS.clear()
    return k, w


def state(k, w):
    return (w.version, list(w.steps), {n: str(w[n].status) for n in w.steps},
            {n: w[n].expression.written for n in w.steps}, len(k.workflow._log))


def test_new_steps_read_each_other_in_their_final_order():
    k, w = session()
    got = w.check_proposal({"c": 'double[mod.map()](wf["b"])', "d": 'double[mod.map()](wf["c"])'})
    assert got.order == ("p", "a", "b", "c", "d")
    assert [str(got.steps[n].status) for n in ("c", "d")] == ["staged", "staged"] and got.ok


def test_a_new_step_goes_after_the_step_listed_before_it():
    k, w = session()
    got = w.check_proposal([("a", 'double[mod.map()](wf["p"])'), ("a2", 'double[mod.map()](wf["a"])')])
    assert got.order == ("p", "a", "a2", "b")


def test_nothing_is_kept_and_nothing_runs():
    k, w = session()
    before = state(k, w)
    w.check_proposal({"a": 'double[mod.map()](wf["p"])', "c": 'double[mod.map()](wf["b"])'}, remove=["b"])
    assert state(k, w) == before and CALLS == []
    k2, w2 = session()                                                # untouched, for comparison
    assert str(w["a"].undo()) == str(w2["a"].undo())                  # its own undo chain as it was
    w.undo(), w2.undo()                                               # the workflow's, as it was
    assert list(w.steps) == list(w2.steps)


def test_a_step_reading_what_isn_t_there_is_invalid_saying_so():
    k, w = session()
    got = w.check_proposal({"c": 'double[mod.map()](wf["nope"])'})
    assert got.steps["c"].status == "invalid" and not got.ok
    assert "no step 'nope'" in str(got.steps["c"].status.problems[0])


def test_removing_a_step_another_still_reads_names_the_reader():
    k, w = session()
    got = w.check_proposal(remove=["a"])
    assert [p.condition for p in got.problems] == ["CP5"]
    assert "removing 'a' leaves 'b' reading it" in got.problems[0].message and not got.ok
    assert w.check_proposal({"b": 'double[mod.map()](wf["p"])'}, remove=["a"]).ok   # b changed too


@pytest.mark.parametrize("steps, remove, condition", [
    ([("c", "double(n=1)"), ("c", "double(n=2)")], [], "CP1"),
    ({"1c": 'double[mod.map()](wf["p"])'}, [], "CP2"),
    ({"b": 'double[mod.map()](wf["p"])'}, ["b"], "CP3"),
    ({}, ["zz"], "CP4"),
])
def test_what_s_wrong_with_the_proposal_itself(steps, remove, condition):
    k, w = session()
    got = w.check_proposal(steps, remove)
    assert [p.condition for p in got.problems] == [condition] and not got.ok


def test_text_that_isn_t_python_is_said_for_its_step():
    k, w = session()
    got = w.check_proposal({"c": 'double[mod.map()](wf["p"]'})
    assert got.steps["c"].status.problems[0].condition == "RT0" and not got.ok


def test_through_k_handle():
    k, w = session()
    before = state(k, w)
    b = w["b"].identity
    got = k.handle(CheckProposal(steps=({"name": "c", "text": 'double[mod.map()](wf["a"])'},), remove=(b,)))
    assert got.order == ("p", "a", "c") and got.ok
    assert got.steps[0]["name"] == "c" and got.steps[0]["id"] is None
    assert got.steps[0]["status"].word == "staged"
    reply = k.handle({"type": "CheckProposal", "steps": [], "remove": [w["a"].identity]})
    assert reply["type"] == "CheckedProposal" and reply["ok"] is False
    assert reply["problems"][0]["condition"] == "CP5"
    assert k.handle({"type": "CheckProposal", "remove": ["s99"]})["type"] == "Refused"
    assert state(k, w) == before and k.handle(Snapshot()).version == before[0]
