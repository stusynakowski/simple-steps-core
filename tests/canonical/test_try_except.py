"""D72 (owner, 2026-12-21): ``mod.try_except()`` catches each call's error,
cell-wise: "any error for the unit should just return the error". It opens
as ``mod.run.on_failure(catch=True, per="call")``: the failed cell keeps its
error, the step completes with a warning saying how many were caught.
``try_except(default=…)`` puts a value in its place, as before. And an
argument hiding a column is refused, never warned (D72)."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import simple_step_tool


@simple_step_tool
def boom(n: int) -> int:
    if n == 2:
        raise ValueError("twos are not allowed")
    return n * 10


@simple_step_tool
def label(city: str) -> str:
    return f"city of {city}"


def ran(text: str):
    k = Kernel(tools=[boom, label])
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1, 2, 3], "city": ["SF", "NYC", "LA"]})
    w["q"] = text
    w["q"].run()
    return w["q"]


def test_try_except_opens_as_catch():
    q = ran('boom[mod.map(), mod.try_except()](wf["p"])')
    assert 'mod.run.on_failure(catch=True, per="call")' in q.expression.text


def test_a_caught_error_stays_in_its_cell_and_the_step_completes_warning_how_many():
    q = ran('boom[mod.map(), mod.try_except()](wf["p"])')
    st = q.status
    assert st == "completed"
    assert st.warnings == ("1 of 3 cells failed (caught): ValueError: twos are not allowed",)
    c = q.data.cell(1, "q")
    assert (c.state, c.why) == ("failed", "ValueError: twos are not allowed")
    assert q.data.cell(0, "q").value == 10


def test_uncaught_the_step_fails():
    q = ran('boom[mod.map()](wf["p"])')
    assert q.status == "failed" and q.status.why == "1 of 3 cells failed: ValueError: twos are not allowed"


def test_with_a_default_the_value_takes_the_error_s_place():
    q = ran('boom[mod.map(), mod.try_except(default=0)](wf["p"])')
    assert q.status == "completed" and q.data.sheet["q"].tolist() == [10, 0, 30]
    explicit_none = ran('boom[mod.map(), mod.try_except(default=None)](wf["p"])')
    assert explicit_none.data.cell(1, "q").state == "known"          # None, written: a value


@pytest.mark.parametrize("text,says", [
    ('boom[mod.calls.each_row(), mod.run.on_failure(catch=False, per="call")](n=wf["p"]["n"])',
     "catch= is True"),
    ('boom[mod.calls.each_row(), mod.run.on_failure(catch=True, default=0, per="call")](n=wf["p"]["n"])',
     "catch= keeps a call's error in its cell; default= replaces it"),
    ('boom[mod.calls.each_row(), mod.run.on_failure(catch=True, per="step")](n=wf["p"]["n"])',
     'catch= act on each call'),
])
def test_catch_said_wrong_is_refused_saying_why(text, says):
    q = ran(text)
    assert q.status == "invalid" and any(says in str(p) for p in q.status.problems), q.status


def test_an_argument_hiding_a_column_is_refused_not_warned():
    q = ran('label[mod.map()](wf["p"], city="Paris")')
    assert q.status == "invalid" and "RP2" in str(q.status.problems[0])
