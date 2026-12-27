"""A time limit (D83, owner 2026-12-26: "its own process", cloudpickle
added): each limited call is made in a worker process; one past its limit
is stopped, its cell failed saying so, and the rest carry on. The limit
starts with the call, never with the worker's start-up."""

from __future__ import annotations

import os
import threading
import time
from typing import Any

import pandas as pd

from simple_steps_core.canonical import mod as cmod
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf


def session(tool, *mods, rows=(1.0, 2.0, 3.0, 4.0)):
    k = Kernel(tools=[tool])
    w = k.workflow
    w["p"] = pd.DataFrame({"x": list(rows)})
    w["h"] = tool[(mod.map(), *mods)](wf["p"]["x"])
    return k, w


def cells(w, name="h"):
    d = w[name].data
    return [d.cell(r, name) for r in range(len(d.sheet))]


@simple_step_tool
def slow_on_two(x: float) -> float:
    if x == 2.0:
        time.sleep(60)
    if x == 3.0:
        raise ValueError("three")
    return x * 10


def test_a_call_past_its_limit_is_stopped_its_cell_failed_the_rest_carry_on():
    k, w = session(slow_on_two, mod.timeout(seconds=1))
    started = time.perf_counter()
    w.run()
    assert time.perf_counter() - started < 15            # never waits the 60 s out
    c = cells(w)
    assert [x.state for x in c] == ["known", "failed", "failed", "known"]
    assert c[1].why.startswith("TimeoutError: the call ran past its time limit, 1 s; it was stopped")
    assert c[2].why == "ValueError: three"                # an error raised there reads as one here
    assert [c[0].value, c[3].value] == [10.0, 40.0]
    assert w["h"].status == "failed" and "TimeoutError" in w["h"].status.why


def test_the_limit_starts_with_the_call_not_the_worker_start():
    @simple_step_tool
    def quick(x: float) -> float:
        return x + 1
    k, w = session(quick, mod.timeout(seconds=0.25))      # a worker takes longer than this to start
    assert w.run() and w["h"].status == "completed"
    assert w["h"].data.sheet["h"].tolist() == [2.0, 3.0, 4.0, 5.0]


def test_a_tool_written_inside_a_function_is_sent_as_it_is():
    scale = 7.0

    @simple_step_tool
    def times(x: float) -> float:
        return x * scale                                  # a closure: cloudpickle sends it by value
    k, w = session(times, mod.timeout(seconds=30))
    w.run()
    assert w["h"].data.sheet["h"].tolist() == [7.0, 14.0, 21.0, 28.0]


def test_a_retry_tries_an_overrun_call_again(tmp_path):
    mark = str(tmp_path / "once")

    @simple_step_tool
    def first_slow(x: float) -> float:
        if not os.path.exists(mark):
            open(mark, "w").close()
            time.sleep(60)
        return x
    k, w = session(first_slow, mod.retry(times=1), mod.timeout(seconds=1), rows=(5.0,))
    w.run()
    assert w["h"].status == "completed" and w["h"].data.sheet["h"].tolist() == [5.0]


def test_a_default_stands_in_for_an_overrun_call():
    k, w = session(slow_on_two, mod.try_except(default=0.0), mod.timeout(seconds=1), rows=(2.0, 4.0))
    w.run()
    c = cells(w)
    assert [x.value for x in c] == [0.0, 40.0]
    assert c[0].state == "known" and "the default, after: TimeoutError" in c[0].why


def test_an_overrun_cell_is_called_again_when_asked_the_rest_reused(tmp_path):
    log = tmp_path / "calls"

    @simple_step_tool
    def logged(x: float) -> float:
        with open(log, "a") as f:
            f.write(f"{x}\n")
        if x == 2.0 and not (tmp_path / "fast").exists():
            time.sleep(60)
        return x
    k, w = session(logged, mod.timeout(seconds=1), rows=(1.0, 2.0))
    w.run()
    assert w["h"].status == "failed"
    (tmp_path / "fast").touch()
    log.write_text("")
    w.run(only="failed")                                  # D77: a failed cell is tried again when asked
    assert w["h"].status == "completed" and log.read_text() == "2.0\n"


def test_the_worker_is_ended_with_the_run():
    @simple_step_tool
    def pid(x: float) -> float:
        return float(os.getpid())
    k, w = session(pid, mod.timeout(seconds=30), rows=(1.0,))
    w.run()
    child = int(w["h"].data.sheet["h"][0])
    assert child != os.getpid()
    try:
        os.kill(child, 0)
        alive = True
    except ProcessLookupError:
        alive = False
    assert not alive


def test_a_worker_that_dies_fails_that_cell_and_the_next_gets_a_new_one():
    @simple_step_tool
    def dies_on_one(x: float) -> float:
        if x == 1.0:
            os._exit(3)
        return x
    k, w = session(dies_on_one, mod.timeout(seconds=30), rows=(1.0, 2.0))
    w.run()
    c = cells(w)
    assert c[0].state == "failed" and "worker process ended during the call (exit code 3)" in c[0].why
    assert c[1].state == "known" and c[1].value == 2.0


def test_a_value_that_cant_come_back_fails_its_cell_saying_what():
    @simple_step_tool
    def gives_a_lock(x: float) -> Any:
        return threading.Lock()
    k, w = session(gives_a_lock, mod.timeout(seconds=30), rows=(1.0,))
    w.run()
    c = cells(w)[0]
    assert c.state == "failed" and "its value, lock, can't be sent back" in c.why


def test_the_steps_limit_blocks_the_calls_after_it():
    @simple_step_tool
    def half(x: float) -> float:
        time.sleep(0.6)
        return x
    k = Kernel(tools=[half])
    w = k.workflow
    w["p"] = pd.DataFrame({"x": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]})
    w["h"] = half[mod.map(), cmod.run.time_limit(seconds=1.5, per="step")](wf["p"]["x"])
    w.run()
    states = [(c.state, c.why or "") for c in cells(w)]
    assert states[0] == ("known", "")
    assert any(s == "failed" and "the step ran past its time limit, 1.5 s, during this call" in why
               for s, why in states) or any(s == "blocked" for s, _ in states)
    assert states[-1] == ("blocked", "the step ran past its time limit, 1.5 s (D83)")


def test_minutes_is_sixty_seconds():
    @simple_step_tool
    def quick(x: float) -> float:
        return x
    k, w = session(quick, cmod.run.time_limit(minutes=0.5, per="call"), rows=(1.0,))
    assert w.run() and w["h"].status == "completed"
