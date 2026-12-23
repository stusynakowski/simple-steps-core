"""
model_check.py — every claim step.md and rules.md §0 make, run against the
code.

    .venv/bin/python scripts/model_check.py

A claim marked **built** must hold (✓); one marked **target** must not hold
yet (· not yet), so the pages never promise what isn't there, nor call
"target" what already is. Anything else prints ✗, naming the page to fix.
"""

from __future__ import annotations

import json
import os
import tempfile
import warnings
from typing import Any, Callable

import pandas as pd

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import cols, join, mod, simple_step_tool, wf

warnings.simplefilter("ignore")


# ── tools ───────────────────────────────────────────────────────────────────
@simple_step_tool
def to_f(temp: float) -> float:
    return temp * 9 / 5 + 32


@simple_step_tool
def boom(temp: float) -> float:
    if temp > 20:
        raise ValueError("too hot")
    return temp


@simple_step_tool
def label(f: float) -> str:
    return "hot" if f > 80 else "cold"


@simple_step_tool
def total(xs: list[float]) -> float:
    return sum(xs)


@simple_step_tool
def f2(a: float, b: float, c: float = 0.0) -> float:
    return a + b + c


@simple_step_tool
def offset(temp: float, offset: float = 0.0) -> float:
    return temp + offset


@simple_step_tool
def untyped(x):
    return x


@simple_step_tool
def words(text: str) -> list[str]:
    return text.split()


@simple_step_tool
def describe(df: pd.DataFrame) -> pd.DataFrame:
    return df.describe().reset_index()


@simple_step_tool
def whole_row(row: dict) -> float:
    return sum(v for v in row.values() if isinstance(v, float))


TOOLS = [to_f, boom, label, total, f2, offset, untyped, words, describe, whole_row]


def ws(**frames: pd.DataFrame):
    k = Kernel(tools=TOOLS)
    w = k.workflow
    frames = {"p": pd.DataFrame({"temp": [10.0, 30.0, 20.0], "city": ["a", "b", "a"]}), **frames}
    for n, f in frames.items():
        w[n] = f
    return k, w


def refused(w, name: str) -> str | None:
    pr = w[name].status.problems
    return pr[0].condition if pr else None


def assign(w, name: str, value) -> str | None:
    """Assign, and say how it was refused: its condition, whether raised at
    assignment ("raised:R6") or kept on the step as invalid ("R6"); None if not."""
    try:
        w[name] = value
    except (ValueError, TypeError) as e:
        return "raised:" + str(e).split(":")[0]
    return refused(w, name)


# ── the claims: (page, kind, claim, check) ─────────────────────────────────
CLAIMS: list[tuple[str, str, str, Callable[[], bool]]] = []


def claim(page: str, kind: str, text: str):
    def add(fn: Callable[[], bool]) -> Callable[[], bool]:
        CLAIMS.append((page, kind, text, fn))
        return fn
    return add


# step.md §3: the workflow
@claim("step.md §3", "built", "the workflow has steps in order, and assign/insert/move/remove/rename/section/define")
def _():
    k, w = ws()
    return w.steps == ("p",) and all(hasattr(w, m) for m in
                                       ("insert", "move", "remove", "rename", "section", "define"))


@claim("step.md §3", "built", "the log keeps each change as written, canonical, said, who, when")
def _():
    k, w = ws()
    with w.as_client("ann"):
        w["f"] = to_f[mod.map()](wf["p"]["temp"])
    e = w.log_since(0)[-1]
    return (e.written, e.by) == ('to_f[mod.map()](wf["p"]["temp"])', "ann") and e.canonical.startswith(
        "to_f[mod.calls.each_row()") and e.said and e.at is not None


@claim("step.md §3", "built", "w.check(expr): the canonical form without assigning")
def _():
    k, w = ws()
    version, steps = w.version, w.steps
    c = w.check(to_f[mod.map()](wf["p"]["temp"]))
    return c.expression.text.startswith("to_f[mod.calls.each_row()") and (w.version, w.steps) == (version, steps)


@claim("step.md §3", "built", "a step reads only steps before it")
def _():
    k, w = ws()
    w["f"] = to_f[mod.map()](wf["g"]["x"])
    return refused(w, "f") is not None


# step.md §4: the step object
@claim("step.md §4", "built", "today's members: .expression (.text .written .said .tool .modifiers .arguments .reads), .status, .data, .history, .run(), .clear(), .refresh()")
def _():
    k, w = ws()
    w["f"] = to_f[mod.map()](wf["p"]["temp"])
    e = w["f"].expression
    return all(hasattr(e, a) for a in ("text", "written", "said", "tool", "modifiers", "arguments", "reads")) and \
        all(hasattr(w["f"], m) for m in ("status", "data", "history", "run", "clear", "refresh"))


