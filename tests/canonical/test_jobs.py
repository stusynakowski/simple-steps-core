"""Phase 7, runs in the background (owner, 2026-12-23): ``w.run(wait=False)``
and ``Run {wait: false}`` give a job at once; its events are pushed to
``k.subscribe``'s listeners; cancel stops between calls and keeps the cells
done; an edit lands while a tool is called and leaves the step stale; one
run at a time per kernel. Each tool here waits on a gate the test opens, so
every interleaving is the test's, never the clock's."""

from __future__ import annotations

import json
import threading

import pandas as pd
import pytest

from simple_steps_core.canonical.messages import (CellsFilled, JobEnded, JobStarted, StatusChanged,
                                                  to_json)
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf

WAIT = 10                                               # seconds: a hang fails, never blocks the suite


class Gate:
    """A tool's calls, each held until the test lets it through."""

    def __init__(self) -> None:
        self.calls: list[float] = []
        self.entered = threading.Semaphore(0)
        self.go = threading.Semaphore(0)
        self.lock = threading.Lock()
        self.inside = 0
        self.most = 0

    def through(self, n: int = 1) -> None:
        for _ in range(n):
            self.go.release()

    def open(self) -> None:
        self.through(10_000)

    def reached(self) -> None:
        assert self.entered.acquire(timeout=WAIT), "the tool was never called"


def session(rows=(1.0, 2.0, 3.0, 4.0)):
    gate = Gate()

    @simple_step_tool
    def held(x: float) -> float:
        with gate.lock:
            gate.inside += 1
            gate.most = max(gate.most, gate.inside)
        gate.calls.append(x)
        gate.entered.release()
        assert gate.go.acquire(timeout=WAIT)
        with gate.lock:
            gate.inside -= 1
        return x * 10

    k = Kernel(tools=[held])
    w = k.workflow
    w["p"] = pd.DataFrame({"x": list(rows)})
    w["h"] = held[mod.map()](wf["p"]["x"])
    return k, w, gate


def test_a_run_in_the_background_gives_a_job_at_once_and_its_result_on_wait():
    k, w, gate = session()
    job = w.run(wait=False)
    assert job.id == "j1" and job.state in ("queued", "running")
    gate.open()
    ran = job.wait(WAIT)
    assert job.state == "done" and job.done and str(ran["h"]) == "completed"
    assert w["h"].data.sheet["h"].tolist() == [10.0, 20.0, 30.0, 40.0]


def test_its_events_are_pushed_in_order():
    k, w, gate = session()
    seen = []
    k.subscribe(seen.append)
    gate.open()
    w.run(wait=False).wait(WAIT)
    kinds = [type(e) for e in seen]
    assert kinds[0] is JobStarted and kinds[-1] is JobEnded
    filled = [e for e in seen if isinstance(e, CellsFilled)]
    assert filled[-1].done == filled[-1].total == 4 and filled[-1].step == w["h"].identity
    landed = [e for e in seen if isinstance(e, StatusChanged)]
    assert [e.step for e in landed] == [w["h"].identity] and landed[0].status.word == "completed"
    assert seen[-1].cancelled is False and [s.word for s in seen[-1].statuses] == ["completed", "completed"]


def test_events_as_json_are_strict_json():
    k, w, gate = session()
    seen = []
    k.subscribe(seen.append, json=True)
    gate.open()
    w.run(wait=False).wait(WAIT)
    assert [e["type"] for e in (seen[0], seen[-1])] == ["JobStarted", "JobEnded"]
    json.dumps(seen, allow_nan=False)


def test_unsubscribed_hears_nothing():
    k, w, gate = session()
    seen = []
    stop = k.subscribe(seen.append)
    stop()
    gate.open()
    w.run(wait=False).wait(WAIT)
    assert seen == []


def test_cancel_keeps_the_cells_done_and_running_again_calls_only_the_rest():
    k, w, gate = session()
    job = w.run(wait=False)
    gate.reached()
    gate.through(1)                                     # row 0 done
    gate.reached()                                      # row 1 being called
    assert job.cancel()
    gate.through(1)                                     # row 1 ends; no row 2
    job.wait(WAIT)
    assert job.state == "cancelled"
    st = w["h"].status
    assert st == "stale" and st.why.startswith("the last run was cancelled, 2 of 4 cells not reached")
    assert w["h"].data.sheet["h"].tolist()[:2] == [10.0, 20.0]
    gate.calls.clear()
    gate.open()
    assert w["h"].run() == "completed" and gate.calls == [3.0, 4.0]


def test_an_edit_lands_while_a_tool_is_called_and_the_step_ends_stale():
    k, w, gate = session()
    job = w.run(wait=False)
    gate.reached()                                      # the worker is inside the tool, lock let go
    w["p"][3]["x"] = 9.0                                # never waits for the run
    assert w["p"].data.sheet["x"].tolist() == [1.0, 2.0, 3.0, 9.0]
    gate.open()
    job.wait(WAIT)
    st = w["h"].status
    assert st == "stale" and "p" in st.why
    assert w["h"].data.sheet["h"].tolist() == [10.0, 20.0, 30.0, 40.0]     # what it read: the old 4.0
    gate.calls.clear()
    assert w["h"].run() == "completed" and gate.calls == [9.0]              # only the edited cell


