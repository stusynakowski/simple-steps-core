"""A record under expand opens by field, like a mapping (roadmap phase 2: E2;
expand.md V3, accepted 2026-11-23, as widen opens records by field, U2).

A ``NamedTuple`` or a ``dataclass`` instance gives one row per field, the
field's name in ``key``, its value beside it. It was opened as a plain tuple
(rows ``1``, ``2``, ``3``, the field names lost), or failed as not a list.
"""

from __future__ import annotations

import dataclasses
from typing import NamedTuple

import pandas as pd

from simple_steps_core import Catalog, Kernel, mod, op, tool, wf


class LoHi(NamedTuple):
    lo: int
    hi: int


@dataclasses.dataclass
class Span:
    lo: int
    hi: int


@tool
def lohi(x: int) -> LoHi:
    return LoHi(x, x + 10)


@tool
def span(x: int) -> Span:
    return Span(x, x + 10)


def run_view(k: Kernel, step: str) -> tuple[list, list]:
    k.run(step)
    v = k.view(step)
    names = [c["name"] for c in v["columns"]]
    rows = [[(r["cells"][c].get("value") if r["cells"][c]["state"] == "known"
              else r["cells"][c]["state"]) for c in names] for r in v["rows"]]
    return names, rows


def test_a_tool_returning_a_named_tuple_opens_by_field():
    k = Kernel(Catalog(tools=[lohi]))
    k["d"] = pd.DataFrame({"x": [1, 2]})
    k["e"] = lohi[mod.expand()](wf["d"])
    names, rows = run_view(k, "e")
    assert names == ["key", "value"]
    assert rows == [["lo", 1], ["hi", 11], ["lo", 2], ["hi", 12]]


def test_a_tool_returning_a_dataclass_opens_by_field():
    k = Kernel(Catalog(tools=[span]))
    k["d"] = pd.DataFrame({"x": [1]})
    k["e"] = span[mod.expand()](wf["d"])
    names, rows = run_view(k, "e")
    assert names == ["key", "value"]
    assert rows == [["lo", 1], ["hi", 11]]


def test_a_record_in_a_column_opens_by_field():
    k = Kernel(Catalog(tools=[]))
    k["d"] = pd.DataFrame({"v": pd.Series([LoHi(1, 2), Span(3, 4)], dtype=object)})
    k["e"] = op("identity")[mod.expand()](wf["d"]["v"])
    names, rows = run_view(k, "e")
    assert names == ["key", "value"]
    assert rows == [["lo", 1], ["hi", 2], ["lo", 3], ["hi", 4]]


def test_records_unpacked_as_columns_open_by_field():
    k = Kernel(Catalog(tools=[]))
    k["d"] = pd.DataFrame({"id": [0, 1],
                           "v": pd.Series([LoHi(1, 2), Span(3, 4)], dtype=object)})
    k["e"] = op("identity")[mod.expand(columns=["v"])](wf["d"])
    names, rows = run_view(k, "e")
    assert names == ["id", "key", "v"]
    assert rows == [[0, "lo", 1], [0, "hi", 2], [1, "lo", 3], [1, "hi", 4]]


def test_a_plain_tuple_still_opens_by_position():
    k = Kernel(Catalog(tools=[]))
    k["d"] = pd.DataFrame({"v": pd.Series([(1, 2)], dtype=object)})
    k["e"] = op("identity")[mod.expand()](wf["d"]["v"])
    names, rows = run_view(k, "e")
    assert names == ["e"]                     # one column takes the step's name (D2)
    assert rows == [[1], [2]]
