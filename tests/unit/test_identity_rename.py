"""A step's identity (D44) and a rename keeping its runs (D46; direction.md
piece 5a): the log and the runs are filed by identity, so a rename keeps
the step's history and what it shows; a new step under an old name is new."""
from __future__ import annotations

import pandas as pd

from simple_steps_core.canonical.saving import load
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
    return k, w


def test_identity_is_given_once():
    k, w = session()
    assert w["p"].identity == "s1" and w["f"].identity == "s2"
    w["f"] = 'to_f[mod.map()](temp=wf["p"][0:2]["temp"])'
    assert w["f"].identity == "s2"                              # a set changes the step, not who it is


def test_a_rename_keeps_the_runs_and_the_history():
    k, w = session()
    w["f"].run()
    before = w["f"].data.sheet["f"].tolist()
    w.rename("f", "g")
    g = w["g"]
    assert g.identity == "s2"
    assert g.status == "failed"                                 # as it was: nothing re-run
    assert g.data.sheet["g"].tolist() == before                 # its column now named g
    assert [e.kind for e in g.history] == ["set", "output", "rename"]
    assert g.history[-1].detail == "w.rename('f', 'g')"
    assert [e.current for e in g.history if e.kind == "output"] == [True]      # one run, still shown


def test_a_rename_runs_nothing():
    k, w = session()
    w["f"].run()
    runs = len(list(k.store.all()))
    w.rename("f", "g")
    w["g"].run()                                                # current already: no call
    assert [e.kind for e in w["g"].history].count("output") == 1
    assert len(list(k.store.all())) == runs + 1                 # the refiled copy, no new run


def test_a_new_step_under_an_old_name_is_new():
    k, w = session()
    w["f"].run()
    w.remove("f")
    w["f"] = 'to_f[mod.map()](temp=wf["p"]["temp"])'
    assert w["f"].identity == "s3"
    h = w["f"].history                                          # its own: s2's set and run aren't in it
    assert [e.kind for e in h] == ["set", "output"]
    # the same expression and inputs: s2's result is reused (the run key), and said
    assert w["f"].status == "failed" and "reused: made by s2" in h[-1].detail
    w["f"] = 'to_f[mod.map()](temp=wf["p"][0:2]["temp"])'
    assert w["f"].status == "staged"                            # different work: nothing to reuse


def test_identities_are_saved(tmp_path):
    k, w = session()
    w["f"].run()
    w.rename("f", "g")
    k.save(tmp_path)
    loaded = load(tmp_path, tools=[to_f]).workflow
    assert loaded["g"].identity == "s2" and loaded["g"].status == "failed"
    assert [e.kind for e in loaded["g"].history] == ["set", "output", "rename"]
    loaded["h"] = 'to_f[mod.map()](temp=wf["p"]["temp"])'
    assert loaded["h"].identity == "s3"                         # never reused after loading


def test_a_rename_keeps_the_runs_of_a_step_reading_a_step():
    k, w = session()
    w["g"] = 'to_f[mod.map()](temp=wf["p"]["temp"])'
    w.run()
    w["h"] = 'to_f[mod.map()](temp=wf["f"]["f"])'
    w["h"].run()
    before = w["h"].data.sheet["h"].tolist()
    w.rename("h", "j")
    assert w["j"].status == w["f"].status == "failed"            # reads a step: still kept
    assert w["j"].data.sheet["j"].tolist() == before
