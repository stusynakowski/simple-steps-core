"""copy (owner, 2026-12-01: "yes" to its design, roadmap step 1): lineage
made data. core.take's lineage=["p"] adds a column p_row, each row's row
number in p, traced through lineage as row["p"] reads it; none or several
there: a gap, said. copy(wf["f"], rows_in="p") opens into it."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.canonical import Pick, Tool, core, mod, to_text
from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.canonical.workflow import Workflow
from simple_steps_core.canonical.surface import copy, join, open_
from simple_steps_core.canonical.types import schema_of

P = pd.DataFrame({"k": ["a", "b", "a", "c"], "x": [1.0, 2.0, 3.0, 4.0], "name": ["a", "c", "d-x", "e"]})


def hot(x: float) -> bool:
    return x > 1


def parts(name: str) -> list[str]:
    return name.split("-")


def kernel():
    k = Kernel(tools=[hot, parts])
    k.workflow["p"] = P
    k.workflow["f"] = Tool.of(hot)[mod.calls.each_row(), mod.output.keep_if()](x=Pick("p", columns="x"))
    k.workflow["e"] = Tool.of(parts)[mod.calls.each_row(), mod.output.unnest(into="rows"),
                            mod.output.keep_input()](name=Pick("f", columns="name"))
    return k


def test_copy_opens_into_take_with_lineage():
    o = open_(copy(Pick("f"), rows_in="p"), {"f": schema_of(P)}, "s")
    assert to_text(o.expression) == 'core.take[mod.calls.once()](table=wf["f"], lineage=["p"])'


def test_each_row_its_row_number_there_through_lineage():
    k = kernel()
    k.workflow["c"] = copy(Pick("e"), rows_in=["p", "f"])
    k._run("c")
    out = k._table("c").frame()
    assert out["p_row"].tolist() == [1, 2, 2, 3]        # f kept rows 1, 2, 3 of p; row 2 split in two
    assert out["f_row"].tolist() == [0, 1, 1, 2]
    assert list(out.columns[-2:]) == ["p_row", "f_row"]
    assert k._planned("c").schema.names == tuple(out.columns)


def test_none_or_several_there_is_a_gap_said():
    k = kernel()
    k.workflow["q"] = pd.DataFrame({"k": ["a", "b"], "beds": [3, 4]})
    k.workflow["j"] = join(Pick("p"), Pick("q"), on="k", expect="many_to_one")
    k.workflow["c"] = copy(Pick("j"), rows_in=["p", "f"])         # back through the join's side; f isn't back there
    k._run("c")
    out = k._table("c").frame()
    assert out["p_row"].tolist() == [0, 1, 2]
    assert out["f_row"].isna().all()
    assert any("f_row" in w and "gap" in w for w in k._state("c").warnings)


def test_a_change_upstream_makes_it_stale():
    k = kernel()
    k.workflow["c"] = copy(Pick("f"), rows_in="p")
    k._run("c")
    k.workflow["p"] = P.iloc[1:].reset_index(drop=True)
    assert k._state("c").state == "stale"


def test_refusals():
    k = kernel()
    k.workflow["c"] = core.take[mod.calls.once()](table=Pick("f"), lineage=["nope"])
    assert any(p.condition == "TK28" for p in k._planned("c").problems + tuple(
        p for p in (k._run("c").problems or ())))
    k.workflow["d"] = core.take[mod.calls.once()](table=Pick("f"), lineage=["p"])
    k.workflow["d2"] = copy(Pick("d"), rows_in="p")               # d already has p_row
    assert [p.condition for p in k._planned("d2").problems] == ["TK29"]
    with pytest.raises(TypeError, match="rows_in"):
        copy(Pick("f"), rows_in=[])


import sys  # noqa: E402
from pathlib import Path  # noqa: E402

from hypothesis import given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.lists(st.integers(-5, 5).map(float), min_size=1, max_size=8), st.integers(-5, 5))
def test_p_row_is_pandas_index_after_a_filter(xs, cut):
    def over(x: float) -> bool:
        return x > cut
    k = Kernel(tools=[over])
    f = pd.DataFrame({"x": xs})
    k.workflow["p"] = f
    k.workflow["f"] = Tool.of(over)[mod.calls.each_row(), mod.output.keep_if()](x=Pick("p", columns="x"))
    k.workflow["c"] = copy(Pick("f"), rows_in="p")
    k._run("c")
    assert k._table("c").frame()["p_row"].tolist() == f.index[f["x"] > cut].tolist()
