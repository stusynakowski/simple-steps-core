"""Nest columns (pack): a gap becomes a missing key; None stays a key holding
None; widen undoes it exactly (roadmap phase 2: NS9, owner 2026-11-29;
nest.md §B, widen.md U13, U14). It holds since F1 (a gap in data given is
absent); these tests pin it.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from simple_steps_core import Catalog, Kernel, mod, op, tool, wf


@tool
def maybe(a: int) -> int | None:
    return None if a == 1 else a


def cells(k: Kernel, step: str) -> list[dict]:
    k.run(step)
    return [{c: (x["state"], x.get("value")) for c, x in r["cells"].items()}
            for r in k.view(step)["rows"]]


def packed(k: Kernel, step: str) -> list:
    k.run(step)
    data = k.step(step).output.data
    return list(data[data.columns[-1]])


def test_a_gap_packed_is_a_missing_key_and_widen_gives_it_back_absent():
    k = Kernel(Catalog(tools=[]))
    k["d"] = pd.DataFrame({"a": [1, 2], "b": [np.nan, 5.0]})
    k["p"] = op("identity")[mod.pack(columns=["b"])](wf["d"])
    assert packed(k, "p") == [{}, {"b": 5.0}]
    k["w"] = op("identity")[mod.widen()](wf["p"])
    assert cells(k, "w") == [{"a": ("known", 1), "b": ("absent", None)},
                             {"a": ("known", 2), "b": ("known", 5.0)}]


def test_a_none_a_tool_returns_stays_a_key_holding_none():
    k = Kernel(Catalog(tools=[maybe]))
    k["d"] = pd.DataFrame({"a": [1, 2]})
    k["m"] = maybe[mod.map()](wf["d"])
    k["p"] = op("identity")[mod.pack(columns=["m"])](wf["m"])
    assert packed(k, "p") == [{"m": None}, {"m": 2}]
    k["w"] = op("identity")[mod.widen()](wf["p"])
    assert cells(k, "w") == [{"m": ("known", None)}, {"m": ("known", 2)}]


# ── NS10: built in the new core, not today's (owner, 2026-11-29) ────────────
import pytest  # noqa: E402


@pytest.mark.xfail(strict=True, reason="NS10 (phase 3, owner 2026-11-29): a gap nested "
                   "into a list is core's marker, a tool sees None, expand gives it back absent")
def test_a_gap_nested_into_a_list_expands_back_absent():
    k = Kernel(Catalog(tools=[]))
    k["d"] = pd.DataFrame({"g": ["x"] * 3, "v": [1.0, np.nan, 3.0]})
    k["n"] = op("gather")[mod.collapse(by="g")](wf["d"][["g", "v"]])
    k["e"] = op("identity")[mod.expand(columns=["v"])](wf["n"])
    assert [r["v"][0] for r in cells(k, "e")] == ["known", "absent", "known"]
