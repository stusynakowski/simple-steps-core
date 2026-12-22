"""What a run reports beyond its output (the app's test_run_feedback.py, its
spec 009): a source, a map, a map whose argument hides a column, a map
whose rows fail and nothing catches, and the same caught, with and without a
default. Where 2.0 differs from 1.x (the app's tests), as decided (D72):

- ``paris``: 1.x ran it with a warning ("overrides the 'city' column"); 2.0
  refuses it (RP2: every argument given, nothing gives the rows);
- ``caught``: ``try_except()`` catches each call's error: the cell keeps its
  error, the step completes with a warning saying how many (1.x: "failed,
  but caught").
"""

from __future__ import annotations

import pandas as pd

from ...lang import mod, simple_step_tool, wf
from .. import Example
from ._expected import EXPECTED


@simple_step_tool
def rf_cities() -> pd.DataFrame:
    """Three cities and a number each."""
    return pd.DataFrame({"city": ["SF", "NYC", "LA"], "n": [1, 2, 3]})


@simple_step_tool
def rf_greet(city: str) -> str:
    """A greeting for a city."""
    return f"hi {city}"


@simple_step_tool
def rf_boom(n: int) -> int:
    """Ten times n; a two fails."""
    if n == 2:
        raise ValueError("twos are not allowed")
    return n * 10


TOOLS = (rf_cities, rf_greet, rf_boom)


def write(w) -> None:
    w["cities"] = rf_cities[mod.source()]()
    w["paris"] = 'rf_greet[mod.map()](wf["cities"], city="Paris")'      # text: refused, kept (D52)
    w["greeted"] = rf_greet[mod.map()](wf["cities"])
    w["boom"] = rf_boom[mod.map()](wf["cities"])
    w["caught"] = rf_boom[mod.map(), mod.try_except()](wf["cities"])
    w["caught_zero"] = rf_boom[mod.map(), mod.try_except(default=0)](wf["cities"])


EXAMPLE = Example(
    name="run-feedback",
    title="Run feedback",
    about="What a run reports beyond its output: a hidden column, failed rows, caught rows.",
    tools=TOOLS,
    write=write,
    expected=EXPECTED.get("run-feedback", {}),
)
