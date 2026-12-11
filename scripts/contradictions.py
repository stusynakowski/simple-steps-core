"""
contradictions.py — one probe per contradiction in
docs/design/expression-grammar/cleanup.md.

    .venv/bin/python scripts/contradictions.py

Each prints OPEN (core still contradicts itself as the page describes) or
DONE (the probe now sees the intended behaviour), with what it observed.
A contradiction is finished when its line says DONE.
"""

from __future__ import annotations

import warnings
from typing import Callable

import pandas as pd

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import join, load_table, mod, read, simple_step_tool, wf
from simple_steps_core.canonical.components import Expression
from simple_steps_core.canonical.text import to_text

warnings.simplefilter("ignore")


# ── the tools the probes use ────────────────────────────────────────────────
@simple_step_tool
def to_f(temp: float) -> float:
    return temp * 9 / 5 + 32


@simple_step_tool
def label(f: float) -> str:
    return "hot" if f > 80 else "cold"


@simple_step_tool
def boom(temp: float) -> float:
    raise ValueError("nope")


@simple_step_tool
def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs)


@simple_step_tool
def describe(df: pd.DataFrame) -> pd.DataFrame:
    return df.describe().reset_index()


@simple_step_tool
def scale(x: float, by: float = 1.0) -> float:
    return x * by


@simple_step_tool
def show(x) -> float:
    return 1.0


TOOLS = [to_f, label, boom, mean, describe, scale, show]


def kernel(**data: pd.DataFrame) -> Kernel:
    k = Kernel(tools=TOOLS)
    for name, frame in (data or {"p": pd.DataFrame({"temp": [10.0, 30.0]})}).items():
        k.workflow[name] = frame
    return k


def first_problem(k: Kernel, name: str) -> str | None:
    st = k._state(name)
    return st.problems[0].condition if st.problems else None


# ── the probes: each returns (done, what was seen) ─────────────────────────
def x1() -> tuple[bool, str]:
    """A plain call with a pick is a step (D38), never the function run on a Pick."""
    k = kernel()
    try:
        made = to_f(temp=wf["p"]["temp"])
    except Exception as e:                       # noqa: BLE001
        return False, f"raises {type(e).__name__}: {str(e)[:60]}"
    if not isinstance(made, Expression) and not hasattr(made, "tool"):
        return False, f"the function ran and returned {made!r}"
    k.workflow["f"] = made
    return True, k.workflow["f"].expression.text


def x2() -> tuple[bool, str]:
    """auto with a DataFrame parameter given by keyword is pipe."""
    k = kernel(p=pd.DataFrame({"a": [1.0, 2.0], "b": [3.0, 4.0]}))
    k.workflow["d"] = describe[mod.auto()](df=wf["p"])
    text = k.workflow["d"].expression.text or ""
    return 'form="table"' in text, first_problem(k, "d") or text


def x3() -> tuple[bool, str]:
    """auto with a list parameter on a column: one call with the whole column."""
    k = kernel()
    k.workflow["m"] = mean[mod.auto()](wf["p"]["temp"])
    k.workflow["m"].run()
    values = k.workflow["m"].data.sheet["m"].tolist()
    return values == [20.0], f"{values}  ({k.workflow['m'].expression.text})"


def x4() -> tuple[bool, str]:
    """One fixed cell, one call: allowed."""
    k = kernel()
    k.workflow["o"] = show[mod.calls.once()](x=wf["p"][0]["temp"])
    return first_problem(k, "o") is None, first_problem(k, "o") or k.workflow["o"].state.step


def x5() -> tuple[bool, str]:
    """A window nests a list into a single-value parameter: refused when written."""
    k = kernel()
    k.workflow["r"] = scale[mod.rolling(n=2)](wf["p"]["temp"])
    if first_problem(k, "r"):
        return True, f"refused when written: {first_problem(k, 'r')}"
    k.workflow["r"].run()
    return False, f"passes the plan, then {k.workflow['r'].state.why}"


def x6() -> tuple[bool, str]:
    """Every expression's text reads back as itself, even one with no modifiers."""
    e = show[()](x=wf["p"]["temp"])
    text = to_text(e)
    try:
        back = to_text(read(text, TOOLS))
    except Exception as err:                     # noqa: BLE001
        return False, f"prints {text!r}, which reads as: {str(err)[:50]}"
    return back == text, text


