"""The canonical text: printed, and read back, exactly (roadmap phase 3;
canonical.md §1, §5). The text is read with Python's parser, never run."""

from __future__ import annotations

import keyword
import os

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical import (CLASSES, WORDS, Group, Literal, Pick, Resource,
                                         TextError, Tool, Window, core, from_text, mod,
                                         to_text)
from simple_steps_core.canonical.components import CORE_TOOLS, Expression


def to_f(temp_c: float, offset: float = 0.0) -> float:
    return temp_c * 9 / 5 + 32 + offset


def sumup(xs: list) -> float: ...
def z(x: float, ys: list) -> float: ...
def mean(xs: list) -> float: ...
def hot(temp: float) -> bool: ...
def split(name: str) -> list: ...
def fetch(url: str) -> str: ...
def flaky(x: float) -> float: ...


TOOLS = [to_f, sumup, z, mean, hot, split, fetch, flaky]


# ── canonical.md §5's canonical forms, each printed back exactly ────────────
EXAMPLES = [
    'to_f[mod.calls.each_row(), mod.output.place("row")](temp_c=wf["p"]["temp_c"], offset=1.0)',
    'sumup[mod.input.nest("xs", over="group"), mod.calls.each_group(by=wf["p"]["ward"]), '
    'mod.output.place("new_row")](xs=wf["p"]["x"])',
    'z[mod.input.nest("ys", over="all"), mod.calls.each_row(), mod.output.place("row")]'
    '(x=wf["p"]["x"], ys=wf["p"]["y"])',
    'mean[mod.input.nest("xs", over=group(by=wf["p"]["ward"])), mod.calls.each_row(), '
    'mod.output.place("row")](xs=wf["p"]["x"])',
    'hot[mod.calls.each_row(), mod.output.keep_if()](temp=wf["p"]["temp"])',
    'split[mod.calls.each_row(), mod.output.unnest(into="rows")](name=wf["p"]["name"])',
    'fetch[mod.calls.each_row(), mod.run.on_failure(retry=3, per="call"), '
    'mod.run.time_limit(seconds=30, per="call"), mod.run.progress(per="step"), '
    'mod.run.on_failure(stop_after=5, per="step"), mod.run.pace(at_once=8), '
    'mod.output.place("row")](url=wf["p"]["url"])',
    'flaky[mod.calls.each_row(), mod.run.on_failure(retry=2, per="call"), '
    'mod.output.place("row")](x=wf["p"]["x"])',
    'core.take[mod.calls.once()](table=wf["p"][["x", "y"]])',
]


@pytest.mark.parametrize("text", EXAMPLES)
def test_each_canonical_example_reads_and_prints_back_exactly(text):
    assert to_text(from_text(text, TOOLS)) == text


def test_an_example_reads_to_its_components():
    e = from_text(EXAMPLES[3], TOOLS)
    assert e.tool == Tool.of(mean)
    assert e.of_class("input")[0].arg("over") == Group(Pick("p", columns="ward"))
    assert e.binding("xs") == Pick("p", columns="x")


# ── what isn't canonical, but means the same, prints canonically ────────────
def test_classes_typed_out_of_order_print_in_order():
    text = "to_f[mod.output.place('row'), mod.calls.each_row()](offset=1.0, temp_c=wf['p']['t'])"
    assert to_text(from_text(text, TOOLS)) == (
        'to_f[mod.calls.each_row(), mod.output.place("row")](temp_c=wf["p"]["t"], offset=1.0)')


def test_picks_resources_scopes_and_literals():
    e = Tool("ask")[mod.input.nest("xs", over=Window(2)),
                    mod.input.convert("n", to=int), mod.calls.each_row()](
        xs=Pick("p", rows=slice(None, 3), columns=("a", "b")), n=Pick("p", rows=(0, -1)),
        llm=Resource("llm"), opts={"k": [1, (2,), None]}, flag=True)
    text = to_text(e)
    assert text == ('ask[mod.input.nest("xs", over=window(2)), mod.input.convert("n", to=int), '
                    'mod.calls.each_row()](xs=wf["p"][:3][["a", "b"]], n=wf["p"][[0, -1]], '
                    'llm=res["llm"], opts={"k": [1, (2,), None]}, flag=True)')
    assert from_text(text, [Tool("ask")]) == e


def test_one_and_one_point_oh_and_true_are_three_expressions():
    texts = [to_text(Tool("f")[mod.calls.once()](x=v)) for v in (1, 1.0, True)]
    assert texts == [f"f[mod.calls.once()](x={v})" for v in ("1", "1.0", "True")]
    assert len({from_text(t, [Tool("f")]) for t in texts}) == 3


# ── text that isn't an expression is refused, naming what and where ─────────
@pytest.mark.parametrize("text, says", [
    ("to_f[mod.calls.each_row()](wf['p'])", "by keyword"),
    ("to_f[mod.calls.each_row()](temp_c=__import__('os'))", "a source is a pick"),
    ("to_f[mod.calls.each_row()](temp_c=wf['p'].x)", "a source is a pick"),
    ("nope(x=1)", "no tool 'nope'"),
    ("core.filter(x=1)", "core has no tool 'filter'"),
    ("to_f[mod.call.each_row()](temp_c=1.0)", "no class of modifier 'call'"),
    ("to_f[mod.calls.each()](temp_c=1.0)", "mod.calls has no 'each'"),
    ("to_f[print('x')](temp_c=1.0)", "inside the brackets go modifiers"),
    ("to_f[mod.calls.each_row()](temp_c=wf['p']['x'][0])", "rows first"),
    ("to_f[mod.calls.each_row()](temp_c=wf['p'][::2])", "no step"),
    ("to_f[mod.calls.each_row()](temp_c=1.0, temp_c=2.0)", "bound twice"),
    ("to_f[mod.calls.each_row()](**d)", r"never \*\*spread"),
    ("to_f(temp_c=", "not Python"),
    ("wf['p']", "an expression is tool"),
])
def test_text_that_isnt_an_expression_is_refused(text, says):
    with pytest.raises(TextError, match=says):
        from_text(text, TOOLS)


