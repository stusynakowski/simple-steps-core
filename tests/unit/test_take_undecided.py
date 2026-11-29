"""Take: an undecided test, and a sort of values that can't be compared
(roadmap phase 2: take.md TK9, TK12, TF1, TF2; undecided=, §C.1).

Decided 2026-11-25 (owner): a condition on a missing value is dropped and
said; a filter's ``-> bool`` tool returning neither True nor False keeps its
row, failed (the test didn't cover that case); a ``-> Optional[bool]`` one is
"can't tell": dropped and said; ``undecided=`` chooses either. A sort of
values that can't be compared fails, saying why.
"""

from __future__ import annotations

from typing import Optional

import pandas as pd

from simple_steps_core import Catalog, Kernel, cols, mod, tool, wf


@tool
def strict_test(x: float) -> bool:
    return None if x == 2 else x > 1


@tool
def maybe_test(x: float) -> Optional[bool]:
    return None if x == 2 else x > 1


def run(make) -> tuple:
    k = Kernel(Catalog(tools=[strict_test, maybe_test]))
    k["d"] = pd.DataFrame({"x": [1.0, 2.0, 3.0]})
    k["n"] = pd.DataFrame({"x": pd.array([3, None, 1], dtype="Int64")})
    k["m"] = pd.DataFrame({"x": pd.Series([2, "a"], dtype=object)})
    k["s"] = make()
    try:
        k.run("s")
    except Exception:
        pass
    step = k.step("s")
    shown = [[c.get("value", c["state"]) for c in r["cells"].values()] for r in k.view("s")["rows"]]
    return step, shown, [str(w) for w in step.warnings]


def test_a_bool_tool_returning_none_keeps_its_row_failed():
    step, shown, _ = run(lambda: strict_test[mod.filter()](wf["d"]))
    assert shown == [["failed"], [3.0]]
    assert "returned None, not yes or no" in str(step.output.notes)


def test_an_optional_tool_returning_none_drops_its_row_and_says_so():
    step, shown, warnings = run(lambda: maybe_test[mod.filter()](wf["d"]))
    assert shown == [[3.0]]
    assert any("neither True nor False" in w for w in warnings)


def test_undecided_chooses_either():
    _, shown, warnings = run(lambda: strict_test[mod.filter(undecided="drop")](wf["d"]))
    assert shown == [[3.0]] and warnings
    _, shown, _ = run(lambda: maybe_test[mod.filter(undecided="keep")](wf["d"]))
    assert shown == [["failed"], [3.0]]


def test_a_condition_on_a_missing_value_is_dropped_and_said():
    step, shown, warnings = run(lambda: wf["n"][cols["x"] > 1])
    assert shown == [[3]]
    assert any("x was missing" in w and "row 1" in w for w in warnings)


def test_a_sort_of_values_that_cant_be_compared_says_why():
    step, _, _ = run(lambda: mod.sort(by=["x"])(wf["m"]))
    assert step.state == "failed"
    assert "x holds int, str" in str(step.output.notes)
