"""The step object (cleanup.md §7, owner 2026-12-01: "no more contradictions"):
``w["f"]`` is a step of its workflow and a pick of it. Inside an expression
it's the reference; asked anything, it's the step: ``.data`` its values,
``.state`` one view of what is known about it, before and after it runs."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf


@simple_step_tool
def to_f(temp: float) -> float:
    return temp * 9 / 5 + 32


@simple_step_tool
def boom(temp: float) -> float:
    if temp > 20:
        raise ValueError("too hot")
    return temp


@simple_step_tool
def label(f: float) -> str:
    return "hot" if f > 80 else "cold"


def workflow():
    k = Kernel(tools=[to_f, boom, label])
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [10.0, 30.0, 20.0], "city": ["a", "b", "a"]})
    w["f"] = to_f[mod.map()](wf["p"]["temp"])
    return k, w


# ── A. the reference ────────────────────────────────────────────────────────
def test_a_step_and_its_pick_are_equal_by_address():
    k, w = workflow()
    assert w["p"] == wf["p"] and wf["p"] == w["p"]
    assert w["p"][0:2]["temp"] == wf["p"][0:2]["temp"]
    assert hash(w["p"]["temp"]) == hash(wf["p"]["temp"])
    assert w["p"]["temp"] != wf["p"]["city"]


def test_narrowing_a_step_keeps_the_step():
    k, w = workflow()
    x = w["p"][0:2]["temp"]
    assert x.data["temp"].tolist() == [10.0, 30.0]
    assert x.state.step == "completed"


@pytest.mark.parametrize("use", [list, len, lambda p: "temp" in p, iter])
def test_a_pick_is_never_iterated_it_says_how_to_read_it(use):
    k, w = workflow()
    for p in (w["p"], w["p"]["temp"], wf["p"]):
        with pytest.raises(TypeError, match=r"\.data"):
            use(p)


@pytest.mark.parametrize("op", [lambda p: p * 2, lambda p: 2 + p, lambda p: p > 3,
                                lambda p: p <= 3, lambda p: -p])
def test_operators_on_a_pick_are_refused_naming_the_fix(op):
    k, w = workflow()
    with pytest.raises(TypeError, match="a tool"):
        op(w["p"]["temp"])


# ── B. the step: .data and .state ───────────────────────────────────────────
def test_data_is_the_values_of_the_selection_and_none_before_a_run():
    k, w = workflow()
    assert w["f"].data is None
    w["f"].run()
    assert w["f"].data["f"].tolist() == [50.0, 86.0, 68.0]
    assert w["f"][1]["f"].data["f"].tolist() == [86.0]


def test_the_handle_has_one_way_in():
    k, w = workflow()
    for gone in ("table", "plan", "problems"):
        assert not hasattr(w["f"], gone), gone


def test_state_before_a_run_is_the_plan():
    k, w = workflow()
    s = w["f"].state
    assert s.step == "staged" and s.why is None
    assert [(c.name, c.type, c.certainty) for c in s.columns] == [("f", float, "declared")]
    assert (s.rows.at_least, s.rows.at_most) == (3, 3)
    assert s.grid["f"].tolist() == ["pending"] * 3          # rows known in advance: every cell pending
    assert s.counts == {"f": {"pending": 3}}


def test_state_after_a_run_is_its_cells():
    k, w = workflow()
    w["b"] = boom[mod.map()](wf["p"]["temp"])
    w["b"].run()
    s = w["b"].state
    assert s.step == "failed" and s.why == "1 of 3 cells failed: ValueError: too hot"
    assert s.grid["b"].tolist() == ["known", "failed", "known"]
    assert s.counts == {"b": {"known": 2, "failed": 1}}
    cell = s[1, "b"]
    assert (cell.state, cell.why, cell.came_from) == ("failed", "ValueError: too hot", ("p[1].temp",))
    failed = s.where("failed")
    assert failed[["row", "column", "why"]].values.tolist() == [[1, "b", "ValueError: too hot"]]


def test_state_of_a_selection_is_the_selections():
    k, w = workflow()
    w["b"] = boom[mod.map()](wf["p"]["temp"])
    w["b"].run()
    assert w["b"][0:1].state.counts == {"b": {"known": 1}}


def test_state_while_stale_shows_the_last_output_and_why():
    k, w = workflow()
    w["f"].run()
    w["p"] = pd.DataFrame({"temp": [11.0, 30.0, 20.0], "city": ["a", "b", "a"]})
    s = w["f"].state
    assert s.step == "stale" and s.why == "input 'p''s data changed"
    assert s.grid["f"].tolist() == ["known"] * 3
    assert w["f"].data["f"].tolist() == [50.0, 86.0, 68.0]


def test_state_of_an_invalid_step_says_its_problems():
    k, w = workflow()
    w["x"] = to_f[mod.map()](wf["p"]["nope"])
    s = w["x"].state
    assert s.step == "invalid" and [p.condition for p in s.problems] == ["C2"]
    assert s.grid is None


# ── C. step states read off the cells and the inputs ────────────────────────
def test_blocked_cells_make_the_step_failed_saying_why():
    k, w = workflow()
    w["b"] = boom[mod.map()](wf["p"]["temp"])
    w["l"] = label[mod.map()](f=wf["b"]["b"])
    w["l"].run()
    s = w["l"].state
    assert s.step == "failed"
    assert s.why == "1 of 3 cells blocked: input 'b' failed (f)"


def test_an_invalid_input_makes_its_reader_invalid_and_running_it_never_crashes():
    k = Kernel(tools=[to_f, label])
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [float(i) for i in range(2000)]})      # only in memory: RW1
    w["f"] = to_f[mod.map()](wf["p"]["temp"])
    w["l"] = label[mod.map()](f=wf["f"]["f"])
    s = w["l"].state
    assert s.step == "invalid" and s.why == "input 'f' is invalid"
    assert w["l"].run().state == "invalid"


# ── D. a pick assigned as a step: the linked copy (blocks.md §1) ────────────
def test_a_pick_assigned_as_a_step_is_a_linked_copy():
    k, w = workflow()
    w["g"] = w["p"][0:2]["temp"]
    assert w["g"].text.startswith("core.take[")
    assert w["g"].said and "linked copy" in w["g"].said[0]
    w["g"].run()
    assert w["g"].data["temp"].tolist() == [10.0, 30.0]
    w["p"] = pd.DataFrame({"temp": [12.0, 30.0, 20.0], "city": ["a", "b", "a"]})
    w["g"].run()
    assert w["g"].data["temp"].tolist() == [12.0, 30.0]
