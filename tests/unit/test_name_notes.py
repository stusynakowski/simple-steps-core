"""Step.name and Step.notes (direction.md piece 3): the name is the label;
notes are the owner's markdown, a recorded change that follows the step
through a rename, is saved with it, and never touches what it runs."""
from __future__ import annotations

import dataclasses

import pandas as pd
import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.canonical.saving import load
from simple_steps_core.lang import Catalog, simple_step_tool


@simple_step_tool
def to_f(temp: float) -> float:
    """Celsius to Fahrenheit."""
    return temp * 9 / 5 + 32


def session():
    k = Kernel(Catalog(tools=[to_f]))
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [10.0, 20.0]})
    w["f"] = 'to_f[mod.map()](temp=wf["p"]["temp"])'
    return k, w


def test_name_and_notes():
    k, w = session()
    f = w["f"]
    assert f.name == "f" == f.step and f.notes == ""
    before = w.version
    f.notes = "Converts the ward's readings."
    assert w["f"].notes == "Converts the ward's readings."
    last = w.log_since(0)[-1]
    assert (last.kind, last.step, last.version) == ("notes", "f", before + 1)


def test_notes_follow_a_rename():
    k, w = session()
    w["f"].notes = "mine"
    w.rename("f", "g")
    assert w["g"].notes == "mine" and w["g"].name == "g"


def test_notes_never_touch_what_runs():
    k, w = session()
    w["f"].run()
    key = k._run_key("f")
    w["f"].notes = "changed"
    assert k._run_key("f") == key and w["f"].status == "completed"


def test_notes_are_saved(tmp_path):
    k, w = session()
    w["f"].notes = "# heading\nkept"
    k.save(tmp_path)
    assert load(tmp_path, tools=[to_f]).workflow["f"].notes == "# heading\nkept"


def test_notes_are_text_and_the_rest_stays_read_only():
    k, w = session()
    with pytest.raises(TypeError, match="notes are text"):
        w["f"].notes = 3
    with pytest.raises(dataclasses.FrozenInstanceError):
        w["f"].step = "x"
