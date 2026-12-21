"""What a run reports beyond its output (the app's test_run_feedback.py, its
spec 009): a source, a map, a map whose argument hides a column, a map
whose rows fail and nothing catches, and the same caught, with and without a
default. Recorded as core 2.0 does it; where 1.x differed (the app's tests):

- ``paris``: 1.x ran it with a warning ("overrides the 'city' column"); 2.0
  refuses it (RP2: every argument given, nothing gives the rows), an open
  question (mistakes' argument_hides_column);
- ``caught``: 1.x said failed but caught; 2.0 completes it, the cell the
  default None.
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
