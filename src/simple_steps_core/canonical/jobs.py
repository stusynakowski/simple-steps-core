"""Runs in the background (phase 7; system/kernel/run.md; owner, 2026-12-23):
a **job** is one request to run, queued; one **worker** thread per kernel
runs them one at a time (RN1), each under the kernel's one-run slot, so a
run started in the foreground waits for it and the other way round. While a
tool is called the kernel's lock is let go: edits land (RN4) and the app
reads as cells fill. Each job's events are pushed to the kernel's listeners
(``k.subscribe``): ``JobStarted``, ``CellsFilled``, ``StatusChanged``,
``JobEnded``. Cancel stops between calls; the cells done are kept.

Imports nothing of the kernel: it's given one.
"""

from __future__ import annotations

import threading
import time
import warnings
from collections import deque
from collections.abc import Callable
from typing import Any

from .run import Cancel

#: a step's CellsFilled at most this often (seconds), and always its last
EVERY = 0.1
#: the worker leaves after this long with nothing to do (started again when needed)
IDLE = 5.0


class Job:
    """One request to run in the background: ``w.run(wait=False)``,
    ``w["f"].run(wait=False)``, ``Run {wait: false}``. Its ``state``
    (queued, running, done, cancelled), ``progress`` (the step running, its
    calls done and total), ``cancel()``, ``wait()``."""

    def __init__(self, jobs: "Jobs", id: str, step: str | None, work: Callable[[], Any]) -> None:
        self._jobs, self.id, self.step, self._work = jobs, id, step, work
        self.state = "queued"
        self.progress: tuple[str, int, int] | None = None
        self.result: Any = None                       # what the run gave (a status, view.Ran)
        self.error: BaseException | None = None       # why it couldn't run at all
        self._cancel = Cancel()
        self._ended = threading.Event()

    def cancel(self) -> bool:
        """Stop it between calls; one still waiting never starts. Whether it
        was stopped (False when it had ended)."""
        return self._jobs.cancel(self.id)

    def wait(self, timeout: float | None = None) -> Any:
        """Until it ends (or *timeout* seconds): what the run gave, as the
        same call with ``wait=True`` gives it. Raises what stopped it
        running at all."""
        if not self._ended.wait(timeout):
            raise TimeoutError(f"job {self.id} is still {self.state} after {timeout} s")
        if self.error is not None:
            raise self.error
        return self.result

    @property
    def done(self) -> bool:
        return self._ended.is_set()

    def __repr__(self) -> str:
        p = f", {self.progress[1]} of {self.progress[2]} calls of {self.progress[0]}" if self.progress else ""
        return f"job {self.id}: {self.state}{p}"


