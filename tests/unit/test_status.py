"""Step.status (direction.md piece 1; reference.md §Status): one word that
compares equal to itself, with why, problems and warnings. ``.state`` stays
for one release, deprecated."""
from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog, simple_step_tool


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
    return w


def test_staged_then_failed_with_why():
    w = session()
    f = w["f"]
    assert f.status == "staged" and str(f.status) == "staged"
    assert f.status.problems == () and f.status.warnings == ()
    f.run()
    s = f.status
    assert s == "failed"
    assert s.why == "1 of 3 cells failed: ValueError: too hot"
    assert repr(s) == "f: failed — 1 of 3 cells failed: ValueError: too hot"


def test_invalid_names_its_problems():
    w = session()
    w["g"] = 'to_f[mod.map()](temp=wf["nowhere"]["temp"])'
    s = w["g"].status
    assert s == "invalid" and s.problems
    assert all(str(p) in repr(s) for p in s.problems)


def test_state_is_gone():
    f = session()["f"]                                   # D62: one way to ask how a step is
    with pytest.raises(AttributeError):                  # Python's traceback: "Did you mean: 'status'?"
        f.state