@claim("step.md §4", "built", "the step name is w['f'].step today")
def _():
    k, w = ws()
    return w["p"].step == "p"


@claim("step.md §4", "built", "the model's parts: .name, .notes, .expression, .data.sheet, .data.ledger")
def _():
    k, w = ws()
    p = w["p"]
    return all(hasattr(p, m) for m in ("name", "notes", "identity", "expression")) \
        and all(hasattr(p.data, m) for m in ("sheet", "ledger"))


@claim("step.md §4", "built", "one way in: the kernel and the workflow answer nothing about one step")
def _():
    k, w = ws()
    return not any(hasattr(k, g) for g in ("text", "plan", "state", "table", "expression", "run", "steps")) \
        and not any(hasattr(w, g) for g in ("text", "plan", "problems", "said"))


@claim("step.md §4", "built", "narrowed, it is still the step; equal to wf[…] by address")
def _():
    k, w = ws()
    x = w["p"][0:2]["temp"]
    return x == wf["p"][0:2]["temp"] and x.data.sheet["temp"].tolist() == [10.0, 30.0]


@claim("step.md §4", "built", "never used as values: iterating, len, in, arithmetic refused naming the fix")
def _():
    k, w = ws()
    ok = 0
    for use in (list, len, lambda r: "x" in r, lambda r: r * 2, lambda r: r > 1):
        try:
            use(w["p"]["temp"])
        except TypeError as e:
            ok += ".data" in str(e) or "a tool" in str(e)
    return ok == 5


@claim("step.md §4", "built", "asking never makes a kernel or runs anything")
def _():
    from simple_steps_core.engine import Workflow
    w = Workflow(tools=TOOLS)
    w["p"] = pd.DataFrame({"temp": [1.0]})
    w["f"] = to_f[mod.map()](wf["p"]["temp"])
    w["f"].status, w["f"].data, w["f"].expression.text
    return w._kernels == [] and w._own is None


@claim("step.md §4", "built", "run() runs inputs first and gives the status; clear() and refresh()")
def _():
    k, w = ws()
    w["f"] = to_f[mod.map()](wf["p"]["temp"])
    s = w["f"].run()
    c = w["f"].clear()
    return s == "completed" and c == "staged" and w["f"].refresh() == "completed"


# step.md §5: how status is decided
@claim("step.md §5", "built", "1 empty: staged, holding one cell 'empty'")
def _():
    k, w = ws()
    w["e"] = None
    return w["e"].status == "staged" and w["e"].data.sheet.values.tolist() == [["empty"]]


@claim("step.md §6", "built", "2 a data step: completed; a table too big to be inline is read from the scratch folder (D78)")
def _():
    k, w = ws(big=pd.DataFrame({"t": range(2000)}), small=pd.DataFrame({"t": [1.0]}))
    return w["small"].status == "completed" and w["big"].status == "completed" and \
        w._steps["big"].source.startswith(str(k._scratch_folder))


@claim("step.md §5", "built", "3 an input is invalid: invalid, RI1")
def _():
    k, w = ws()
    w["f"] = to_f[mod.map()](wf["nope"]["temp"])                    # no such step: invalid
    w["l"] = label[mod.map()](f=wf["f"]["f"])
    return refused(w, "l") == "RI1" and w["l"].status.why == "input 'f' is invalid"


@claim("step.md §5", "built", "5 a refusal found by running is kept (JN9)")
def _():
    k, w = ws(q=pd.DataFrame({"city": ["a", "b"], "pop": [1, 2]}))
    w["j"] = join(wf["p"], wf["q"], on="city")
    w["j"].run()
    return w["j"].status == "invalid" and refused(w, "j") == "JN9"


@claim("step.md §5", "built", "6 blocked cells make the step failed, saying why")
def _():
    k, w = ws()
    w["b"] = boom[mod.map()](wf["p"]["temp"])
    w["l"] = label[mod.map()](f=wf["b"]["b"])
    w["l"].run()
    return w["l"].status == "failed" and w["l"].status.why == "1 of 3 cells blocked: input 'b' failed (f)"


@claim("step.md §5", "built", "7 stale, and why")
def _():
    k, w = ws()
    w["f"] = to_f[mod.map()](wf["p"]["temp"])
    w["f"].run()
    w["p"] = pd.DataFrame({"temp": [11.0, 30.0, 20.0], "city": ["a", "b", "a"]})
    return w["f"].status == "stale" and w["f"].status.why == "input 'p''s data changed"


