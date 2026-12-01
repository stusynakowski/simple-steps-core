"""Saving a session as a folder, and loading it (saving.md's promises, on
the new core)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical.kernel import Kernel

from simple_steps_core.canonical.workflow import Workflow
from simple_steps_core.canonical.kernel import data_version

sys.path.insert(0, str(Path(__file__).parent))
from test_canonical_kernel import EXPRS, F, kernel, mean, to_f  # noqa: E402
from test_text import EXAMPLES_N  # noqa: E402

CALLS: list = []


def counted(temp_c: float) -> float:
    CALLS.append(temp_c)
    return temp_c + 1


def same(k: Kernel, k2: Kernel) -> None:
    assert k.workflow.steps == k2.workflow.steps
    for n in k.workflow.steps:
        assert (k._state(n).state, k._state(n).reason) == (k2._state(n).state, k2._state(n).reason), n
        assert k._text(n) == k2._text(n), n
        a, b = k._table(n), k2._table(n)
        assert (a is None) == (b is None) and (a is None or data_version(a) == data_version(b)), n


def test_a_save_is_exact_values_ids_states_lineage(tmp_path):
    k = Kernel(tools=[to_f])
    k.workflow["p"] = pd.DataFrame({"name": ["Ann", "Bob"], "t": [10.0, 200.0],
                           "n": pd.array([1, None], dtype="Int64"),
                           "mixed": pd.Series([1, (1, "a")], dtype=object),
                           "arr": pd.Series([np.arange(3, dtype="int16"), None], dtype=object),
                           "when": pd.to_datetime(["2026-01-01", None])})
    k.workflow["f"] = 'to_f[mod.calls.each_row(), mod.output.keep_input()](temp_c=wf["p"]["t"])'
    assert k._state("p").state == "invalid"          # only in memory (D16): saved first, then read
    assert k.save(tmp_path) == []
    k._run("f")
    assert k.save(tmp_path) == []
    k2 = Kernel.load(tmp_path, tools=[to_f])
    same(k, k2)
    o = k2._table("f")
    assert o.came_from(o.cell(0, "f")) == k._table("f").came_from(k._table("f").cell(0, "f"))
    assert o.state(o.cell(1, "f")).reason == "ValueError: too hot"
    arr = k2._table("p").frame()["arr"][0]
    assert arr.dtype == np.int16 and arr.tolist() == [0, 1, 2]


def test_loading_runs_nothing(tmp_path):
    k = Kernel(tools=[counted])
    k.workflow["p"] = pd.DataFrame({"t": [1.0, 2.0]})
    k.workflow["f"] = 'counted[mod.calls.each_row()](temp_c=wf["p"]["t"])'
    k._run("f")
    k.save(tmp_path)
    n = len(CALLS)
    k2 = Kernel.load(tmp_path, tools=[counted])
    assert k2._state("f").state == "completed" and len(CALLS) == n


def test_what_cant_be_kept_is_reported_never_silent(tmp_path):
    class Thing:
        pass
    k = Kernel()
    k.workflow["p"] = pd.DataFrame({"a": [1, 2], "obj": pd.Series([Thing(), Thing()], dtype=object)})
    report = k.save(tmp_path)
    assert report and "Thing" in json.dumps(report)
    k2 = Kernel.load(tmp_path)
    t = k2._table("p")
    assert t.state(t.cell(0, "obj")).state == "invalid" and "couldn't be saved" in t.state(t.cell(0, "obj")).reason
    assert t.frame()["a"].tolist() == [1, 2]


def test_a_tool_that_changed_makes_its_steps_stale_on_load(tmp_path):
    k = Kernel(tools=[to_f])
    k.workflow["p"] = pd.DataFrame({"t": [1.0]})
    k.workflow["f"] = 'to_f[mod.calls.each_row()](temp_c=wf["p"]["t"])'
    k._run("f")
    k.save(tmp_path)

    from simple_steps_core.canonical import Tool

    def changed(temp_c: float) -> float:                      # a new version of to_f
        return temp_c
    assert Kernel.load(tmp_path, tools=[Tool.of(changed, name="to_f")])._state("f").reason == \
        "its tool changed"


@settings(max_examples=max(EXAMPLES_N // 4, 25), deadline=None,
          suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(st.lists(st.one_of(
    st.tuples(st.just("expr"), st.sampled_from(["f", "g"]), st.sampled_from(EXPRS)),
    st.tuples(st.just("set"), st.integers(0, 2), st.sampled_from([5.0, 500.0])),
    st.tuples(st.just("insert"), st.integers(0, 3), st.just(1.0)),
    st.tuples(st.just("run"), st.sampled_from(["f", "g"]), st.just(0.0))), max_size=8))
def test_any_session_saved_then_loaded_is_the_same_session(tmp_path, actions):
    import tempfile
    k = kernel()
    k.workflow["f"], k.workflow["g"] = F, F
    for kind, a, b in actions:
        if kind == "expr":
            k.workflow[a] = b
        elif kind == "set":
            k.workflow.edit("p", lambda t: t.set_value(min(a, len(t) - 1), "t", b))
        elif kind == "insert":
            k.workflow.edit("p", lambda t: t.insert_rows(min(a, len(t)), pd.DataFrame({"name": ["N"], "t": [b]})))
        else:
            k._run(a)
    with tempfile.TemporaryDirectory() as d:
        assert k.save(d) == []
        same(k, Kernel.load(d, tools=[to_f, mean]))