def x7() -> tuple[bool, str]:
    """load_table(data=…) that isn't JSON text: refused when written."""
    k = kernel()
    try:
        k.workflow["t"] = load_table(data={"t": [1.0]})
    except (TypeError, ValueError) as e:
        return True, f"refused: {str(e)[:60]}"
    if first_problem(k, "t"):
        return True, f"refused when written: {first_problem(k, 't')}"
    k.workflow["t"].run()
    return False, f"accepted, then {k.workflow['t'].state.step}: {(k.workflow['t'].state.why or '')[:50]}"


def x9() -> tuple[bool, str]:
    """A refusal found by running is kept: the step stays invalid, its problem said."""
    k = kernel(p=pd.DataFrame({"w": [1.0, 2.0, 3.0], "city": ["a", "b", "a"]}),
               q=pd.DataFrame({"city": ["a", "b"], "pop": [1, 2]}))
    k.workflow["j"] = join(wf["p"], wf["q"], on="city")
    ran = k.workflow["j"].run().step
    after = k._state("j")
    seen = f"run says {ran}; then {after.state} {[p.condition for p in after.problems]}"
    return after.state == "invalid" and bool(after.problems), seen


def x10() -> tuple[bool, str]:
    """A step whose cells are all blocked doesn't say completed."""
    k = kernel()
    k.workflow["f"] = boom[mod.map()](wf["p"]["temp"])
    k.workflow["l"] = label[mod.map()](wf["f"]["f"])
    k.workflow["l"].run()
    blocked = sum(s.state == "blocked" for s in k._table("l").states.values())
    st = k._state("l")
    return st.state != "completed", f"{blocked} cells blocked; the step says {st.state}"


def x11() -> tuple[bool, str]:
    """The same data given again reuses the results already kept."""
    k = kernel()
    k.workflow["f"] = to_f[mod.map()](wf["p"]["temp"])
    k.workflow["f"].run()
    k.workflow["p"] = pd.DataFrame({"temp": [10.0, 31.0]})
    k.workflow["f"].run()
    k.workflow["p"] = pd.DataFrame({"temp": [10.0, 30.0]})
    before = len(list(k.store.all()))
    k.workflow["f"].run()
    after = len(list(k.store.all()))
    return after == before, f"records {before} → {after} when p went back to its first values"


def x12() -> tuple[bool, str]:
    """One way in: a step's values are w[…].data.sheet (a DataFrame); the handle has no .table."""
    k = kernel()
    h = k.workflow["p"]
    return type(h.data.sheet).__name__ == "DataFrame" and not hasattr(h, "table"), \
        f"w['p'].data.sheet → {type(h.data.sheet).__name__}; .table there: {hasattr(h, 'table')}"


def x15() -> tuple[bool, str]:
    """Renaming a step keeps its results."""
    k = kernel()
    k.workflow["f"] = to_f[mod.map()](wf["p"]["temp"])
    k.workflow["f"].run()
    k.workflow.rename("f", "g")
    return k.workflow["g"].state.step == "completed", f"after rename: {k.workflow['g'].state.step}"


def x16() -> tuple[bool, str]:
    """Data given in Python is usable whatever its size."""
    k = kernel(big=pd.DataFrame({"t": range(2000)}))
    st = k._state("big")
    return st.state == "completed", f"2,000 cells: {st.state} {first_problem(k, 'big') or ''}"


def x17() -> tuple[bool, str]:
    """Reasons name the input as step reasons do: "input 'f' failed"."""
    k = kernel()
    k.workflow["f"] = boom[mod.map()](wf["p"]["temp"])
    k.workflow["l"] = label[mod.map()](wf["f"]["f"])
    k.workflow["l"].run()
    reason = next(iter(k._table("l").states.values())).reason
    return reason.startswith("input 'f'"), f"a blocked cell says {reason!r}"


@simple_step_tool
def frame_of(temp: float) -> pd.DataFrame:
    return pd.DataFrame({"v": [temp, temp]})


@simple_step_tool
def total(xs: list[float]) -> float:
    return sum(xs)