class Jobs:
    """A kernel's queue, worker and listeners."""

    def __init__(self, kernel: Any) -> None:
        self._k = kernel
        self._queue: deque[Job] = deque()
        self._lock = threading.Condition()            # the queue's own: never the kernel's
        self._thread: threading.Thread | None = None
        self._current: Job | None = None
        self._serial = 0
        self._listeners: list[tuple[Callable[[Any], None], bool]] = []
        self._local = threading.local()               # the job this thread runs, its last report

    # ── asking ──────────────────────────────────────────────────────────────
    def submit(self, work: Callable[[], Any], step: str | None) -> Job:
        """*work* (the run as ``wait=True`` does it) queued as a job."""
        with self._lock:
            self._serial += 1
            job = Job(self, f"j{self._serial}", step, work)
            self._queue.append(job)
            if self._thread is None:
                self._thread = threading.Thread(target=self._loop, name="simple-steps-worker", daemon=True)
                self._thread.start()
            self._lock.notify_all()
        return job

    def open(self) -> tuple[Job, ...]:
        with self._lock:
            return tuple(([self._current] if self._current is not None else []) + list(self._queue))

    def cancel(self, job: str | None) -> bool:
        """Job *job*, or (None) the run going and every job waiting."""
        with self._lock:
            waiting = [j for j in self._queue if job is None or j.id == job]
            current = self._current if self._current is not None and job in (None, self._current.id) else None
            if job is not None and not waiting and current is None:
                raise KeyError(f"no job {job!r} running or waiting")
            for j in waiting:
                self._queue.remove(j)
        for j in waiting:                              # never started: ended, cancelled
            j._cancel.cancel()
            j.state = "cancelled"
            self._ended(j)
        if current is not None:
            current._cancel.cancel()
        running = self._k._running                     # a run in the foreground: its cancel
        if job is None and running is not None and current is None:
            running.cancel()
            return True
        return bool(waiting) or current is not None

    def subscribe(self, listener: Callable[[Any], None], as_json: bool) -> Callable[[], None]:
        if not callable(listener):
            raise TypeError(f"subscribe takes a function of one event, not {listener!r}")
        entry = (listener, as_json)
        self._listeners.append(entry)

        def unsubscribe() -> None:
            if entry in self._listeners:
                self._listeners.remove(entry)
        return unsubscribe

    # ── the worker ──────────────────────────────────────────────────────────
    def _loop(self) -> None:
        while True:
            with self._lock:
                if not self._queue:
                    self._lock.wait(IDLE)
                if not self._queue:                    # idle: the thread leaves
                    self._thread = None
                    return
                job = self._current = self._queue.popleft()
            try:
                self._run(job)
            finally:
                with self._lock:
                    self._current = None

    def _run(self, job: Job) -> None:
        from .messages import JobStarted
        job.state = "running"
        self._local.job, self._local.sent = job, {}
        self._tell(JobStarted(job.id, job.step))
        try:
            with self._k._one_run(job._cancel):
                job.result = job._work()
        except Exception as e:                         # couldn't run at all (a step gone, say)
            job.error = e
        finally:
            self._local.job = None
        job.state = "cancelled" if job._cancel.cancelled else "done"
        self._ended(job)

    def _ended(self, job: Job) -> None:
        from .messages import JobEnded
        with self._k._lock:
            every = self._statuses()
        problems = () if job.error is None else ({"condition": "JB1", "message": str(job.error),
                                                 "fix": None},)
        job._ended.set()
        self._tell(JobEnded(job.id, job.state == "cancelled", every, problems))

    # ── what the kernel tells it, from inside a run ─────────────────────────
    def listening(self, identity: str) -> Callable[[Any], None] | None:
        """The runner's ``on_event`` for step *identity*, when this thread
        runs a job: each call's progress, as ``CellsFilled``."""
        job = getattr(self._local, "job", None)
        if job is None:
            return None
        from .messages import CellsFilled
        sent = self._local.sent

        def on_event(event: Any) -> None:
            if event.kind != "call":
                return
            job.progress = (self._k._name_of(identity), event.call, event.calls)
            now = time.monotonic()
            if event.call == event.calls or now - sent.get(identity, 0.0) >= EVERY:
                sent[identity] = now
                self._tell(CellsFilled(job.id, identity, event.call, event.calls))
        return on_event

    def landed(self, identity: str) -> None:
        """Step *identity* landed in this thread's job: ``StatusChanged``.
        Called under the kernel's lock."""
        job = getattr(self._local, "job", None)
        if job is None or not self._listeners:
            return
        from .handle import _status
        from .messages import StatusChanged
        name = self._k._name_of(identity)
        if name is None:
            return
        self._tell(StatusChanged(job.id, identity, _status(self._k, name), self._statuses()))

    def _statuses(self) -> tuple:
        from .handle import _status
        return tuple(_status(self._k, n) for n in self._k.workflow.steps)

    def _tell(self, event: Any) -> None:
        from .messages import to_json
        for listener, as_json in list(self._listeners):
            try:
                listener(to_json(event) if as_json else event)
            except Exception as e:                     # a listener's fault never stops the run: said
                warnings.warn(f"a listener of k.subscribe raised {type(e).__name__}: {e}", stacklevel=2)
