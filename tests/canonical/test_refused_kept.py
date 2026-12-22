"""D52 (owner, 2026-12-13: "invalid is fine"; built 2026-12-21 for 2.0.0a1,
D69): a step core can't accept is kept as written, ``invalid``, with the
problem and its fix, as a spreadsheet keeps what was typed, showing #NAME?. Only
text that isn't Python raises. A planned feature is kept the same (owner,
2026-12-21)."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.canonical.text import NotPython
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf


@simple_step_tool
def to_upper(text: str) -> str:
    return text.upper()


def session(tools=(to_upper,)):
    k = Kernel(tools=list(tools))
    k.workflow["p"] = pd.DataFrame({"text": ["a", "b"]})
    return k, k.workflow


#: each refusal, and words its problem says
REFUSED = {
    "a misspelt tool": ('to_uper[mod.map()](wf["p"])', "no tool 'to_uper'"),
    "a misspelt modifier": ('to_upper[mod.mapp()](wf["p"])', "no shorthand 'mapp'"),
    "a bare name": ('to_upper[mod.map()](p)', "found name 'p'"),
    "a missing step": ('to_upper[mod.map()](wf["nope"])', "no step 'nope'"),
    "a planned feature": ('to_upper[mod.map()](wf["p"]["text"].each())', "is planned, not built yet"),
}


@pytest.mark.parametrize("case", sorted(REFUSED))
def test_a_refused_step_is_kept_as_written_invalid_saying_why(case):
    text, says = REFUSED[case]
    k, w = session()
    w["q"] = text
    assert w.steps == ("p", "q")
    st = w["q"].status
    assert st == "invalid" and says in str(st.problems[0])
    assert w["q"].expression.written == text


def test_only_text_that_isnt_python_raises_and_nothing_is_kept():
    k, w = session()
    version = w.version
    with pytest.raises(NotPython, match="not Python"):
        w["q"] = 'to_upper[mod.map()](wf["p"]'
    assert (w.steps, w.version) == (("p",), version)


def test_it_never_runs_and_what_reads_it_is_invalid_too_saying_which():
    k, w = session()
    w["q"] = 'to_uper[mod.map()](wf["p"])'
    w["r"] = 'to_upper[mod.map()](wf["q"])'
    w["s"] = to_upper[mod.map()](wf["p"])
    w.run()                                          # carries on past it (D50)
    assert [str(w[n].status) for n in w.steps] == ["completed", "invalid", "invalid", "completed"]


def test_check_says_invalid_and_records_nothing():
    k, w = session()
    before = (w.steps, w.version)
    c = w.check('to_uper[mod.map()](wf["p"])')
    assert c.status == "invalid" and "no tool 'to_uper'" in str(c.status.problems[0])
    assert (w.steps, w.version) == before


def test_corrected_it_runs_and_its_undo_brings_the_refusal_back():
    k, w = session()
    w["q"] = 'to_uper[mod.map()](wf["p"])'
    w["q"] = 'to_upper[mod.map()](wf["p"])'
    assert w["q"].status == "staged"
    w["q"].undo()
    assert w["q"].status == "invalid" and w["q"].expression.written == 'to_uper[mod.map()](wf["p"])'
    w["q"].redo()
    w["q"].run()
    assert w["q"].data.sheet["q"].tolist() == ["A", "B"]


def test_adding_it_is_undone_as_adding_any_step():
    k, w = session()
    w["q"] = 'to_uper[mod.map()](wf["p"])'
    w.undo()
    assert w.steps == ("p",)


def test_saved_and_loaded_it_is_kept_as_written(tmp_path):
    k, w = session()
    w["q"] = 'to_uper[mod.map()](wf["p"])'
    k.save(tmp_path)
    back = Kernel.load(tmp_path, tools=[to_upper]).workflow
    assert back.steps == ("p", "q")
    assert back["q"].status == "invalid" and back["q"].expression.written == 'to_uper[mod.map()](wf["p"])'


def test_loaded_once_it_can_be_read_it_opens():
    """Refused for want of a tool, saved; loaded where the tool is, it opens
    (as a planned feature will once built)."""
    @simple_step_tool
    def shout(text: str) -> str:
        return text.upper() + "!"

    k, w = session()
    w["q"] = 'shout[mod.map()](wf["p"])'
    assert w["q"].status == "invalid"
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        k.save(d)
        back = Kernel.load(d, tools=[to_upper, shout]).workflow
    assert back["q"].status == "staged"
    back["q"].run()
    assert back["q"].data.sheet["q"].tolist() == ["A!", "B!"]
