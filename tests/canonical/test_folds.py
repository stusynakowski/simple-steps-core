"""Folds (D65, D73; for 2.0.0a1, D69): a tool f(acc, row…) called once per
row, in order, acc the value so far, ``initial`` at the first row; one cell,
or one per group with ``by=``. Written ``mod.fold(initial=…, by=…)``, stored
``mod.calls.fold(…)``; ``collapse`` on such a tool, and ``auto``, open as one.
Lazy (D58): appending a row is one call; an edit at row i recomputes from i."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf

CALLS: list = []


@simple_step_tool
def running(acc, n: int) -> int:
    CALLS.append(n)
    return (acc or 0) + n


@simple_step_tool
def picky(acc, n: int) -> int:
    if n == 3:
        raise ValueError("threes are not allowed")
    return (acc or 0) + n


@simple_step_tool
def double(n: int) -> int:
    return n * 2


@pytest.fixture(autouse=True)
def _clear():
    CALLS.clear()


def session(**steps):
    k = Kernel(tools=[running, picky, double])
    w = k.workflow
    w["p"] = pd.DataFrame({"city": ["SF", "NYC", "SF", "LA"], "n": [1, 2, 3, 4]})
    for name, value in steps.items():
        w[name] = value
    w.run()
    return k, w


def test_a_fold_over_every_row_gives_one_cell():
    k, w = session(total=running[mod.fold(initial=0)](wf["p"]))
    assert w["total"].data.sheet["total"].tolist() == [10]
    assert CALLS == [1, 2, 3, 4]                                     # in order, once per row
    assert w["total"].expression.text == ('running[mod.input.nest("n", over="all"), '
                                          'mod.calls.fold(initial=0)](n=wf["p"]["n"])')


def test_a_fold_by_group_gives_one_row_per_group():
    k, w = session(per_city=running[mod.fold(initial=0, by="city")](wf["p"]))
    sheet = w["per_city"].data.sheet
    assert dict(zip(sheet["city"], sheet["per_city"])) == {"SF": 4, "NYC": 2, "LA": 4}


def test_initial_is_the_first_value_so_far():
    k, w = session(total=running[mod.fold(initial=100)](wf["p"]))
    assert w["total"].data.sheet["total"].tolist() == [110]


@pytest.mark.parametrize("text", ['running[mod.collapse(initial=0)](wf["p"])',
                                  'running[mod.auto()](wf["p"])'])
def test_collapse_on_an_accumulator_and_auto_open_as_a_fold_saying_so(text):
    k, w = session(total=text)
    assert "mod.calls.fold(initial=" in w["total"].expression.text
    assert any("fold" in s for s in w["total"].expression.said)
    assert w["total"].data.sheet["total"].tolist() == [10]


def test_collapse_with_initial_on_a_tool_that_isn_t_a_fold_is_refused():
    k, w = session(total='double[mod.collapse(initial=0)](wf["p"])')
    assert w["total"].status == "invalid"
    assert "collapse(initial=…) is a fold" in str(w["total"].status.problems[0])


def test_a_fold_s_first_parameter_is_never_bound():
    k, w = session(total='running[mod.calls.fold(initial=0)](acc=1, n=wf["p"]["n"])')
    assert w["total"].status == "invalid"
    assert "first parameter is acc, bound" in str(w["total"].status.problems[0])


def test_a_failed_call_ends_its_unit_saying_which_row():
    k, w = session(total=picky[mod.fold(initial=0)](wf["p"]))
    c = w["total"].data.cell(0, "total")
    assert c.state == "failed" and c.why == "at row 2: ValueError: threes are not allowed"


def test_lazily_appending_a_row_is_one_call_and_an_edit_recomputes_from_it():
    k, w = session(total=running[mod.fold(initial=0)](wf["p"]))
    CALLS.clear()
    w.edit("p", lambda t: t.insert_rows(4, pd.DataFrame({"city": ["SF"], "n": [5]})))
    w.run()
    assert CALLS == [5] and w["total"].data.sheet["total"].tolist() == [15]
    CALLS.clear()
    w.edit("p", lambda t: t.set_value(2, "n", 30))
    w.run()
    assert CALLS == [30, 4, 5] and w["total"].data.sheet["total"].tolist() == [42]