def test_the_app_reads_while_cells_fill():
    k, w, gate = session()
    job = w.run(wait=False)
    gate.reached()
    snap = k.handle({"type": "Snapshot"})
    assert snap["type"] == "SnapshotOf"
    sheet = k.handle({"type": "GetSheet", "step": w["p"].identity})
    assert sheet["rows"] == [[1.0], [2.0], [3.0], [4.0]]
    gate.open()
    job.wait(WAIT)


def test_a_step_renamed_while_it_runs_lands_under_its_new_name():
    k, w, gate = session()
    job = w["h"].run(wait=False)
    gate.reached()
    w.rename("h", "tens")
    gate.open()
    job.wait(WAIT)
    assert w["tens"].status == "completed" and w["tens"].data.sheet["tens"].tolist()[0] == 10.0


def test_a_step_removed_while_it_runs_lands_nothing():
    k, w, gate = session()
    job = w["h"].run(wait=False)
    gate.reached()
    w.remove("h")
    gate.open()
    job.wait(WAIT)
    assert w.steps == ("p",) and job.state == "done"


def test_a_job_for_a_step_removed_before_it_started_ends_saying_why():
    k, w, gate = session()
    first = w.run(wait=False)
    gate.reached()                                      # the worker is busy: the next job waits
    second = w["h"].run(wait=False)
    assert second.state == "queued" and k.jobs == (first, second)
    w.remove("h", force=True)
    gate.open()
    first.wait(WAIT)
    with pytest.raises(KeyError, match="removed before its job started"):
        second.wait(WAIT)


def test_one_run_at_a_time_a_foreground_run_waits_for_the_job():
    k, w, gate = session()
    job = w.run(wait=False)
    gate.reached()
    done = []
    other = threading.Thread(target=lambda: done.append(w["h"].run()))
    other.start()
    gate.open()
    other.join(WAIT)
    job.wait(WAIT)
    assert gate.most == 1 and done == ["completed"]
    assert gate.calls == [1.0, 2.0, 3.0, 4.0]           # the second run reused every cell


def test_cancel_with_no_job_stops_the_run_and_every_job_waiting():
    k, w, gate = session()
    first = w.run(wait=False)
    gate.reached()
    second = w.run(wait=False)
    assert k.cancel()
    gate.open()
    first.wait(WAIT)
    second.wait(WAIT)
    assert (first.state, second.state) == ("cancelled", "cancelled") and k.jobs == ()


def test_cancel_stops_a_foreground_run_from_another_thread():
    k, w, gate = session()
    out = []
    runner = threading.Thread(target=lambda: out.append(w["h"].run()))
    runner.start()
    gate.reached()
    assert k.cancel()
    gate.open()
    runner.join(WAIT)
    assert out[0] == "stale" and gate.calls == [1.0]


def test_restart_cancels_the_run_first():
    k, w, gate = session()
    job = w.run(wait=False)
    gate.reached()
    gate.open()
    k.restart()
    job.wait(WAIT)
    assert w["h"].status == "staged"


def test_a_listener_that_raises_never_stops_the_run():
    k, w, gate = session()

    def broken(event):
        raise RuntimeError("listener bug")
    k.subscribe(broken)
    gate.open()
    with pytest.warns(UserWarning, match="listener of k.subscribe raised RuntimeError"):
        job = w.run(wait=False)
        job.wait(WAIT)
    assert job.state == "done" and w["h"].status == "completed"


def test_progress_says_the_step_and_its_calls():
    k, w, gate = session()
    job = w.run(wait=False)
    gate.reached()
    gate.through(1)
    gate.reached()
    assert job.progress == ("h", 1, 4) and "1 of 4 calls of h" in repr(job)
    gate.open()
    job.wait(WAIT)


# ── through k.handle ────────────────────────────────────────────────────────

def test_run_wait_false_is_queued_and_cancel_by_message():
    k, w, gate = session()
    seen = []
    k.subscribe(seen.append, json=True)
    reply = k.handle({"type": "Run", "wait": False})
    assert reply == {"type": "Queued", "job": "j1", "version": w.version}
    gate.reached()
    done = k.handle({"type": "Cancel", "job": "j1"})
    assert done["type"] == "Done"
    gate.open()
    k.jobs and k.jobs[0].wait(WAIT)
    for _ in range(100):                                # JobEnded is pushed after the job ends
        if seen and seen[-1]["type"] == "JobEnded":
            break
        threading.Event().wait(0.05)
    assert seen[-1]["type"] == "JobEnded" and seen[-1]["cancelled"] is True


def test_cancelling_a_job_that_isnt_there_is_refused():
    k, w, gate = session()
    reply = k.handle({"type": "Cancel", "job": "j9"})
    assert reply["type"] == "Refused" and "no job 'j9'" in reply["problems"][0]["message"]


def test_run_one_step_in_the_background_by_message():
    k, w, gate = session()
    gate.open()
    reply = k.handle({"type": "Run", "target": w["h"].identity, "wait": False})
    assert reply["type"] == "Queued"
    k.jobs and k.jobs[0].wait(WAIT)
    assert w["h"].status == "completed"


def test_the_events_fit_the_schema():
    jsonschema = pytest.importorskip("jsonschema")
    from simple_steps_core.messages import schema
    s = schema()
    events = jsonschema.Draft202012Validator({**s, "oneOf": s["events"]})
    k, w, gate = session()
    seen = []
    k.subscribe(seen.append, json=True)
    gate.open()
    w.run(wait=False).wait(WAIT)
    for e in seen:
        events.validate(e)
    assert to_json(JobStarted("j1"))["type"] == "JobStarted"
