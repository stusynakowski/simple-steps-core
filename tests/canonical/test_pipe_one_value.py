"""A whole-table tool declared to return one value lands in one cell, said,
as mod.source() does (D59; owner, 2026-12-22). Undeclared, or a union with
a table, it must still return a table."""

from __future__ import annotations

import pandas as pd

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf


@simple_step_tool
def total(df: pd.DataFrame) -> float:
    return float(df["temp"].sum())


@simple_step_tool
def undeclared(df: pd.DataFrame):
    return 3.0


@simple_step_tool
def keep(df: pd.DataFrame) -> pd.DataFrame:
    return df


def session():
    k = Kernel(tools=[total, undeclared, keep])
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [10.0, 30.0]})
    return w


def test_a_declared_value_is_one_cell():
    w = session()
    w["s"] = total[mod.pipe()](wf["p"])
    assert w["s"].run() == "completed"
    assert w["s"].data.sheet.values.tolist() == [[40.0]]


def test_undeclared_must_still_return_a_table():
    w = session()
    w["s"] = undeclared[mod.pipe()](wf["p"])
    assert w["s"].run() == "failed"
    assert "not a table" in w["s"].status.why


def test_a_table_is_still_the_step_s():
    w = session()
    w["s"] = keep[mod.pipe()](wf["p"])
    assert w["s"].run() == "completed" and w["s"].data.sheet["temp"].tolist() == [10.0, 30.0]
