"""The step object (cleanup.md §7, owner 2026-12-01: "no more contradictions"):
``w["f"]`` is a step of its workflow and a pick of it. Inside an expression
it's the reference; asked anything, it's the step: ``.data`` its values,
``.status`` how it is, before and after it runs (D62: one way to ask)."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.canonical.markers import Pending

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
    assert x.data.sheet["temp"].tolist() == [10.0, 30.0]
    assert x.status == "completed"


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


# ── B. the step: .data and .status───────────────────────────────────────────
def test_data_is_the_values_of_the_selection_and_pending_before_a_run():
    from simple_steps_core.canonical.markers import Pending
    k, w = workflow()
    assert w["f"].data.sheet["f"].tolist() == [Pending()] * 3
    w["f"].run()
    assert w["f"].data.sheet["f"].tolist() == [50.0, 86.0, 68.0]
    assert w["f"][1]["f"].data.sheet["f"].tolist() == [86.0]


def test_the_handle_has_one_way_in():
    k, w = workflow()
    for gone in ("table", "plan", "problems"):
        assert not hasattr(w["f"], gone), gone


def test_before_a_run_the_data_is_the_plan():
    k, w = workflow()
    st, d = w["f"].status, w["f"].data
    assert st == "staged" and st.why is None
    cols = d.ledger.columns
    assert cols[["column", "type", "certainty"]].values.tolist() == [["f", "float", "declared"]]
    assert d.ledger.rows["exists"].tolist() == ["yes"] * 3      # rows known in advance
    assert d.ledger.cells["state"].tolist() == ["pending"] * 3  # every cell pending


def test_after_a_run_the_data_is_its_cells():
    k, w = workflow()
    w["b"] = boom[mod.map()](wf["p"]["temp"])
    w["b"].run()
    st, d = w["b"].status, w["b"].data
    assert st == "failed" and st.why == "1 of 3 cells failed: ValueError: too hot"
    assert d.ledger.cells[["row", "column", "state", "why"]].values.tolist() == \
        [[1, "b", "failed", "ValueError: too hot"]]
    cell = d.cell(1, "b")
    assert (cell.state, cell.why, cell.sources) == ("failed", "ValueError: too hot", ("p[1].temp",))
    assert cell.came_from["p"].sheet["temp"].tolist() == [30.0]
    assert len(d.where(state="failed").sheet) == 1             # the one row holding it


def test_the_data_of_a_selection_is_the_selections():
    k, w = workflow()
    w["b"] = boom[mod.map()](wf["p"]["temp"])
    w["b"].run()
    assert w["b"][0:1].data.ledger.cells.empty               # its one cell is known


def test_while_stale_the_data_is_the_last_output_and_the_status_says_why():
    k, w = workflow()
    w["f"].run()
    w["p"] = pd.DataFrame({"temp": [11.0, 30.0, 20.0], "city": ["a", "b", "a"]})
    st = w["f"].status
    assert st == "stale" and st.why == "input 'p''s data changed"
    assert w["f"].data.ledger.cells.empty
    assert w["f"].data.sheet["f"].tolist() == [50.0, 86.0, 68.0]


def test_an_invalid_step_says_its_problems_and_has_no_cells():
    k, w = workflow()
    w["x"] = to_f[mod.map()](wf["p"]["nope"])
    st = w["x"].status
    assert st == "invalid" and [p.condition for p in st.problems] == ["C2"]
    assert w["x"].data.sheet.empty


# ── C. step states read off the cells and the inputs ────────────────────────
def test_blocked_cells_make_the_step_failed_saying_why():
    k, w = workflow()
    w["b"] = boom[mod.map()](wf["p"]["temp"])
    w["l"] = label[mod.map()](f=wf["b"]["b"])
    w["l"].run()
    st = w["l"].status
    assert st == "failed"
    assert st.why == "1 of 3 cells blocked: input 'b' failed (f)"


def test_an_invalid_input_makes_its_reader_invalid_and_running_it_never_crashes():
    k = Kernel(tools=[to_f, label])
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [float(i) for i in range(2000)]})      # only in memory: RW1
    w["f"] = to_f[mod.map()](wf["p"]["temp"])
    w["l"] = label[mod.map()](f=wf["f"]["f"])
    st = w["l"].status
    assert st == "invalid" and st.why == "input 'f' is invalid"
    assert w["l"].run() == "invalid"


# ── D. a pick assigned as a step: the linked copy (blocks.md §1) ────────────
def test_a_pick_assigned_as_a_step_is_a_linked_copy():
    k, w = workflow()
    w["g"] = w["p"][0:2]["temp"]
    assert w["g"].expression.text.startswith("core.take[")
    assert w["g"].expression.said and "linked copy" in w["g"].expression.said[0]
    w["g"].run()
    assert w["g"].data.sheet["temp"].tolist() == [10.0, 30.0]
    w["p"] = pd.DataFrame({"temp": [12.0, 30.0, 20.0], "city": ["a", "b", "a"]})
    w["g"].run()
    assert w["g"].data.sheet["temp"].tolist() == [12.0, 30.0]


# ── one way in (owner, 2026-12-01: "that is a problem, so we need to fix that") ──
def test_a_step_is_asked_about_through_the_step_only():
    k, w = workflow()
    for getter in ("text", "plan", "state", "table", "expression", "run", "steps"):
        assert not hasattr(k, getter), f"the kernel still answers {getter}"
    for getter in ("text", "plan", "problems", "said"):
        assert not hasattr(w, getter), f"the workflow still answers {getter}"
    for gone in ("text", "recipe", "said", "table", "plan", "problems"):
        assert not hasattr(w["f"], gone), f"the step answers {gone} outside its concerns"


def test_expression_is_what_the_step_does():
    k, w = workflow()
    e = w["f"].expression
    assert e.text == 'to_f[mod.calls.each_row(), mod.output.place("row")](temp=wf["p"]["temp"])'
    assert repr(e) == str(e) == e.text
    assert e.written == 'to_f[mod.map()](wf["p"]["temp"])'
    assert e.said == ('temp ← wf["p"]["temp"], by position',)
    assert e.reads == ("p",) and e.tool.name == "to_f"
    assert [m.word for m in e.modifiers] == ["each_row", "place"]
    assert list(e.arguments) == ["temp"] and e.arguments["temp"].step == "p"


def test_an_expression_assigned_is_copied():
    k, w = workflow()
    w["g"] = w["f"].expression
    assert w["g"].expression.text == w["f"].expression.text
    w["g"].run()
    assert w["g"].status == "completed"


def test_history_is_what_happened_to_the_step():
    k, w = workflow()
    w["f"].run()
    w["f"] = to_f[mod.map()](wf["p"][0:2]["temp"])
    w["f"].run()
    h = w["f"].history
    assert [e.kind for e in h] == ["set", "output", "set", "output"]        # in order (5a)
    assert [e.current for e in h if e.kind == "output"] == [False, True]


# ── clear and refresh (owner, 2026-12-01: "a method to clear the data (refresh and rerun)") ──
def counting():
    calls = []

    @simple_step_tool
    def read_sensor(n: int) -> float:
        calls.append(n)
        return float(len(calls))                # a different answer each call: the world changed

    k = Kernel(tools=[read_sensor, to_f])
    w = k.workflow
    w["s"] = read_sensor[mod.calls.once()](n=1)
    w["f"] = to_f[mod.map()](temp=wf["s"]["s"])
    return k, w, calls


def test_run_returns_the_steps_status():
    k, w = workflow()
    st = w["f"].run()
    assert st == "completed" and st.step == "f" and w["f"].data.ledger.cells.empty


def test_clear_hides_its_outputs_and_runs_nothing():
    k, w, calls = counting()
    w["f"].run()
    w["s"].clear()
    assert w["s"].status == "staged"
    assert all(v == Pending() for v in w["s"].data.sheet["s"])
    # hidden, not dropped (D44): its history still has the run, and the clear
    assert [e.kind for e in w["s"].history] == ["set", "output", "clear"]
    assert not w["s"].data.ledger.runs["current"].any()
    assert w["f"].status == "stale" and w["f"].status.why == "input 's' isn't current"
    assert calls == [1]


def test_refresh_calls_the_tool_again_though_nothing_in_its_recipe_changed():
    k, w, calls = counting()
    w["f"].run()
    assert w["s"].run() == "completed" and calls == [1]       # current: not called again
    assert w["s"].refresh() == "completed" and calls == [1, 1]
    assert w["s"].data.sheet["s"].tolist() == [2.0]
    assert w["f"].status == "stale"                             # its input's data changed
    assert w["f"].run() == "completed"
    assert w["f"].data.sheet["f"].tolist() == [35.6]


def test_clear_lifts_a_kept_refusal():
    from simple_steps_core.lang import join
    k = Kernel()
    w = k.workflow
    w["p"] = pd.DataFrame({"w": [1.0, 2.0, 3.0], "city": ["a", "b", "a"]})
    w["q"] = pd.DataFrame({"city": ["a", "b"], "pop": [1, 2]})
    w["j"] = join(wf["p"], wf["q"], on="city")
    assert w["j"].run() == "invalid"
    w["j"].clear()
    assert w["j"].status == "staged"


def test_a_data_step_has_nothing_to_clear_its_values_are_its_recipe():
    k, w = workflow()
    with pytest.raises(ValueError, match="assign new data"):
        w["p"].clear()
