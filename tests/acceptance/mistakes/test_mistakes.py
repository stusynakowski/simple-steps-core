"""The app's bad_examples on the new core (D13, D61): each mistake next to
its fix. Each mistake must go wrong the way the case says (refused, warns,
or rows fail), saying why, and each fix must run cleanly. The old engine's
exact words aren't asked for: the new core says it its own way.

Cases waiting on a decision are marked, each with what it waits on."""
from __future__ import annotations

import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog

from ..resource_kinds.tools import to_rows
from . import cases as C
from . import tools as T

TOOLS = [to_rows, T.double_n, T.greet, T.label, T.add_one, T.add_one_or_zero, T.reciprocal,
         T.describe_text, T.describe_rows]

#: the old engine's spellings, and the new core's
SPELLED = {
    'identity[mod.rename(columns={"first": "name"})](wf["people"])':
        'mod.rename(columns={"first": "name"})(wf["people"])',
    'identity[mod.sort(by=wf["readings"])](wf["readings"])': 'mod.sort(by=wf["readings"])(wf["readings"])',
    'identity[mod.sort(by="n")](wf["readings"])': 'mod.sort(by="n")(wf["readings"])',
    'identity[mod.select(columns=["score"])](wf["readings"])': 'mod.select(columns=["score"])(wf["readings"])',
    'identity[mod.select(columns=["n"])](wf["readings"])': 'mod.select(columns=["n"])(wf["readings"])',
    'describe_text[mod.table()](wf["readings"])': 'describe_text[mod.pipe()](wf["readings"])',
    'describe_rows[mod.table()](wf["readings"])': 'describe_rows[mod.pipe()](wf["readings"])',
}

#: cases that wait on a decision, and what each waits on
WAITING = {
    "not_a_literal": "a table given whose parameters all come by keyword: once per row (the old "
                     "engine) or refused (today)? Its fix, greet(wf['readings'], name='ADA'), is refused",
    "argument_hides_column": "the same question: label(wf['readings'], city='Paris') ran once per row "
                             "with a warning in the old engine; today it's refused",
    "nullable_column": "an int column with a gap reads as floats ([1, null, 3] → 1.0, nan, 3.0), so "
                       "an int tool returns 2.0 and fails: the element-type rules, plan piece 3",
}


def outcome(name: str, formula: str) -> tuple[str, str]:
    """What the new core does with *formula* as step *name*: refused, fails,
    warns or clean, and what it says."""
    k = Kernel(Catalog(tools=TOOLS))
    w = k.workflow
    for n, e in C.SOURCES + C.CORRECTED_SETUP:
        w[n] = SPELLED.get(e, e)
    try:
        w[name] = SPELLED.get(formula, formula)
    except Exception as e:                          # raised when written today; D52 makes it invalid
        return "refused", str(e)
    w[name].run()
    st = w[name].status
    if st == "invalid":
        return "refused", repr(st)
    if st == "failed":
        return "fails", st.why or ""
    if st.warnings:
        return "warns", st.warnings[0]
    return "clean", ""


@pytest.mark.parametrize("case", C.CASES, ids=[c.id for c in C.CASES])
def test_the_mistake_goes_wrong_and_says_why(case):
    kind, said = outcome(case.id, case.bad)
    if case.id in WAITING and kind != case.kind:
        pytest.xfail(WAITING[case.id])
    assert kind == case.kind, said
    assert said.strip(), "never silent: it says why"


@pytest.mark.parametrize("case", C.CASES, ids=[c.id for c in C.CASES])
def test_the_fix_runs_cleanly(case):
    kind, said = outcome(case.id, case.fixed)
    if case.id in WAITING and kind != "clean":
        pytest.xfail(WAITING[case.id])
    assert kind == "clean", said