# step.md §6: the output
@claim("step.md §6", "built", "staged with exact rows: the planned grid, every cell pending")
def _():
    k, w = ws()
    w["f"] = to_f[mod.map()](wf["p"]["temp"])
    return w["f"].data.ledger.cells["state"].tolist() == ["pending"] * 3


@claim("step.md §6", "target", "staged with bounded rows: '?' rows drawn (today: no grid)")
def _():
    k, w = ws()
    w["k"] = label[mod.filter()](f=wf["p"]["temp"])
    return not w["k"].data.sheet.empty


@claim("step.md §6", "built", "clear() puts back the planned grid")
def _():
    k, w = ws()
    w["f"] = to_f[mod.map()](wf["p"]["temp"])
    w["f"].run()
    w["f"].clear()
    return w["f"].data.ledger.cells["state"].tolist() == ["pending"] * 3


@claim("step.md §6", "built", "a value that can't be saved is reported, and refreshed after loading")
def _():
    class Opaque:                                        # no way to be saved
        pass

    @simple_step_tool
    def opaque_cell() -> Opaque:
        return Opaque()
    k = Kernel(tools=[opaque_cell])
    w = k.workflow
    w["c"] = opaque_cell[mod.calls.once()]()
    w["c"].run()
    report = k.save(tempfile.mkdtemp())
    return any(r["what"] == "an output" for r in report)


# step.md §7, §8: definitions and the canonical form
@claim("step.md §7", "built", "a reference assigned as a step is a linked copy (core.take), said")
def _():
    k, w = ws()
    w["g"] = w["p"][0:2]["temp"]
    return w["g"].expression.text.startswith("core.take[") and "linked copy" in w["g"].expression.said[0]


@claim("step.md §8", "built", "saved: the canonical form on the step; as written and said in the log")
def _():
    k, w = ws()
    w["f"] = 'to_f[mod.map()](wf["p"]["temp"])'
    d = tempfile.mkdtemp()
    k.save(d)
    j = json.load(open(os.path.join(d, "workflow.json")))
    step = [s for s in j["steps"] if s["name"] == "f"][0]
    entry = [e for e in j["log"] if e.get("step") == "f"][-1]
    return step["expression"].startswith("to_f[mod.calls.each_row()") and \
        entry["written"] == 'to_f[mod.map()](wf["p"]["temp"])'


@claim("step.md §8", "target", "fully explicit: a one-column table bound names its column (X30)")
def _():
    k, w = ws(p=pd.DataFrame({"temp": [1.0]}))
    w["f"] = to_f[mod.auto()](wf["p"])
    return 'wf["p"]["temp"]' in w["f"].expression.text


@claim("step.md §8", "target", "fully explicit: a sort in a tool's brackets becomes a take step (X29)")
def _():
    k, w = ws()
    w["f"] = to_f[mod.sort(by="temp"), mod.map()](wf["p"]["temp"])
    return "f__p" in w.steps or "sort" in w["f"].expression.text


# rules.md §0
@claim("rules.md §0", "built", "① a written verb wins")
def _():
    k, w = ws()
    w["t"] = total[mod.map()](xs=wf["p"]["temp"])
    return "each_row" in w["t"].expression.text


@claim("rules.md §0", "built", "A: a table into one-value parameters: per row, by column name")
def _():
    k, w = ws(p=pd.DataFrame({"a": [1.0], "b": [2.0]}))
    w["s"] = f2[mod.map()](wf["p"])
    return w["s"].expression.text.endswith('(a=wf["p"]["a"], b=wf["p"]["b"])')


@claim("rules.md §0", "built", "positions fill in order; a table by position fills the rest by name; too many refused (R8)")
def _():
    k, w = ws(p=pd.DataFrame({"a": [1.0], "b": [2.0], "x": [1.0]}))
    w["s"] = f2[mod.map()](wf["p"]["x"], wf["p"]["b"])
    too_many = assign(w, "t", f2[mod.map()](wf["p"]["x"], wf["p"]["b"], 1.0, 2.0))   # kept, invalid (D52)
    return w["s"].expression.text.endswith('(a=wf["p"]["x"], b=wf["p"]["b"])') and too_many == "R8"


@claim("rules.md §0", "built", "③ per-row arguments from unrelated rows: refused")
def _():
    k, w = ws(q=pd.DataFrame({"b": [1.0, 2.0]}))
    w["s"] = f2[mod.map()](a=wf["p"]["temp"], b=wf["q"]["b"])
    return refused(w, "s") is not None


@claim("rules.md §0", "built", "a column named like a defaulted parameter: refused (R6)")
def _():
    k, w = ws(p=pd.DataFrame({"temp": [1.0], "offset": [2.0]}))
    return assign(w, "s", offset[mod.map()](wf["p"])) in ("R6", "raised:R6")


