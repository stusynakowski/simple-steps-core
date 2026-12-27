"""A call with a time limit runs in its own process (D83, OM36).

Python can't stop a thread, so a call that may need stopping is made in a
worker process, and a call past its limit is stopped by ending that process:
its cell fails, saying so, and the next call starts a fresh worker. One
worker per run, made at the first limited call and ended with the run.

The tool and its arguments go to the worker with cloudpickle, so a tool
written in a notebook cell or inside a function is sent as it is. What
can't be sent (an open file, a lock) fails that cell, saying what it was.
The worker's own output goes to stderr, so a tool's ``print`` is seen.

Both ends speak length-prefixed pickles over the worker's stdin and stdout;
a thread reads the replies, so waiting with a limit works the same on every
platform.
"""

from __future__ import annotations

import os
import pickle
import queue
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

import cloudpickle

_SIZE = struct.Struct("!Q")
SETTLE = 60          # seconds a worker may take to start, or to read a call, before it's given up


class CantSend(Exception):
    """What a call needs can't be sent to its worker (or its value back)."""


class Overran(Exception):
    """The call ran past its limit and was stopped."""


def _write(stream, payload: bytes) -> None:
    stream.write(_SIZE.pack(len(payload)) + payload)
    stream.flush()


def _read(stream) -> bytes | None:
    head = stream.read(_SIZE.size)
    if len(head) < _SIZE.size:
        return None
    size = _SIZE.unpack(head)[0]
    body = stream.read(size)
    return body if len(body) == size else None


class Worker:
    """One process that makes calls, each within a limit. Held by a run,
    never shared (nothing at module level)."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None
        self._replies: queue.Queue = queue.Queue()

    def _start(self) -> None:
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
        self._proc = subprocess.Popen(
            [sys.executable, "-m", "simple_steps_core.canonical.limited"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
        self._replies = queue.Queue()
        threading.Thread(target=self._listen, args=(self._proc, self._replies),
                         daemon=True, name="simple-steps-limited").start()

    @staticmethod
    def _listen(proc: subprocess.Popen, replies: queue.Queue) -> None:
        while True:
            body = _read(proc.stdout)
            replies.put(body)
            if body is None:
                return

    def call(self, fn: Callable, args: tuple, kwargs: dict, seconds: float) -> Any:
        """``fn(*args, **kwargs)`` in the worker: its value, the error it
        raised (raised here as :class:`Raised`), :class:`Overran` past
        *seconds*, or :class:`CantSend`."""
        try:
            request = cloudpickle.dumps((fn, args, kwargs))
        except Exception as exc:
            raise CantSend(f"{type(exc).__name__}: {exc}") from None
        if self._proc is None or self._proc.poll() is not None:
            self._start()
            self._expect("ready", "start")
        try:
            _write(self._proc.stdin, request)
        except (BrokenPipeError, OSError):
            self.end()
            raise CantSend("the worker process ended before the call was sent") from None
        self._expect("began", "take the call")       # the limit starts with the call, never the start-up
        try:
            body = self._replies.get(timeout=seconds)
        except queue.Empty:
            self.end()
            raise Overran(seconds) from None
        if body is None:
            code = self._proc.wait() if self._proc is not None else None
            self.end()
            raise Raised("WorkerEnded", f"the worker process ended during the call (exit code {code})")
        kind, *rest = pickle.loads(body)
        if kind == "ok":
            return rest[0]
        if kind == "unsent":
            raise CantSend(rest[0])
        raise Raised(*rest)

    def _expect(self, word: str, doing: str) -> None:
        """Wait for the worker to say *word*; anything else first is raised."""
        try:
            body = self._replies.get(timeout=SETTLE)
        except queue.Empty:
            self.end()
            raise CantSend(f"the worker process didn't {doing} in {SETTLE} s") from None
        if body is None:
            self.end()
            raise CantSend(f"the worker process ended before it could {doing}")
        kind, *rest = pickle.loads(body)
        if kind == word:
            return
        if kind == "unsent":
            raise CantSend(rest[0])
        raise Raised(*rest)

    def end(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None:
            return
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        for stream in (proc.stdin, proc.stdout):
            try:
                stream.close()
            except OSError:
                pass


class Raised(Exception):
    """The call raised in the worker: its type's name and its message."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind, self.message = kind, message


def serve() -> None:
    """The worker's side: read a call, make it, send back what it gave."""
    requests = sys.stdin.buffer
    replies = os.fdopen(os.dup(sys.stdout.fileno()), "wb")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())        # a tool's print goes to stderr
    _write(replies, pickle.dumps(("ready",)))
    while True:
        body = _read(requests)
        if body is None:
            return
        try:
            fn, args, kwargs = pickle.loads(body)
        except Exception as exc:
            _write(replies, pickle.dumps(("unsent", f"{type(exc).__name__}: {exc}")))
            continue
        _write(replies, pickle.dumps(("began",)))
        try:
            value = fn(*args, **kwargs)
        except Exception as exc:
            _write(replies, pickle.dumps(("raised", type(exc).__name__, str(exc))))
            continue
        try:
            reply = cloudpickle.dumps(("ok", value))
        except Exception as exc:
            reply = pickle.dumps(("unsent", f"its value, {type(value).__name__}, can't be sent "
                                            f"back: {type(exc).__name__}: {exc}"))
        _write(replies, reply)


if __name__ == "__main__":
    serve()
