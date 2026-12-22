"""Reload and restart (D76; owner, 2026-12-22: "if we are reloading a
session … we pick up where we started (loading the data). if we restart
without saving any data we are flushing the pipe and everything is staged.
its restarting the kernel with all of the current expressions and meta
data"; reload follows a spreadsheet's convention: undo doesn't survive it).
And ``w.clear()``, every step's own clear ("both look useful")."""

from __future__ import annotations

import pandas as pd

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import simple_step_tool
from simple_steps_core.messages import Clear, Restart, Snapshot

CALLS: list = []


@simple_step_tool
def double(n: int) -> int:
    CALLS.append(n)
    return n * 2


def session(**settings):
    k = Kernel(tools=[double], **settings)
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1, 2]})
    w["d"] = 'double[mod.map()](wf["p"])'
    w["e"] = 'double[mod.map()](wf["d"])'
    w.section("s", first="d", last="e")
    w["d"].notes = "mine"
    w.run()
    CALLS.clear()
    return k, w


def test_restart_keeps_every_expression_and_drops_every_output():
    k, w = session()
    before = {n: w[n].expression.written for n in ("d", "e")}
    k.restart()
    assert [str(w[n].status) for n in ("p", "d", "e")] == ["completed", "staged", "staged"]
    assert {n: w[n].expression.written for n in ("d", "e")} == before
    assert w.sections["s"].steps == ("d", "e") and w["d"].notes == "mine"
    assert list(k.store.all()) == [] and k._memo == {}
    w.run()
    assert sorted(CALLS) == [1, 2, 2, 4]                               # all computed again


def test_restart_isn_t_undone_but_the_history_says_it():
    k, w = session()
    k.restart()
    w["d"].undo()
    assert w["d"].status == "staged"
    assert "k.restart()" in [e.written for e in w._log]


def test_restart_in_a_folder_takes_the_outputs_out_of_it(tmp_path):
    k, w = session(folder=tmp_path / "wf")
    k.restart()
    k.flush()
    back = Kernel.open(tmp_path / "wf", tools=[double]).workflow
    assert [str(back[n].status) for n in ("p", "d", "e")] == ["completed", "staged", "staged"]
    assert len(list((tmp_path / "wf" / "tables").iterdir())) == 1      # p's data only


def test_clear_is_each_step_s_clear_and_each_undoes():
    k, w = session()
    w.clear()
    assert [str(w[n].status) for n in ("p", "d", "e")] == ["completed", "staged", "staged"]
    w["d"].undo()
    assert w["d"].status == "completed" and w["d"].data.sheet["d"].tolist() == [2, 4] and CALLS == []


def test_reload_is_as_it_is_now_its_undo_gone(tmp_path):
    k, w = session(folder=tmp_path / "wf")
    for v in (5, 6, 7):
        w["p"][0]["n"] = v
        w.run()
    k.flush()
    assert len([r for r in k.store.all() if r.identity == w["d"].identity]) == 4
    back = Kernel.open(tmp_path / "wf", tools=[double])
    assert [r.serial for r in back.store.all() if r.identity == back.workflow["d"].identity] == \
        [k.store.latest(w["d"].identity).serial]                            # only what it shows
    assert back.workflow["d"].data.sheet["d"].tolist() == [14, 4]
    back.workflow["d"].undo()                                               # nothing to undo
    assert back.workflow["d"].data.sheet["d"].tolist() == [14, 4]


def test_through_k_handle():
    k, w = session()
    done = k.handle(Clear(version=k.handle(Snapshot()).version))
    assert [s.word for s in done.statuses] == ["completed", "staged", "staged"]
    w.run()
    done = k.handle(Restart(version=k.handle(Snapshot()).version))
    assert [s.word for s in done.statuses] == ["completed", "staged", "staged"]
    assert k.handle({"type": "Restart", "version": 0})["type"] == "Refused"      # an old version
