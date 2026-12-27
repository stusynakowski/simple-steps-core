"""What the new core can do for the app now, and what it can't yet: one line
per capability, each run, never read off the docs. ✓ works now; ✗ not yet,
with the piece that brings it (direction.md §0). Printed into each dev tag's
message, so the app knows what a pin gives it.

    .venv/bin/python scripts/capabilities.py
"""

from __future__ import annotations

import os
import tempfile
from typing import Callable

import pandas as pd

import simple_steps_core
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf

CALLS: list[float] = []


@simple_step_tool
def to_f(temp: float) -> float:
    """Celsius to Fahrenheit."""
    CALLS.append(temp)
    if temp > 90:
        raise ValueError("too hot")
    return temp * 9 / 5 + 32


def session():
    """p, three temperatures, one too hot; f, each in Fahrenheit, run."""
    k = Kernel(tools=[to_f])
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [10.0, 95.0, 20.0]})
    w["f"] = to_f[mod.map()](wf["p"]["temp"])
    w["f"].run()
    CALLS.clear()
    return k, w


def edited():
    """The session, then one cell of p changed (the failing one, fixed)."""
    k, w = session()
    w.edit("p", lambda t: t.set_value(1, "temp", 30.0))
    return k, w


ROWS: list[tuple[str, str, Callable[[], bool]]] = []


def can(area: str, what: str):
    def add(fn: Callable[[], bool]) -> Callable[[], bool]:
        ROWS.append((area, what, fn))
        return fn
    return add


# ── the whole API ───────────────────────────────────────────────────────────
@can("api", "the Python API reference.md names (the gate: scripts/reference_probe.py)")
def _():
    import subprocess
    import sys
    out = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "reference_probe.py")],
                         capture_output=True, text=True).stdout
    return " 0 ✗" in out


@can("api", "1.x beside it: `from simple_steps_core import Kernel` is 1.x's (not unchanged since v1.0.3: the app's tests check each pin)")
def _():
    return simple_steps_core.Kernel.__module__ == "simple_steps_core.kernel"


@can("api", "save a session to a folder and load it back, nothing re-run")
def _():
    k, w = session()
    with tempfile.TemporaryDirectory() as d:
        k.save(d)
        back = Kernel.load(d, tools=[to_f])
        return back.workflow["f"].status == "failed" and CALLS == []


# ── reading cell by cell ────────────────────────────────────────────────────
@can("read", "one cell: its value, state, why, and the cells it came from")
def _():
    k, w = session()
    c = w["f"].data.cell(1, "f")
    return (c.state, c.why, c.sources) == ("failed", "ValueError: too hot", ("p[1].temp",))


@can("read", "the cells that aren't simply known, as a table")
def _():
    k, w = session()
    return w["f"].data.ledger.cells[["row", "state"]].values.tolist() == [[1, "failed"]]


@can("read", "which cells downstream use a cell")
def _():
    k, w = session()
    return str(w["p"].data.cell(1, "temp").used_by).startswith("f: rows [1]")


# ── changing cell by cell ───────────────────────────────────────────────────
@can("change", "edit one cell of a data step: w.edit(name, lambda t: t.set_value(row, col, v))")
def _():
    k, w = edited()
    return w["p"].data.sheet["temp"].tolist() == [10.0, 30.0, 20.0]


@can("change", "undo a step's latest change, its last output shown again, nothing re-run")
def _():
    k, w = edited()
    w["f"].run()
    CALLS.clear()
    w["f"].undo()
    return w["f"].status == "stale" and CALLS == []


@can("change", "a cell edit makes the step stale, saying why (the whole step: per cell with lazy runs)")
def _():
    k, w = edited()
    return w["f"].status == "stale" and w["f"].status.why == "input 'p''s data changed"


@can("change", "a cell edit recomputes only the cells that read it (lazy runs: D51, D58)")
def _():
    k, w = edited()
    w["f"].run()
    return CALLS == [30.0]


@can("change", "set one cell of a data step where you see it: w['p'][1]['temp'] = 30.0 (SetCell); a computed one refused")
def _():
    k, w = session()
    w["p"][1]["temp"] = 30.0
    try:
        w["f"][0]["f"] = 1.0
        return False
    except ValueError:
        pass
    return w["p"].data.sheet["temp"].tolist() == [10.0, 30.0, 20.0] and w["f"].status == "stale"


@can("change", "undo the last thing done anywhere, as Ctrl-Z: k.undo() / k.redo(), Undo with no step (D80)")
def _():
    k, w = session()
    w["p"][1]["temp"] = 30.0
    w.run()
    k.undo(), k.undo()                                   # the run, then the cell
    back = w["p"].data.sheet["temp"].tolist() == [10.0, 95.0, 20.0]
    k.redo()
    return back and w["p"].data.sheet["temp"].tolist()[1] == 30.0 and w.steps == ("p", "f")


