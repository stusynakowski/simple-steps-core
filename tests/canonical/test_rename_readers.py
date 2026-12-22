"""A rename keeps what every step shows (D46), its readers too (the app's
016 A2, 2026-12-22): the text you wrote says the new name (``wf["numbers"]``
→ ``wf["nums"]``), each reader, and each step reading a reader, stays
completed, and nothing is called again."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.canonical.workflow import _renamed_text
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import simple_step_tool

CALLS: list = []


@simple_step_tool
def double(n: int) -> int:
    CALLS.append(n)
    return n * 2


@pytest.fixture(autouse=True)
def _clear():
    CALLS.clear()


def session():
    k = Kernel(tools=[double])
    w = k.workflow
    w["numbers"] = pd.DataFrame({"numbers": [1, 2, 3]})
    w["doubled"] = 'double[mod.map()](wf["numbers"])'
    w["again"] = 'double[mod.map()](wf["doubled"])'
    w.run()
    CALLS.clear()
    return k, w


def test_readers_say_the_new_name_and_stay_completed():
    k, w = session()
    before = {n: w[n].data.sheet.copy() for n in ("doubled", "again")}
    w.rename("numbers", "nums")
    assert w["doubled"].expression.written == 'double[mod.map()](wf["nums"])'
    assert [w[n].status for n in ("nums", "doubled", "again")] == ["completed"] * 3
    for n, sheet in before.items():
        pd.testing.assert_frame_equal(w[n].data.sheet, sheet)
    w.run()
    assert CALLS == []


def test_what_a_rename_keeps_is_what_a_run_gives():
    k, w = session()
    w.rename("numbers", "nums")
    kept = {n: w[n].data.sheet.copy() for n in ("doubled", "again")}
    for n in ("doubled", "again"):
        w[n].refresh()
        pd.testing.assert_frame_equal(w[n].data.sheet, kept[n])


def test_a_renamed_reader_keeps_its_readers():
    k, w = session()
    w.rename("doubled", "twice")
    assert w["again"].expression.written == 'double[mod.map()](wf["twice"])'
    assert w["twice"].status == w["again"].status == "completed"


def test_undo_renames_back_and_keeps_them_completed():
    k, w = session()
    w.rename("numbers", "nums")
    w.undo()
    assert w["doubled"].expression.written == 'double[mod.map()](wf["numbers"])'
    assert [w[n].status for n in ("numbers", "doubled", "again")] == ["completed"] * 3


def test_a_stale_reader_stays_stale():
    k, w = session()
    w.edit("numbers", lambda t: t.set_value(0, "numbers", 10))
    assert w["doubled"].status == "stale"
    w.rename("numbers", "nums")
    assert w["doubled"].status == "stale"


def test_a_refused_step_s_text_says_the_new_name_too():
    k, w = session()
    w["bad"] = 'double[mod.map()](wf["numbers"], nope=1)'
    assert w["bad"].status == "invalid"
    w.rename("numbers", "nums")
    assert 'wf["nums"]' in w["bad"].expression.written


def test_through_k_handle():
    from simple_steps_core.messages import RenameStep, Snapshot
    k, w = session()
    snap = k.handle(Snapshot())
    sid = w["numbers"].identity
    done = k.handle(RenameStep(version=snap.version, step=sid, name="nums"))
    assert type(done).__name__ == "Done"
    assert [w[n].status for n in ("nums", "doubled", "again")] == ["completed"] * 3


@pytest.mark.parametrize("text, expected", [
    ('f(wf["p"])', 'f(wf["nums"])'),
    ("f(wf['p'])", "f(wf['nums'])"),
    ('f(wf["p"][0]["p"])', 'f(wf["nums"][0]["nums"])'),            # its column, named after it
    ('f(wf["p"][["p", "x"]])', 'f(wf["nums"][["nums", "x"]])'),
    ('f[mod.where(row["p"] > 1)](wf["p"])', 'f[mod.where(row["nums"] > 1)](wf["nums"])'),
    ('f(wf["q"]["p"], label="p")', 'f(wf["q"]["p"], label="p")'),  # another step's column, a literal
    ('f(wf["pp"])', 'f(wf["pp"])'),
    ('f(wf["p"]', 'f(wf["p"]'),                                       # not Python: as it is
    (None, None),
])
def test_the_text_rewrite(text, expected):
    assert _renamed_text(text, "p", "nums") == expected