def test_a_refusal_says_where():
    with pytest.raises(TextError, match=r"found call .open.*at column 45"):
        from_text("to_f[mod.calls.each_row()](temp_c=1, offset=open('x'))", TOOLS)


def test_what_cant_be_written_is_refused_when_printed():
    with pytest.raises(TextError, match="can't be written"):
        to_text(Tool("f")[()](x=float("nan")))
    with pytest.raises(TextError, match="can't be written"):
        to_text(Tool("f")[()](x=object()))


# ── the property: printing and reading undo each other, for any expression ──
_S = os.environ.get("STRESS")
EXAMPLES_N = int(_S) if _S and _S.isdigit() and int(_S) > 1 else (500 if _S else 100)

names = st.from_regex(r"[a-z_][a-z0-9_]{0,6}", fullmatch=True).filter(
    lambda s: not keyword.iskeyword(s) and s not in ("wf", "res", "mod", "core"))
scalars = st.one_of(st.none(), st.booleans(), st.integers(-10**6, 10**6),
                    st.floats(allow_nan=False, allow_infinity=False), st.text(max_size=8),
                    st.sampled_from([float, int, str, bool]))
literals = st.recursive(scalars, lambda inner: st.one_of(
    st.lists(inner, max_size=3), st.lists(inner, max_size=3).map(tuple),
    st.dictionaries(st.one_of(st.text(max_size=4), st.integers(-9, 9)), inner, max_size=3)),
    max_leaves=6)
row_number = st.integers(-50, 50)
from simple_steps_core.canonical.rows import All, Any_, Col, Not, RowOf, Test  # noqa: E402

tests_ = st.builds(Test, st.one_of(st.builds(Col, st.text(min_size=1, max_size=4)),
                                   st.builds(RowOf, st.text(min_size=1, max_size=4))),
                   st.sampled_from(["==", "!=", "<", "<=", ">", ">="]),
                   st.one_of(st.none(), st.booleans(), st.integers(-9, 9), st.text(max_size=3),
                             st.floats(allow_nan=False, allow_infinity=False))) | st.builds(
    Test, st.builds(Col, st.text(min_size=1, max_size=4)), st.just("isin"),
    st.lists(st.one_of(st.integers(-9, 9), st.text(max_size=2)), max_size=3).map(tuple))
conditions = st.recursive(tests_, lambda inner: st.one_of(
    st.builds(Not, inner),
    st.lists(inner, min_size=2, max_size=3).map(lambda ps: All(tuple(ps))),
    st.lists(inner, min_size=2, max_size=3).map(lambda ps: Any_(tuple(ps)))), max_leaves=4)
picks = st.builds(
    Pick, st.text(min_size=1, max_size=6),
    st.one_of(st.none(), row_number, st.lists(row_number, max_size=3), conditions,
              st.builds(slice, st.one_of(st.none(), row_number), st.one_of(st.none(), row_number))),
    st.one_of(st.none(), st.text(max_size=5), st.lists(st.text(max_size=5), min_size=1, max_size=3)))
values = st.one_of(literals, picks, st.builds(Resource, st.text(min_size=1, max_size=5)),
                   st.builds(Group, picks),
                   st.builds(__import__("simple_steps_core.canonical", fromlist=["Key"]).Key,
                             st.one_of(picks, st.text(min_size=1, max_size=4)),
                             st.sampled_from(["exact", "set", "each"])),
                   st.builds(Window, st.one_of(st.none(), st.integers(0, 20)), st.one_of(st.none(), picks)))
tools = st.one_of(st.sampled_from([Tool.of(f) for f in TOOLS]),
                  st.sampled_from(sorted(CORE_TOOLS)).map(lambda n: getattr(core, n)))


@st.composite
def modifiers(draw):
    cls = draw(st.sampled_from(CLASSES))
    word = draw(st.sampled_from(sorted(WORDS[cls])))
    args = draw(st.lists(st.sampled_from(WORDS[cls][word]), unique=True)) if WORDS[cls][word] else []
    return getattr(getattr(mod, cls), word)(**{a: draw(values) for a in args})


@st.composite
def expressions(draw):
    tool = draw(tools)
    mods = tuple(draw(st.lists(modifiers(), max_size=5)))
    bindings = draw(st.dictionaries(names, values, max_size=4))
    return tool[mods](**bindings)          # mods may be (): an expression with no modifier


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(expressions())
def test_printing_and_reading_undo_each_other(e):
    text = to_text(e)
    if not e.modifiers:                    # no brackets is a plain call, never a step (D1)
        with pytest.raises(TextError, match="a step has brackets"):
            from_text(text, TOOLS)
        return
    back = from_text(text, TOOLS)
    assert back == e
    assert to_text(back) == text
