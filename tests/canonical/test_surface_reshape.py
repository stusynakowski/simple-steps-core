"""Proposed spellings (roadmap step 1, awaiting the owner's yes; branch
phase4-proposed): pivot and melt in pandas' words, unpivot and fill in
core's, each opening into one of core's steps; checked against pandas."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical import Pick, to_text
from simple_steps_core.canonical.run import run
from simple_steps_core.canonical.surface import fill, melt, open_, pivot, unpivot
from simple_steps_core.canonical.table import Table
from simple_steps_core.canonical.types import schema_of

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402

LONG = pd.DataFrame({"who": ["a", "a", "b"], "when": ["am", "pm", "am"], "temp": [1.0, 2.0, 3.0]})
W = Pick("w")


def opened(w, frame):
    o = open_(w, {"w": schema_of(frame)}, "s")
    assert o.expression is not None, o.problems
    return o


def ran(w, frame):
    r = run(opened(w, frame).expression, {"w": Table.of(frame, id="W")}, "s")
    assert r.output is not None and not r.problems, r.problems
    return r.output.frame()


def test_each_opens_into_one_core_step():
    assert to_text(opened(pivot(W, index="who", columns="when", values="temp"), LONG).expression) == \
        'core.pivot[mod.calls.once()](table=wf["w"], rows="who", names_from="when", values_from="temp")'
    o = opened(melt(W, id_vars=["who"]), LONG)
    assert to_text(o.expression) == ('core.unpivot[mod.calls.once()](table=wf["w"], keep=["who"], '
                                     'names_to="variable", values_to="value")')
    assert any("pandas" in s for s in o.said)                       # its defaults, said
    assert to_text(opened(unpivot(W, keep=["who"], names_to="k", values_to="v"), LONG).expression) == \
        'core.unpivot[mod.calls.once()](table=wf["w"], keep=["who"], names_to="k", values_to="v")'
    assert to_text(opened(fill(W, columns=["temp"], direction="up"), LONG).expression) == \
        'core.fill[mod.calls.once()](table=wf["w"], columns=["temp"], direction="up")'


def test_pivot_and_melt_are_pandas():
    wide = ran(pivot(W, index="who", columns="when", values="temp"), LONG)
    theirs = LONG.pivot(index="who", columns="when", values="temp").reset_index()
    assert wide["who"].tolist() == theirs["who"].tolist()
    for c in ("am", "pm"):
        assert [v if v == v else None for v in wide[c]] == [v if v == v else None for v in theirs[c]]
    back = ran(melt(W, id_vars=["who"]), theirs.rename_axis(columns=None))
    pandas_back = pd.melt(theirs.rename_axis(columns=None), id_vars=["who"])
    key = lambda f: sorted(map(repr, f[["who", "variable", "value"]].astype(object).values.tolist()))  # noqa: E731
    assert key(back) == key(pandas_back)


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.lists(st.tuples(st.sampled_from("ab"), st.one_of(st.none(), st.integers(-5, 5).map(float))),
                min_size=1, max_size=8), st.sampled_from(["down", "up"]), st.booleans())
def test_fill_is_pandas(data, direction, grouped):
    f = pd.DataFrame(data, columns=["k", "x"]).astype({"x": float})
    by = {"by": ["k"]} if grouped else {}
    mine = ran(fill(W, columns=["x"], direction=direction, **by), f)["x"].tolist()
    s = f.groupby("k")["x"] if grouped else f["x"]
    theirs = (s.ffill() if direction == "down" else s.bfill()).tolist()
    assert [v if v == v else None for v in mine] == [v if v == v else None for v in theirs]
