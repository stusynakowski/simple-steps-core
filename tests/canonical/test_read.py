"""read (app-surface.md §8, piece 2): shorthand and longhand, by Python's
grammar, never run, building exactly what Python builds for the same line.
The parity property: read(text) == eval(text) with core's names in scope, or
both refuse."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import simple_steps_core.canonical as C
from simple_steps_core.canonical import TextError, Tool, from_text, to_text
from simple_steps_core.canonical.rows import cols, row
from simple_steps_core.canonical.surface import (copy, cross, fill, join, load_table, melt, open_, pivot,
                                                 read, stack, unpivot, zip_)
from simple_steps_core.canonical.types import schema_of

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402


def to_f(temp: float, offset: float = 0.0) -> float:
    return temp + offset


def add_up(xs: list[float]) -> float:
    return float(sum(xs))


def parts(name: str) -> list[str]:
    return name.split("-")


TOOLS = [Tool.of(f) for f in (to_f, add_up, parts)]
NAMES = {"mod": C.mod, "wf": C.wf, "res": C.res, "cols": cols, "row": row, "core": C.core,
         "group": C.group, "window": C.window, "key": C.key, "join": join, "stack": stack,
         "zip_": zip_, "cross": cross, "load_table": load_table, "pivot": pivot, "melt": melt,
         "unpivot": unpivot, "fill": fill, "copy": copy, **{t.name: t for t in TOOLS}}


def same(text: str):
    try:
        python = eval(text, dict(NAMES))
    except (TypeError, ValueError, AttributeError) as e:
        with pytest.raises(TextError):
            read(text, TOOLS)
        return e
    from simple_steps_core.canonical.components import Expression
    from simple_steps_core.canonical.surface import Computed, Packed, TableWritten, Written
    if not isinstance(python, (Expression, Written, TableWritten, Computed, Packed)):
        with pytest.raises(TextError, match="a step has brackets"):  # a plain call ran (D1): not a step
            read(text, TOOLS)
        return python
    assert read(text, TOOLS) == python, text
    return python


EXAMPLES = [
    'to_f[mod.map()](wf["p"])',
    'to_f[mod.map()](wf["p"]["temp"], offset=1.0)',
    'to_f[mod.map(), mod.retry(times=2), mod.name("t")](wf["p"])',
    'add_up[mod.collapse(by="ward")](wf["p"])',
    'to_f[mod.calls.each_row(), mod.output.place("row")](temp=wf["p"]["temp"])',      # longhand
    'to_f[mod.map(), mod.output.keep_input()](wf["p"])',                                # mixed
    'to_f[mod.map()](wf["p"]["temp"], offset=wf["p"]["temp"].sum(by="ward"))',
    'add_up[mod.map()](xs=wf["p"]["temp"].tolist(window=2))',
    'wf["p"]["temp"].cumsum(by="ward")',
    'mod.drop(columns=["name"])(wf["p"])',
    'join(wf["p"], wf["q"], on="ward", how="left")',
    'copy(wf["f"], rows_in=["p", "q"])',
    'pivot(wf["w"], index="who", columns="when", values="temp")',
    'load_table("x.csv")',
    'parts[mod.auto()](wf["p"])',
    'to_f[mod.rolling(3, by="ward")](wf["p"]["temp"])',
    'core.take[mod.calls.once()](table=wf["p"][cols["temp"] > 1], sort=["temp"])',
]


@pytest.mark.parametrize("text", EXAMPLES)
def test_each_reads_as_python_builds_it(text):
    assert not isinstance(same(text), Exception)


def test_never_run_and_refused_naming_where():
    for text, where in (('to_f[mod.map()](wf["p"], __import__("os"))', 25),
                        ('nope[mod.map()](wf["p"])', 0), ('wf["p"]["x"].explode()', 0)):
        with pytest.raises(TextError) as e:
            read(text, TOOLS)
        assert e.value.column == where, (text, e.value.column, str(e.value))


def test_longhand_reads_as_from_text_does():
    s = {"p": schema_of(pd.DataFrame({"temp": [1.0], "ward": ["a"], "name": ["a"], "xs": [1.0]}))}
    for text in EXAMPLES[:5]:
        e = open_(read(text, TOOLS), s, "s").expression
        assert read(to_text(e), TOOLS) == from_text(to_text(e), TOOLS) == e


# ── the parity property ──────────────────────────────────────────────────────
pick = st.builds(lambda step, r, c: f'wf["{step}"]{r}{c}', st.sampled_from("pq"),
                 st.sampled_from(["", "[0]", "[1:3]", '[cols["temp"] > 1]', "[[0, 2]]"]),
                 st.sampled_from(["", '["temp"]', '["ward"]', '[["temp", "ward"]]']))
literal = st.sampled_from(["1", "1.0", "-2", '"a"', "None", "True", "[1, 2]", '{"a": 1}'])
method = st.builds(lambda p, m, a: f'{p}.{m}({a})', pick,
                   st.sampled_from(["sum", "mean", "min", "max", "count", "cumsum", "rank", "shift",
                                    "tolist", "explode"]),
                   st.sampled_from(["", 'by="ward"', "window=2", "2", 'by="ward", window=3']))
argument = st.one_of(pick, literal, method)
verb = st.sampled_from(["mod.map()", "mod.filter()", "mod.expand()", 'mod.collapse(by="ward")',
                        "mod.assign()", "mod.pipe()", "mod.source()", "mod.sweep(offset=[1, 2])",
                        "mod.retry(times=2)", 'mod.name("t")', 'mod.cast(temp="float")',
                        "mod.transform()", 'mod.transform(by="ward")', "mod.rolling(2)",
                        "mod.expanding()", "mod.auto()", "mod.calls.each_row()",
                        'mod.output.place("row")', 'mod.input.nest("xs", over="all")',
                        "mod.nope()", "mod.map(by=1)"])


@st.composite
def surface_text(draw):
    kind = draw(st.sampled_from(["call", "table", "combine", "method"]))
    if kind == "method":
        return draw(method)
    if kind == "table":
        v = draw(st.sampled_from(['mod.drop(columns=["temp"])', 'mod.sort(by="temp")',
                                  "mod.distinct()", 'mod.select(columns=["temp"])', "mod.map()"]))
        return f"{v}({draw(pick)})"
    if kind == "combine":
        f = draw(st.sampled_from(["join", "stack", "zip_", "cross", "copy", "melt", "fill"]))
        extra = {"join": ', on="ward"', "copy": ', rows_in="q"', "melt": ', id_vars=["ward"]'}.get(f, "")
        return f"{f}({draw(pick)}, {draw(pick)}{extra})" if f in ("join", "stack", "zip_", "cross") \
            else f"{f}({draw(pick)}{extra})"
    tool = draw(st.sampled_from(["to_f", "add_up", "parts", "core.take"]))
    verbs = ", ".join(draw(st.lists(verb, min_size=0, max_size=3)))
    args = draw(st.lists(argument, max_size=2))
    kws = draw(st.lists(st.tuples(st.sampled_from(["temp", "offset", "xs", "name", "table"]), argument),
                        max_size=2, unique_by=lambda t: t[0]))
    inner = ", ".join([*args, *(f"{k}={v}" for k, v in kws)])
    return f"{tool}[{verbs}]({inner})" if verbs else f"{tool}({inner})"


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(surface_text())
def test_read_is_python(text):
    same(text)


def test_a_kernel_given_text_reads_it_as_given_the_object():
    from simple_steps_core.canonical.kernel import Kernel
    from simple_steps_core.canonical.workflow import Workflow
    p = pd.DataFrame({"temp": [1.0, 2.0], "ward": ["a", "b"]})
    by_text, by_python = Kernel(tools=[to_f]), Kernel(tools=[to_f])
    for k in (by_text, by_python):
        k.workflow["p"] = p
    by_text.workflow["f"] = 'to_f[mod.map()](wf["p"], offset=wf["p"]["temp"].sum())'
    by_python.workflow["f"] = eval('to_f[mod.map()](wf["p"], offset=wf["p"]["temp"].sum())', dict(NAMES))
    assert by_text.workflow.steps == by_python.workflow.steps == ("p", "f__offset", "f")
    assert by_text._text("f") == by_python._text("f")
    assert by_text.said("f") == by_python.said("f") if hasattr(by_text, "said") else True
    by_text._run("f")
    by_python._run("f")
    assert by_text._table("f").frame().equals(by_python._table("f").frame())


def test_a_packed_argument_is_never_a_step():
    from simple_steps_core.canonical.kernel import Kernel
    from simple_steps_core.canonical.workflow import Workflow
    k = Kernel()
    k.workflow["p"] = pd.DataFrame({"y": [1.0]})
    for given in (C.wf["p"]["y"].tolist(), 'wf["p"]["y"].tolist()'):
        with pytest.raises(ValueError, match="goes in a tool's call"):
            k.workflow["x"] = given
    assert k.workflow.steps == ("p",)



@settings(max_examples=EXAMPLES_N, deadline=None)
@given(surface_text())
def test_a_shorthand_prints_back_as_the_text_python_reads(text):
    from simple_steps_core.canonical.surface import surface_text as printed
    try:
        w = read(text, TOOLS)
    except TextError:
        return
    back = printed(w)
    assert read(back, TOOLS) == w, (text, back)


def test_a_bound_tool_built_in_python_is_written_with_its_resource():
    """A step built in Python on a bound tool, res["db"].lookup[...], is
    written with its res["db"]. (2026-12-21: it was written lookup[...],
    which doesn't read back; found saving the dummy_llm example.)"""
    from simple_steps_core.engine import Kernel
    from simple_steps_core.lang import mod, res, simple_step_resource, simple_step_tool, wf

    @simple_step_resource
    class DB:
        @simple_step_tool
        def lookup(self, key: str) -> str:
            return key

    k = Kernel(resources=[DB])
    w = k.workflow
    w.define("db", "DB")
    w["p"] = pd.DataFrame({"key": ["a"]})
    w["q"] = res["db"].lookup[mod.map()](wf["p"])
    written = w["q"].expression.written
    assert written == 'res["db"].lookup[mod.map()](wf["p"])'
    w["r"] = written
    assert w["r"].expression.text == w["q"].expression.text
