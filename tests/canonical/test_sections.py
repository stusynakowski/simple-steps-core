"""Sections (sections.md; the app's M6; owner, 2026-11-30 and 2026-12-01):
consecutive steps run and shown as one, methods of the workflow, kept valid
through every edit; a section's run uses what's there, said."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402


def members(w):
    """Each section's steps, by name: what tests compare."""
    return {n: list(s.steps) for n, s in w.sections.items()}

CALLS: list[int] = []


@simple_step_tool
def double(n: int) -> int:
    CALLS.append(n)
    return 2 * n


def five():
    k = Kernel(tools=[double])
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1]})
    for a, b in (("a", "p"), ("b", "a"), ("c", "b"), ("d", "c")):
        w[a] = double[mod.calls.each_row(), mod.output.place("row")](n=wf[b][b if b != "p" else "n"])
    return k, w


def test_a_section_is_consecutive_steps_one_section_each():
    k, w = five()
    w.section("clean", first="a", last="c")
    assert members(w) == {"clean": ["a", "b", "c"]} and w.section_of("b") == "clean"
    with pytest.raises(ValueError, match="'c' is already in section 'clean'"):
        w.section("other", first="c", last="d")
    with pytest.raises(ValueError, match="first after last"):
        w.section("back", first="d", last="b")
    w.section("clean", first="b", last="c")                         # a name again replaces it
    assert members(w) == {"clean": ["b", "c"]}
    w.rename_section("clean", "tidy")
    w.unsection("tidy")
    assert members(w) == {} and w.steps == ("p", "a", "b", "c", "d")
    assert w.history["kind"].tolist()[-4:] == ["section", "section", "rename_section", "unsection"]


def test_kept_valid_through_every_edit():
    k, w = five()
    w.section("s", first="a", last="c")
    w.insert(2, "x", pd.DataFrame({"n": [5]}))                        # between a and b: joins
    assert list(w.sections["s"].steps) == ["a", "x", "b", "c"]
    w.insert(5, "y", pd.DataFrame({"n": [6]}))                        # just after the last: doesn't
    assert list(w.sections["s"].steps) == ["a", "x", "b", "c"]
    w.move("x", 0)                                                   # out: leaves
    assert list(w.sections["s"].steps) == ["a", "b", "c"]
    w.move("y", 4)                                                   # in, between b and c: joins
    assert list(w.sections["s"].steps) == ["a", "b", "y", "c"]
    w.move("y", 4)                                                   # the same place: stays (owner)
    assert list(w.sections["s"].steps) == ["a", "b", "y", "c"]
    w.rename("y", "yy")
    assert list(w.sections["s"].steps) == ["a", "b", "yy", "c"]
    w.remove("yy")
    assert list(w.sections["s"].steps) == ["a", "b", "c"]


def test_removing_its_last_step_removes_it_and_says_so():
    k = Kernel(tools=[double])
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1]})
    w["a"] = pd.DataFrame({"n": [2]})
    w.section("one", first="a", last="a")
    w.remove("a")
    assert members(w) == {} and any("section 'one'" in s for s in w.history.iloc[-1]["said"])


def test_a_section_runs_only_its_steps_and_uses_what_s_there():
    k, w = five()
    w.section("s", first="c", last="d")
    ran = w.sections["s"].run()
    assert ran["c"] == "staged" and "'b'" in ran["c"].why                   # its input never ran
    k._run("b")
    CALLS.clear()
    ran = w.sections["s"].run()
    assert {s.step: str(s) for s in ran.statuses} == {"c": "completed", "d": "completed"}
    assert len(CALLS) == 2                                                   # only its own steps
    w["p"] = pd.DataFrame({"n": [7]})                                        # b is stale now
    ran = w.sections["s"].run()
    assert any("'b'" in x and "stale" in x for x in ran["c"].warnings)      # read as it is, said
    assert w.sections["s"].status == "stale"


def test_a_section_s_status_is_one_big_step():
    k, w = five()
    w.section("s", first="a", last="b")
    st0 = w.sections["s"].status
    assert (st0, st0.needs_run, st0.ends_with) == ("staged", ("a", "b"), "b")
    k._run("b")
    st1 = w.sections["s"].status
    assert (st1, st1.needs_run, st1.ends_with, st1.why) == ("completed", (), "b", None)


def test_sections_are_saved(tmp_path):
    k, w = five()
    w.section("s", first="a", last="c")
    k.save(tmp_path)
    assert members(Kernel.load(tmp_path, tools=[double]).workflow) == {"s": ["a", "b", "c"]}


edit = st.one_of(
    st.tuples(st.just("insert"), st.integers(0, 7), st.sampled_from(["x", "y", "z"])),
    st.tuples(st.just("move"), st.sampled_from(list("pabcdxyz")), st.integers(-4, 4)),
    st.tuples(st.just("remove"), st.sampled_from(list("pabcdxyz"))),
    st.tuples(st.just("rename"), st.sampled_from(list("pabcdxyz")), st.sampled_from(["q", "r"])),
    st.tuples(st.just("section"), st.sampled_from(["s", "t"]), st.sampled_from(list("pabcdxyz")),
              st.sampled_from(list("pabcdxyz"))))


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.lists(edit, max_size=8))
def test_any_edits_keep_every_section_consecutive_and_each_step_in_one(edits):
    k, w = five()
    for e in edits:
        try:
            if e[0] == "insert":
                w.insert(e[1], e[2], pd.DataFrame({"n": [1]}))
            elif e[0] == "move":
                w.move(e[1], e[2])
            elif e[0] == "remove":
                w.remove(e[1], force=True)
            elif e[0] == "rename":
                w.rename(e[1], e[2])
            else:
                w.section(e[1], first=e[2], last=e[3])
        except (ValueError, KeyError, IndexError):
            pass
        order = list(w.steps)
        seen = set()
        for name, section in w.sections.items():
            steps = section.steps
            assert steps, name
            at = [order.index(m) for m in steps]
            assert at == list(range(at[0], at[0] + len(at))), (name, steps, order)
            assert not seen & set(steps)
            seen |= set(steps)