def x18() -> tuple[bool, str]:
    """A DataFrame returned per row lands as one cell; the run never crashes."""
    k2 = Kernel(tools=[*TOOLS, frame_of])
    k2.workflow["p"] = pd.DataFrame({"temp": [10.0, 30.0]})
    k2.workflow["t"] = frame_of[mod.calls.each_row(), mod.output.place("row")](temp=wf["p"]["temp"])
    try:
        k2.workflow["t"].run()
    except Exception as e:                       # noqa: BLE001
        return False, f"the run crashes: {type(e).__name__}: {str(e)[:50]}"
    return k2.workflow["t"].state.step == "completed", k2.workflow["t"].state.step


def x19() -> tuple[bool, str]:
    """A group's value placed on its rows: its plan says its rows are the input's."""
    k = Kernel(tools=[*TOOLS, total])
    k.workflow["p"] = pd.DataFrame({"x": [1.0, 2.0, 3.0], "k": ["a", "b", "a"]})
    k.workflow["g"] = total[mod.input.nest("xs", over="group"), mod.calls.each_group(by=wf["p"]["k"]),
                            mod.output.place("group_rows")](xs=wf["p"]["x"])
    rows_of = k.workflow._planned("g").schema.rows_of
    return rows_of == "p", f"rows_of={rows_of!r}"


def x20() -> tuple[bool, str]:
    """A step whose input is invalid says so, and running it never crashes."""
    k = Kernel(tools=TOOLS)
    k.workflow["p"] = pd.DataFrame({"temp": [float(i) for i in range(2000)]})   # RW1: only in memory
    k.workflow["f"] = to_f[mod.map()](wf["p"]["temp"])
    k.workflow["l"] = label[mod.map()](f=wf["f"]["f"])
    said = k.workflow["l"].state.step
    try:
        ran = k.workflow["l"].run().step
    except Exception as e:                       # noqa: BLE001
        return False, f"says {said}; running it crashes: {type(e).__name__}: {str(e)[:40]}"
    return said != "staged" and ran != "completed", f"says {said}; running it: {ran}"


def x21() -> tuple[bool, str]:
    """A step and its pick are equal by address; narrowing keeps the step."""
    k = kernel()
    w = k.workflow
    same = w["p"]["temp"] == wf["p"]["temp"]
    narrowed = hasattr(w["p"][0:1]["temp"], "data")
    return same and narrowed, f"equal: {same}; narrowed keeps .data: {narrowed}"


def x22() -> tuple[bool, str]:
    """A pick assigned as a step is a linked copy, never the object stored in a cell."""
    k = kernel()
    k.workflow["g"] = k.workflow["p"]["temp"]
    text = k.workflow["g"].expression.text or ""
    return text.startswith("core.take["), text or "no text: the object was stored in a cell"


def x23() -> tuple[bool, str]:
    """Iterating, len and in on a pick are refused naming .data, never a hang."""
    k = kernel()
    try:
        len(k.workflow["p"])
    except TypeError as e:
        return ".data" in str(e), str(e)[:70]
    return False, "len() answered"


def x24() -> tuple[bool, str]:
    """Operators on a pick are refused naming the fix (a tool, or .data)."""
    try:
        wf["p"]["temp"] * 2
    except TypeError as e:
        return "a tool" in str(e), str(e)[:70]
    return False, "computed"


PROBES: dict[str, Callable[[], tuple[bool, str]]] = {
    "X1": x1, "X2": x2, "X3": x3, "X4": x4, "X5": x5, "X6": x6, "X7": x7,
    "X9": x9, "X10": x10, "X11": x11, "X12": x12, "X15": x15, "X16": x16, "X17": x17, "X18": x18, "X19": x19, "X20": x20, "X21": x21, "X22": x22, "X23": x23, "X24": x24,
}


def main() -> int:
    still = 0
    for name, probe in PROBES.items():
        try:
            done, seen = probe()
        except Exception as e:                   # noqa: BLE001
            done, seen = False, f"the probe raised {type(e).__name__}: {str(e)[:70]}"
        still += not done
        print(f"{'DONE' if done else 'OPEN'}  {name:<4} {probe.__doc__.strip().splitlines()[0]}")
        print(f"            {seen}")
    print(f"\n{len(PROBES) - still} done, {still} open")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
