"""Lazy runs (D58, with D51 and D60; for 2.0.0a1, D69): nothing runs until
asked, and then only what changed. A call is made only for a unit that is
new or whose arguments changed; every other cell keeps its value. A failed
or caught call is always made again; a changed tool, modifier, literal or
resource setting starts the step's memory fresh."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_resource, simple_step_tool, wf

CALLS: list = []


@simple_step_tool
def double(n: int) -> int:
    CALLS.append(n)
    return n * 2


@simple_step_tool
def times(n: int, k: int = 2) -> int:
    CALLS.append(n)
    return n * k


@simple_step_tool
def flaky(n: int) -> int:
    CALLS.append(n)
    if n == 2:
        raise ValueError("twos fail")
    return n


@pytest.fixture(autouse=True)
def _clear():
    CALLS.clear()


def session(**steps):
    k = Kernel(tools=[double, times, flaky])
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1, 2, 3]})
    for name, value in steps.items():
        w[name] = value
    w.run()
    CALLS.clear()
    return k, w


def test_nothing_runs_until_asked():
    k, w = session(d=double[mod.map()](wf["p"]))
    w.edit("p", lambda t: t.set_value(0, "n", 10))
    assert CALLS == [] and w["d"].status == "stale"


def test_appending_a_row_calls_the_tool_once():
    k, w = session(d=double[mod.map()](wf["p"]))
    w.edit("p", lambda t: t.insert_rows(3, pd.DataFrame({"n": [4]})))
    w.run()
    assert CALLS == [4] and w["d"].data.sheet["d"].tolist() == [2, 4, 6, 8]


def test_editing_a_cell_calls_the_tool_for_that_cell_only():
    k, w = session(d=double[mod.map()](wf["p"]))
    w.edit("p", lambda t: t.set_value(1, "n", 20))
    w.run()
    assert CALLS == [20] and w["d"].data.sheet["d"].tolist() == [2, 40, 6]


def test_a_row_inserted_above_a_picked_cell_changes_nothing_it_reads():
    k, w = session(one=double[mod.map()](wf["p"][1]["n"]))         # D51: it stays with its cell
    w.edit("p", lambda t: t.insert_rows(0, pd.DataFrame({"n": [0]})))
    w.run()
    assert CALLS == [] and w["one"].data.sheet.values.ravel().tolist() == [4]


def test_the_last_row_is_the_last_row_now():
    k, w = session(last=double[mod.map()](wf["p"][-1]["n"]))      # D60
    w.edit("p", lambda t: t.insert_rows(3, pd.DataFrame({"n": [4]})))
    w.run()
    assert CALLS == [4] and w["last"].data.sheet.values.ravel().tolist() == [8]


def test_a_failed_call_is_made_again():
    k, w = session(f=flaky[mod.map()](wf["p"]))
    w.edit("p", lambda t: t.set_value(0, "n", 5))
    w.run()
    assert sorted(CALLS) == [2, 5]                                   # 2 failed: tried again
    k, w = session(f=flaky[mod.map(), mod.try_except()](wf["p"]))
    w.edit("p", lambda t: t.set_value(0, "n", 5))
    w.run()
    assert sorted(CALLS) == [2, 5]                                   # caught: tried again too


def test_a_changed_literal_or_modifier_starts_fresh():
    k, w = session(t=times[mod.map()](wf["p"], k=3))
    w["t"] = times[mod.map()](wf["p"], k=4)
    w.run()
    assert CALLS == [1, 2, 3] and w["t"].data.sheet["t"].tolist() == [4, 8, 12]
    CALLS.clear()
    w["t"] = times[mod.map(), mod.name("x")](wf["p"], k=4)
    w.run()
    assert CALLS == [1, 2, 3]


def test_a_changed_tool_starts_fresh():
    """The same tool name with other code is other work: its memo isn't reused."""
    from simple_steps_core.lang import Tool

    def make(factor):
        def double(n: int) -> int:
            return n * factor if factor == 3 else n + n
        return Tool.of(double)

    k, w = session()
    specs = []
    for factor in (2, 3):
        tool = make(factor)
        k2 = Kernel(tools=[tool])
        k2.workflow["p"] = pd.DataFrame({"n": [1]})
        k2.workflow["d"] = tool[mod.map()](wf["p"])
        specs.append(k._memo_spec(k2._resolved(k2._step("d"))[0]))
    assert specs[0][1:] == specs[1][1:]                         # the same modifiers, literals
    assert specs[0][0][0] == specs[1][0][0]                     # the same source: closures …
    assert specs[0][0] != specs[1][0]                           # … told apart by the function


@simple_step_resource
class Scale:
    def __init__(self, factor: int = 2):
        self.factor = factor

    @simple_step_tool
    def apply(self, n: int) -> int:
        CALLS.append(n)
        return n * self.factor


def test_a_changed_resource_setting_starts_fresh():
    k = Kernel(tools=[double], resources=[Scale])
    w = k.workflow
    w.define("s", "Scale", factor=2)
    w["p"] = pd.DataFrame({"n": [1, 2, 3]})
    from simple_steps_core.lang import res
    w["q"] = res["s"].apply[mod.map()](wf["p"])
    w.run()
    CALLS.clear()
    w.define("s", "Scale", factor=10)
    w.run()
    assert CALLS == [1, 2, 3] and w["q"].data.sheet["q"].tolist() == [10, 20, 30]


def test_a_value_that_can_t_be_compared_is_always_called():
    from simple_steps_core.canonical.run import _memo_key
    assert _memo_key({"n": 3}) == _memo_key({"n": 3}) != _memo_key({"n": 3.0})
    assert _memo_key({"x": object()}) is None


def test_a_refresh_calls_the_tool_again():
    k, w = session(d=double[mod.map()](wf["p"]))
    w["d"].refresh()
    assert CALLS == [1, 2, 3]


def test_a_file_changed_on_disk_is_read_again(tmp_path):
    import os

    from simple_steps_core.lang import load_table
    f = tmp_path / "x.csv"
    pd.DataFrame({"a": [1]}).to_csv(f, index=False)
    k = Kernel()
    k.workflow["p"] = load_table(str(f))
    k.workflow.run()
    pd.DataFrame({"a": [1, 2]}).to_csv(f, index=False)
    os.utime(f, ns=(os.stat(f).st_atime_ns, os.stat(f).st_mtime_ns + 1_000_000))
    k.workflow.run()
    assert k.workflow["p"].data.sheet["a"].tolist() == [1, 2]


def test_a_run_s_calls_are_in_its_ledger_and_survive_a_save(tmp_path):
    k, w = session(d=double[mod.map()](wf["p"]))
    w.edit("p", lambda t: t.insert_rows(3, pd.DataFrame({"n": [4]})))
    w.run()
    assert w["d"].data.ledger.runs["calls"].tolist() == [3, 1]
    k.save(tmp_path)
    back = Kernel.load(tmp_path, tools=[double, times, flaky]).workflow
    assert back["d"].data.ledger.runs["calls"].tolist() == [3, 1]


def test_a_loaded_run_keeps_its_order_and_its_time(tmp_path):
    """Found 2026-12-21: a loaded record took its time as its serial and its
    serial as its time (the loader passed them by position)."""
    k, w = session(d=double[mod.map()](wf["p"]))
    k.save(tmp_path)
    back = Kernel.load(tmp_path, tools=[double, times, flaky])
    for r in back.store.all():
        assert isinstance(r.serial, int) and (r.took is None or isinstance(r.took, float))
