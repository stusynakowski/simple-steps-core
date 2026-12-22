"""A tool called without brackets on a workflow or resource reference is
refused at once, naming the fix (owner, 2026-12-22): its function never
runs on an address, so it can't store a wrong value silently. Called on
values, it is the function as written (D1). X1 may make it a step later."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import res, simple_step_tool, wf


@simple_step_tool
def three(df: pd.DataFrame) -> int:
    return 3


@simple_step_tool
def double(temp: float) -> float:
    return temp * 2


@pytest.mark.parametrize("call, said", [
    (lambda: three(wf["p"]), 'three is called on wf["p"], an address'),
    (lambda: three(df=wf["p"]), 'three is called on wf["p"], an address'),
    (lambda: double(wf["p"]["temp"]), 'double is called on wf["p"]["temp"]'),
    (lambda: double([wf["p"][1]["temp"]]), 'double is called on wf["p"][1]["temp"]'),
    (lambda: three(res["db"]), "three is called on res['db']"),
])
def test_refused_naming_the_fix(call, said):
    with pytest.raises(TypeError, match="brackets") as e:
        call()
    assert said in str(e.value) and "[mod.map()]" in str(e.value) and "[mod.pipe()]" in str(e.value)


def test_nothing_is_stored():
    k = Kernel(tools=[three])
    w = k.workflow
    w["p"] = pd.DataFrame({"t": [1.0]})
    with pytest.raises(TypeError):
        w["t"] = three(wf["p"])
    assert w.steps == ("p",)


def test_on_values_it_is_the_function():
    assert three(pd.DataFrame()) == 3 and double(2.0) == 4.0
