"""Re-run only the failed cells (plan.md piece 10, the app's K15; owner,
2026-12-22): ``run(only="failed")`` calls a step's failed cells again,
caught ones too, and keeps every other cell (the memo, D58). Its readers
turn stale, as any change makes them. ``w.run(only="failed")`` does each
step with a failed cell in order, so a blocked reader is fixed in the same
pass; ``Run {target, only: "failed"}`` for the app. A plain ``run()`` on a
failed step stays a no-op: a slow or paid call is tried again only when
asked."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.canonical.messages import Run
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf

CALLS: list = []
FAIL: set = set()


@simple_step_tool
def flaky(n: int) -> int:
    CALLS.append(("flaky", n))
    if n in FAIL:
        raise ValueError("it failed")
    return n * 10


@simple_step_tool
def plus(n: int) -> int:
    CALLS.append(("plus", n))
    return n + 1


@pytest.fixture(autouse=True)
def _clear():
    CALLS.clear()
    FAIL.clear()
    FAIL.add(2)


def session(f=None, reader=False):
    k = Kernel(tools=[flaky, plus])
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1, 2, 3]})
    w["f"] = f if f is not None else flaky[mod.map()](wf["p"])
    if reader:
        w["g"] = plus[mod.map()](wf["f"])
    w.run()
    CALLS.clear()
    FAIL.clear()                                       # what made it fail is fixed
    return k, w


def test_only_the_failed_cell_is_called_again():
    k, w = session()
    assert w["f"].status == "failed"
    assert w["f"].run(only="failed") == "completed"
    assert CALLS == [("flaky", 2)]
    assert list(w["f"].data.sheet["f"]) == [10, 20, 30]


def test_a_plain_run_of_a_failed_step_calls_nothing():
    k, w = session()
    assert w["f"].run() == "failed" and CALLS == []


def test_a_step_with_no_failed_cell_is_left_as_it_is():
    k, w = session()
    w["f"].run(only="failed")
    CALLS.clear()
    assert w["f"].run(only="failed") == "completed" and CALLS == []


def test_a_cell_failing_again_stays_failed():
    k, w = session()
    FAIL.add(2)
    assert w["f"].run(only="failed") == "failed" and CALLS == [("flaky", 2)]


def test_a_caught_cell_is_called_again():
    k, w = session(f=flaky[mod.map(), mod.try_except()](wf["p"]))
    assert w["f"].status == "completed" and w["f"].status.warnings
    w["f"].run(only="failed")
    assert CALLS == [("flaky", 2)] and not w["f"].status.warnings


def test_its_readers_turn_stale_and_then_call_only_what_changed():
    k, w = session(reader=True)
    assert w["g"].status == "failed"                   # its cell from f's row 1 blocked
    w["f"].run(only="failed")
    assert CALLS == [("flaky", 2)] and w["g"].status == "stale"
    CALLS.clear()
    assert w["g"].run() == "completed" and CALLS == [("plus", 20)]


def test_the_workflow_does_each_failed_step_in_order():
    k, w = session(reader=True)
    ran = w.run(only="failed")
    assert CALLS == [("flaky", 2), ("plus", 20)]
    assert ran["f"] == "completed" and ran["g"] == "completed"


def test_a_stale_failed_step_runs_what_it_reads_first():
    k, w = session(reader=True)
    w["p"][2]["n"] = 4                                  # f stale: row 2 changed
    assert w["f"].run(only="failed") == "completed"
    assert sorted(CALLS) == [("flaky", 2), ("flaky", 4)]


def test_undo_shows_the_failed_cell_again():
    k, w = session()
    w["f"].run(only="failed")
    w["f"].undo()
    assert w["f"].status == "failed"


def test_by_message():
    k, w = session(reader=True)
    done = k.handle(Run(w["f"].identity, only="failed"))
    assert CALLS == [("flaky", 2)] and w["f"].status == "completed"
    CALLS.clear()
    k.handle(Run(only="failed"))
    assert CALLS == [("plus", 20)]


def test_only_takes_failed():
    k, w = session()
    with pytest.raises(ValueError, match='"failed"'):
        w["f"].run(only="everything")
    with pytest.raises(ValueError, match='"failed"'):
        w.run(only="stale")