@claim("rules.md §0", "built", "D: collapse, collapse(by=), transform, rolling, a computed method")
def _():
    k, w = ws()
    w["a"] = total[mod.collapse()](wf["p"]["temp"])
    w["g"] = total[mod.collapse(by="city")](wf["p"]["temp"])
    w["t"] = total[mod.transform(by="city")](wf["p"]["temp"])
    w["r"] = total[mod.rolling(n=2)](wf["p"]["temp"])
    w["m"] = to_f[mod.map()](temp=wf["p"]["temp"].sum())
    for n in ("a", "g", "t", "r", "m"):
        w[n].run()
    return (w["a"].data.sheet["a"].tolist() == [60.0] and len(w["g"].data.sheet) == 2 and
            w["t"].data.sheet["t"].tolist() == [30.0, 30.0, 30.0] and w["r"].data.sheet["r"].tolist() == [10.0, 40.0, 50.0]
            and "m__temp" in w.steps)


@claim("rules.md §0", "built", "E: .tolist() says the whole column, one call")
def _():
    k, w = ws()
    w["t"] = untyped[mod.map()](x=wf["p"]["temp"].tolist())
    return 'nest("x", over="all")' in w["t"].expression.text


@claim("rules.md §0", "target", "a plain call reading the workflow is a step (X1)")
def _():
    try:
        to_f(temp=wf["p"]["temp"])
        return False
    except TypeError:
        return False
    except Exception:
        return True


@claim("rules.md §0", "target", "a list parameter on a column: one call (X3)")
def _():
    k, w = ws()
    w["t"] = total[mod.auto()](wf["p"]["temp"])
    return "once" in w["t"].expression.text


@claim("rules.md §0", "target", "a DataFrame parameter given by keyword: one call with the table (X2)")
def _():
    k, w = ws()
    w["d"] = describe[mod.auto()](df=wf["p"])
    return refused(w, "d") is None


@claim("rules.md §0", "target", "a row into a dict parameter: the row as a dict")
def _():
    k, w = ws()
    return assign(w, "r", whole_row[mod.map()](row=wf["p"][["temp", "city"]])) is None


@claim("rules.md §0", "target", "a list returned per row stays one cell under auto (X8)")
def _():
    k, w = ws(p=pd.DataFrame({"note": ["x y", "z"]}))
    w["s"] = words[mod.auto()](wf["p"]["note"])
    return "unnest" not in w["s"].expression.text


@claim("rules.md §0", "target", "no type: refused, naming the readings")
def _():
    k, w = ws()
    w["u"] = untyped[mod.auto()](wf["p"]["temp"])
    return refused(w, "u") is not None


@claim("rules.md §0", "target", "the cells' type checked: floats into a str parameter refused")
def _():
    k, w = ws()
    w["l"] = label[mod.map()](f=wf["p"]["city"])
    return refused(w, "l") is not None


# rules.md rule 2: which references follow their rows (O1 open)
@claim("step.md §6", "built", "a refusal is always kept on the step as invalid, never raised at assignment (D52)")
def _():
    k, w = ws(p=pd.DataFrame({"temp": [1.0], "offset": [2.0]}))
    return assign(w, "s", offset[mod.map()](wf["p"])) == "R6"


@claim("rules.md rule 2", "built", "a row number or list follows its rows; a range means the positions now")
def _():
    k, w = ws(p=pd.DataFrame({"city": ["a", "b", "c"]}))
    w["one"] = untyped[mod.map()](x=wf["p"][1]["city"])
    w["rng"] = untyped[mod.map()](x=wf["p"][1:3]["city"])
    w["one"].run(), w["rng"].run()
    w.edit("p", lambda t: t.reorder([2, 0, 1]))
    w["one"].run(), w["rng"].run()
    return w["one"].data.sheet["one"].tolist() == ["b"] and w["rng"].data.sheet["rng"].tolist() == ["a", "b"]


def main() -> int:
    wrong = 0
    for page, kind, text, check in CLAIMS:
        try:
            holds = bool(check())
        except Exception as e:                    # noqa: BLE001
            holds, text = False, f"{text}  [raised {type(e).__name__}: {str(e)[:60]}]"
        if kind == "built":
            mark = "✓" if holds else "✗"
        else:
            mark = "·" if not holds else "✗"
        wrong += mark == "✗"
        status = {"✓": "built, holds", "·": "target, not yet", "✗": "WRONG: fix " + page}[mark]
        print(f"{mark} {page:16} {text}")
        if mark == "✗":
            print(f"    {status}")
    print(f"\n{len(CLAIMS)} claims; {wrong} wrong")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
