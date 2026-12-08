"""The gate for 2.0's Python API (docs/design/direction.md §4).

Runs every name docs/reference.md promises against the code and prints
✓ or ✗ per name, then the count. A piece of the direction is done when its
lines flip to ✓ and nothing flips back. Run it before and after every piece:

    .venv/bin/python scripts/reference_probe.py
"""
from __future__ import annotations

import sys
import tempfile
import warnings

warnings.simplefilter("ignore")

import pandas as pd  # noqa: E402

from simple_steps_core.engine import Kernel  # noqa: E402
from simple_steps_core.lang import Catalog, mod, simple_step_tool, wf  # noqa: E402


@simple_step_tool
def to_f(temp: float) -> float:
    """Celsius to Fahrenheit; refuses anything over 25."""
    if temp > 25:
        raise ValueError("too hot")
    return temp * 9 / 5 + 32


def session():
    k = Kernel(Catalog(tools=[to_f]))
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [10.0, 30.0, 20.0]})
    w["f"] = 'to_f[mod.map()](temp=wf["p"]["temp"])'
    return k, w, w["f"]


OK, BAD = [], []


def probe(section: str, label: str, fn) -> None:
    try:
        value = fn()
    except Exception as e:  # noqa: BLE001 - the probe reports, never raises
        BAD.append((section, label))
        print(f"  ✗ {label:36} {type(e).__name__}: {str(e)[:56]}")
        return
    shown = repr(value).replace("\n", " ")
    OK.append((section, label))
    print(f"  ✓ {label:36} {shown[:64]}{'…' if len(shown) > 64 else ''}")


def main() -> int:
    k, w, f = session()
    S = "Step"
    print(f"{S} (reference.md §Step)")
    probe(S, 'f.name', lambda: f.name)
    probe(S, 'f.status', lambda: f.status)
    probe(S, 'f.status == "staged"', lambda: f.status == "staged")
    probe(S, 'f.status.why', lambda: f.status.why)
    probe(S, 'f.status.problems', lambda: f.status.problems)
    probe(S, 'f.notes', lambda: f.notes)
    probe(S, 'f.expression.text', lambda: f.expression.text)
    probe(S, 'f.expression.written', lambda: f.expression.written)
    probe(S, 'f.expression.said', lambda: f.expression.said)
    probe(S, 'f.expression.tool', lambda: f.expression.tool)
    probe(S, 'f.expression.modifiers', lambda: f.expression.modifiers)
    probe(S, 'f.expression.arguments', lambda: f.expression.arguments)
    probe(S, 'f.expression.reads', lambda: f.expression.reads)
    probe(S, 'f.run()', lambda: f.run())
    probe(S, 'f.status == "failed" after run', lambda: f.status == "failed")
    probe(S, 'f.data.sheet', lambda: f.data.sheet)
    probe(S, 'f.data.block', lambda: f.data.block)
    probe(S, 'f.data.cell(1, "f").state', lambda: f.data.cell(1, "f").state)
    probe(S, 'f.data.cell(1, "f").why', lambda: f.data.cell(1, "f").why)
    probe(S, 'f.data.cell(1, "f").call', lambda: f.data.cell(1, "f").call)
    probe(S, 'f.data.where(state="failed")', lambda: f.data.where(state="failed"))
    probe(S, 'f.data.came_from', lambda: f.data.came_from)
    probe(S, 'f.data.used_by', lambda: f.data.used_by)
    probe(S, 'f.data.ledger.runs', lambda: f.data.ledger.runs)
    probe(S, 'f.data.ledger.read', lambda: f.data.ledger.read)
    probe(S, 'f.data.ledger.columns', lambda: f.data.ledger.columns)
    probe(S, 'f.data.ledger.rows', lambda: f.data.ledger.rows)
    probe(S, 'f.data.ledger.calls', lambda: f.data.ledger.calls)
    probe(S, 'f.data.ledger.cells', lambda: f.data.ledger.cells)
    probe(S, 'f.data.ledger.history', lambda: f.data.ledger.history)
    probe(S, 'f[0:2].data.sheet', lambda: f[0:2].data.sheet)
    probe(S, 'f[0:2].run()', lambda: f[0:2].run())
    probe(S, 'f.clear()', lambda: f.clear())
    probe(S, 'f.refresh()', lambda: f.refresh())
    probe(S, 'f.undo()', lambda: f.undo())
    probe(S, 'f.redo()', lambda: f.redo())

    W = "Workflow"
    print(f"\n{W} (reference.md §Workflow, §Section)")
    probe(W, 'w.steps', lambda: w.steps)
    probe(W, 'w.version', lambda: w.version)
    probe(W, 'w.history', lambda: w.history)
    probe(W, 'w.notes', lambda: w.notes)
    probe(W, 'w.check(text)', lambda: w.check('to_f[mod.map()](temp=wf["p"]["temp"])'))
    probe(W, 'w.run()', lambda: w.run())
    probe(W, 'w.insert(1, "g", text)', lambda: w.insert(1, "g", 'to_f[mod.map()](temp=wf["p"]["temp"])'))
    probe(W, 'w.move("g", 2)', lambda: w.move("g", 2))
    probe(W, 'w.rename("g", "h")', lambda: w.rename("g", "h"))
    probe(W, 'w.remove("h")', lambda: w.remove("h"))
    probe(W, 'w.undo()', lambda: w.undo())
    probe(W, 'w.redo()', lambda: w.redo())
    probe(W, 'w.section("s", first="p", last="f")', lambda: w.section("s", first="p", last="f"))
    probe(W, 'w.sections["s"].steps', lambda: w.sections["s"].steps)
    probe(W, 'w.sections["s"].status', lambda: w.sections["s"].status)
    probe(W, 'w.sections["s"].run()', lambda: w.sections["s"].run())
    probe(W, 'w.at(1)', lambda: w.at(1))
    probe(W, 'k.save(folder)', lambda: k.save(tempfile.mkdtemp()))

    print(f"\n{len(OK)} ✓   {len(BAD)} ✗   of {len(OK) + len(BAD)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
