"""Element-wise by type (docs/design/system/cell-processing.md, proposed 2026-12-01): each case run
on the new core, today's behaviour beside the proposal.

    .venv/bin/python docs/design/grid-probes/elementwise.py
"""
import warnings
warnings.filterwarnings("ignore")
from typing import Any
import pandas as pd
from simple_steps_core.lang import Catalog, mod, simple_step_tool, wf
from simple_steps_core.engine import Kernel


@simple_step_tool
def double(x: float) -> float:
    return x * 2


@simple_step_tool
def total(xs: list[float]) -> float:
    return sum(xs)


@simple_step_tool
def add(a: float, b: float) -> float:
    return a + b


@simple_step_tool
def loose(x):                                   # no type at all
    return x * 2


P = pd.DataFrame({"x": [1.0, 2.0], "y": [10.0, 20.0], "word": ["hi", "yo"]})


def today(make):
    k = Kernel(Catalog(tools=[double, total, add, loose]))
    w = k.workflow
    w["p"] = P
    try:
        w["s"] = make(w)
        st = w["s"].run()
        if st.step == "invalid":
            return "invalid: " + "; ".join(p.message[:70] for p in st.problems)
        d = w["s"].data
        return f"{st.step}: {d.to_dict('list')}" + (f" ({st.why[:60]})" if st.why else "")
    except Exception as e:
        return f"raises {type(e).__name__}: {str(e)[:80]}"


CASES = [
    ("one column, float param (plain call)", lambda w: double(x=w["p"]["x"]),
     "one call per cell = per row: [2, 4]"),
    ("one column, float param (map)", lambda w: double[mod.map()](x=w["p"]["x"]),
     "the same: [2, 4]"),
    ("two columns, one float param", lambda w: double(x=w["p"][["x", "y"]]),
     "element-wise: a 2×2 grid [[2, 20], [4, 40]], columns x, y"),
    ("two columns, one float param (map)", lambda w: double[mod.map()](x=w["p"][["x", "y"]]),
     "element-wise, as above"),
    ("str column into a float param", lambda w: double[mod.map()](x=w["p"]["word"]),
     "called anyway (str * 2 works); each result isn't the declared float, so each cell fails with why (as today)"),
    ("column into list[float] (plain call)", lambda w: total(xs=w["p"]["x"]),
     "one call, the whole column: 3.0"),
    ("two same-shape picks, two float params", lambda w: add[mod.map()](a=w["p"]["x"], b=w["p"]["y"]),
     "cell with cell: [11, 22]"),
    ("whole table, one param named like a column", lambda w: double[mod.map()](w["p"]),
     "F0, everything passed (FQ1 open): (a) element-wise over x, y, word, word failing per cell; "
     "or (b) refused, naming wf['p']['x']"),
    ("no type on the parameter", lambda w: loose[mod.map()](x=w["p"]["x"]),
     "element-wise, said (OPEN: or refused, as rules.md §0 says today)"),
]

if __name__ == "__main__":
    for name, make, proposed in CASES:
        print(f"\n{name}\n  today:    {today(make)}\n  proposed: {proposed}")
