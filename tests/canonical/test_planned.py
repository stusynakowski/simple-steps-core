"""Placeholders for what core means to build (owner, 2026-12-15: "a safe way
to say hey want to build this but we need to make sure it actually works";
simple_steps_core/planned.py).

A planned feature with a decided name stops where it will live, saying what
it is and when it comes, in Python and in a step's text alike; it never does
something else in its place, and never gets into a workflow. When one is
built, its entry says so and its stub goes: these tests fail while either is
left behind.
"""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core import planned
from simple_steps_core.canonical.components import Pick
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf

#: where each feature with a decided name lives
WHERE = {
    "k.handle": lambda: Kernel.handle,
    "mod.label": lambda: mod.label,
    "mod.output.label": lambda: mod.output.label,
    ".to_dict()": lambda: Pick.to_dict,
    ".to_frame()": lambda: Pick.to_frame,
    ".each()": lambda: Pick.each,
}

#: each, written in a step's text
WRITTEN = {
    "mod.label": 'f[mod.label(group="c")](wf["p"])',
    "mod.output.label": 'f[mod.map(), mod.output.label(group="c")](wf["p"]["x"])',
    ".to_dict()": 'f[mod.map()](wf["p"]["x"].to_dict())',
    ".to_frame()": 'f[mod.map()](wf["p"]["x"].to_frame())',
    ".each()": 'f[mod.map()](wf["p"]["x"].each())',
}


@simple_step_tool
def f(x: float) -> float:
    return x


def session():
    k = Kernel(tools=[f])
    w = k.workflow
    w["p"] = pd.DataFrame({"x": [1.0, 2.0]})
    return k, w


def test_every_stubbed_feature_has_a_place_and_every_place_a_feature():
    stubbed = {f.name for f in planned.FEATURES.values() if f.stub}
    assert stubbed == set(WHERE)


@pytest.mark.parametrize("name", sorted(WHERE))
def test_a_planned_feature_stops_where_it_will_live_saying_what_and_when(name):
    feature = planned.FEATURES[name]
    found = WHERE[name]()
    if feature.built:                         # built: the stub must be gone
        assert planned.is_stub(found) is None, f"{name} is built but its stub is still there"
        return
    assert planned.is_stub(found) == name
    with pytest.raises(planned.NotBuiltYet) as e:
        found(None)
    assert feature.what in str(e.value) and feature.arrives in str(e.value)


@pytest.mark.parametrize("name", sorted(WRITTEN))
def test_written_in_a_step_it_is_kept_invalid_saying_so_and_never_runs(name):
    """D52 (owner, 2026-12-21: a planned feature is kept, invalid, as any
    refusal): the step is kept as written, says what's planned and when."""
    if planned.FEATURES[name].built:
        pytest.skip("built")
    k, w = session()
    w["q"] = WRITTEN[name]
    st = w["q"].status
    assert st == "invalid" and "is planned, not built yet" in str(st.problems[0])
    assert w["q"].expression.written == WRITTEN[name]
    w.run()
    assert w["q"].status == "invalid" and w["p"].status == "completed"


def test_a_called_stub_on_the_kernel_says_so():
    k, w = session()
    with pytest.raises(planned.NotBuiltYet, match="k.handle is planned"):
        k.handle({"kind": "snapshot"})


def test_is_built_answers_for_listed_names_and_refuses_a_guess():
    assert planned.is_built("k.handle") is False
    with pytest.raises(KeyError, match="isn't a listed feature"):
        planned.is_built("k.hndle")


def test_an_unplanned_unknown_name_keeps_its_own_error():
    with pytest.raises(AttributeError, match="no shorthand 'labl'"):
        mod.labl(a=1)
    with pytest.raises(AttributeError):
        wf["p"]["x"].to_dct()


def test_only_a_decided_name_gets_a_stub():
    with pytest.raises(ValueError, match="no decided name"):
        planned.stub("set one cell")


def test_the_list_imports_nothing():
    import ast
    import inspect
    tree = ast.parse(inspect.getsource(planned))
    imported = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert imported <= {"__future__", "dataclasses", "typing"}