@can("run", "run in the background, its progress pushed; cancel keeps the cells done (phase 7, D82)")
def _():
    import threading
    gate, inside = threading.Event(), threading.Event()

    @simple_step_tool
    def waits(temp: float) -> float:
        inside.set()
        gate.wait(5)
        return temp

    k = Kernel(tools=[waits])
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [1.0, 2.0, 3.0]})
    w["s"] = waits[mod.map()](wf["p"]["temp"])
    heard = []
    k.subscribe(lambda e: heard.append(type(e).__name__))
    job = w.run(wait=False)
    inside.wait(5)                                      # its first call is being made
    w["p"][2]["temp"] = 9.0                             # an edit never waits for the run
    k.cancel(job.id)
    gate.set()
    job.wait(5)
    left = w["s"].status
    return (job.state == "cancelled" and left == "stale" and heard[0] == "JobStarted"
            and heard[-1] == "JobEnded")


@can("run", "a call past its time limit stopped in its own process, its cell failed, the rest kept (D83)")
def _():
    import time

    @simple_step_tool
    def stuck(temp: float) -> float:
        if temp > 1:
            time.sleep(60)
        return temp

    k = Kernel(tools=[stuck])
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [1.0, 2.0]})
    w["s"] = stuck[mod.map(), mod.timeout(seconds=1)](wf["p"]["temp"])
    started = time.perf_counter()
    w.run()
    d = w["s"].data
    return (time.perf_counter() - started < 20 and d.cell(0, "s").value == 1.0
            and d.cell(1, "s").why.startswith("TimeoutError: the call ran past its time limit"))


# ── what the agent asks (the agent lives in the app; owner, 2026-12-21) ─────
@can("agent", "the tools, each with its summary, doc and parameters: k.catalog.describe()['tools']")
def _():
    k, w = session()
    found = k.catalog.describe()["tools"]["to_f"]
    return (found["summary"] == "Celsius to Fahrenheit." and found["returns"] == "float"
            and found["parameters"] == [{"name": "temp", "type": "float", "required": True}])


@can("agent", "the workflow as written: w.steps, w[n].expression.written, w[n].status and .why")
def _():
    k, w = session()
    return (w.steps == ("p", "f") and w["f"].expression.written == 'to_f[mod.map()](wf["p"]["temp"])'
            and w["f"].status == "failed")


@can("agent", "check one proposed step, nothing recorded: w.check(text), invalid with its problems")
def _():
    k, w = session()
    before = (w.steps, w.version)
    ok = w.check('to_f[mod.map()](wf["p"]["temp"])').status == "staged"
    bad = w.check('to_f[mod.map()](wf["nope"]["temp"])')
    typo = w.check('to_g[mod.map()](wf["p"]["temp"])').status       # D52: invalid, not raised
    return (ok and bad.status == "invalid" and typo == "invalid"
            and "no tool 'to_g'" in str(typo.problems[0]) and (w.steps, w.version) == before)


@can("agent", "check a whole proposal (several steps and removals, in their final order): w.check_proposal, CheckProposal")
def _():
    k, w = session()
    before = (w.steps, w.version)
    got = w.check_proposal({"f2": 'to_f[mod.map()](wf["p"]["temp"])'})
    gone = w.check_proposal(remove=["p"])                       # a step still reads it: said
    return (got.ok and got.order[-1] == "f2" and not gone.ok
            and any(p.condition == "CP5" for p in gone.problems) and (w.steps, w.version) == before)


@can("agent", "a cell's type and short summary, e.g. '64×64 RGB image' (handover M11): Cell.summary, Sheet.summaries")
def _():
    import numpy as np
    from simple_steps_core.canonical.cell_types import BUILT_IN, summary_of
    return summary_of(np.zeros((64, 64, 3), np.uint8), BUILT_IN) == ("image", "64×64 RGB image")


# ── the app's interface (phase 6) ───────────────────────────────────────────
@can("app", "messages as JSON, steps by id, each change on a version: an older one refused (D70, UI3)")
def _():
    k, w = session()
    f = w["f"].identity
    v = w.version
    first = k.handle({"type": "SetNotes", "version": v, "step": f, "text": "a"})
    late = k.handle({"type": "SetNotes", "version": v, "step": f, "text": "b"})
    return first["type"] == "Done" and late["type"] == "Refused" and w["f"].notes == "a"


@can("app", "the messages' JSON Schema, generated, with the contract version the app pins")
def _():
    from simple_steps_core.messages import CONTRACT, schema
    return schema()["contract"] == CONTRACT == "2.0.0a5"


@can("app", "one message interface for the app: k.handle(message) (phase 6, 2.0.0a1)")
def _():
    from simple_steps_core import planned
    found = getattr(Kernel(tools=[to_f]), "handle", None)
    return found is not None and planned.is_stub(found) is None      # a stub isn't built


def main() -> None:
    print(f"simple-steps-core {simple_steps_core.__version__}: what the new core can do now\n")
    done = 0
    area = None
    for a, what, fn in ROWS:
        if a != area:
            area = a
            print(f"  {a}")
        try:
            ok = bool(fn())
        except Exception as e:                          # a capability that raises isn't there yet
            ok, what = False, f"{what}  [{type(e).__name__}: {e}]"
        done += ok
        print(f"    {'✓' if ok else '✗'} {what}")
    print(f"\n{done} ✓   {len(ROWS) - done} ✗   of {len(ROWS)}")
    from simple_steps_core import planned
    print("\n  planned, not built yet (simple_steps_core.planned; is_built(name)):")
    for f in planned.planned():
        where = "stub in place" if f.stub else "listed"
        print(f"    · {f.name}: {f.what} [{f.decided}; {f.arrives}; {where}]")


if __name__ == "__main__":
    main()
