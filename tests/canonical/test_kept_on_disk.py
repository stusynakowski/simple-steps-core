"""Kept on disk as it goes (D74; owner, 2026-12-22: "every output, as it
lands"): ``Kernel(folder=…)`` writes each output the moment a run makes it,
and the workflow after every change; ``Kernel.open(folder, tools=…)``
brings it back as it was, nothing re-run. A check writes nothing; one
message or one ``w.run()`` is one write; a table nothing refers to is
removed."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from simple_steps_core.canonical import saving
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import simple_step_tool
from simple_steps_core.messages import RenameStep, Run, SetSection, Snapshot

CALLS: list = []


@simple_step_tool
def double(n: int) -> int:
    CALLS.append(n)
    return n * 2


@pytest.fixture(autouse=True)
def _clear():
    CALLS.clear()


def kept(folder, **settings):
    k = Kernel(tools=[double], folder=folder, **settings)
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1, 2, 3]})
    w["d"] = 'double[mod.map()](wf["p"])'
    w.run()
    CALLS.clear()
    return k, w


def reopen(k, folder):
    """What's in *folder* once *k*'s writes are done (D74: in the background),
    read as a copy (``Kernel.load``): *k* still holds the folder, and a second
    kernel opening it would take it over (D76: a reload trims its runs)."""
    k.flush()
    return Kernel.load(folder, tools=[double]).workflow


def same(a, b):
    assert list(a.steps) == list(b.steps) and a.version == b.version
    for n in a.steps:
        assert str(a[n].status) == str(b[n].status)
        pd.testing.assert_frame_equal(a[n].data.sheet, b[n].data.sheet)


def test_a_restart_loses_nothing_and_runs_nothing(tmp_path):
    k, w = kept(tmp_path / "wf")
    back = reopen(k, tmp_path / "wf")                                # no save was asked for
    same(w, back)
    assert back["d"].status == "completed" and CALLS == []
    assert back.history.equals(w.history) if hasattr(w, "history") else True


def test_every_change_is_on_disk_at_once(tmp_path):
    k, w = kept(tmp_path / "wf")
    w.edit("p", lambda t: t.set_value(0, "n", 10))
    same(w, reopen(k, tmp_path / "wf"))                              # stale, said, on disk too
    w.run()
    same(w, reopen(k, tmp_path / "wf"))
    w.rename("d", "twice")
    w.section("all", first="p", last="twice")
    w.notes = "kept"
    back = reopen(k, tmp_path / "wf")
    same(w, back)
    assert back.sections["all"].steps == ("p", "twice") and back.notes == "kept"


def test_it_carries_on_where_it_was(tmp_path):
    k, w = kept(tmp_path / "wf")
    k.flush()
    k2 = Kernel.open(tmp_path / "wf", tools=[double])
    k2.workflow["e"] = 'double[mod.map()](wf["d"])'
    k2.workflow.run()
    assert CALLS == [2, 4, 6]                                         # only e
    back = reopen(k2, tmp_path / "wf")
    assert list(back.steps) == ["p", "d", "e"] and back["e"].status == "completed"


def test_a_check_writes_nothing(tmp_path):
    k, w = kept(tmp_path / "wf")
    k.flush()
    before = (tmp_path / "wf" / "workflow.json").read_text()
    w.check('double[mod.map()](wf["d"])')
    w.check_proposal({"z": 'double[mod.map()](wf["d"])'}, remove=["d"])
    k.flush()
    assert (tmp_path / "wf" / "workflow.json").read_text() == before


def test_a_change_waiting_inside_a_message_is_still_written(tmp_path):
    k, w = kept(tmp_path / "wf")
    with k._writes_held():
        w["e"] = 'double[mod.map()](wf["d"])'
        w.check('double[mod.map()](wf["e"])')                         # quiet: the wait stays
    assert "e" in reopen(k, tmp_path / "wf").steps


def test_one_message_one_run_one_write(tmp_path, monkeypatch):
    k, w = kept(tmp_path / "wf")
    writes = []
    real = saving.finish
    monkeypatch.setattr(saving, "finish", lambda *a, **kw: writes.append(1) or real(*a, **kw))
    w["e"] = 'double[mod.map()](wf["d"])'
    w["f"] = 'double[mod.map()](wf["e"])'
    k.flush()
    writes.clear()
    w.run()
    k.flush()
    assert len(writes) == 1
    writes.clear()
    v = k.handle(Snapshot()).version
    k.handle(SetSection(version=v, name="s", first=w["e"].identity, last=w["f"].identity))
    k.flush()
    assert len(writes) == 1
    k.handle(Run())                                                   # nothing to run: nothing written
    k.flush()
    assert len(writes) == 1
    k.handle(RenameStep(version=k.handle(Snapshot()).version, step=w["f"].identity, name="g"))
    k.flush()
    assert len(writes) == 2                                           # a Snapshot writes nothing


def test_only_new_tables_are_written_and_unused_ones_removed(tmp_path):
    k, w = kept(tmp_path / "wf")
    tables = tmp_path / "wf" / "tables"
    for i in range(6):
        w.edit("p", lambda t, i=i: t.set_value(0, "n", 100 + i))
        w.run()
    k.flush()
    named = json.loads((tmp_path / "wf" / "workflow.json").read_text())
    used = {r["output"] for r in named["records"]} | {s["data"] for s in named["steps"] if s.get("data")}
    assert {f"tables/{p.name}" for p in tables.iterdir()} == used     # nothing left over


def test_a_folder_holding_a_workflow_is_opened_not_made_again(tmp_path):
    kept(tmp_path / "wf")[0].flush()
    with pytest.raises(ValueError, match="Kernel.open"):
        Kernel(tools=[double], folder=tmp_path / "wf")


def test_load_reads_a_copy_and_leaves_the_folder_as_it_is(tmp_path):
    kept(tmp_path / "wf")[0].flush()
    before = (tmp_path / "wf" / "workflow.json").read_text()
    copy = Kernel.load(tmp_path / "wf", tools=[double])
    copy.workflow["e"] = 'double[mod.map()](wf["d"])'
    copy.workflow.run()
    assert (tmp_path / "wf" / "workflow.json").read_text() == before and copy.folder is None


def test_in_memory_as_before_without_a_folder(tmp_path):
    k = Kernel(tools=[double])
    k.workflow["p"] = pd.DataFrame({"n": [1]})
    assert k.folder is None and not any(tmp_path.iterdir())


# ── in the background (D74, owner 2026-12-22: "write all as they land, in the background") ──

def test_a_run_isn_t_kept_waiting_for_its_write(tmp_path, monkeypatch):
    import time
    k, w = kept(tmp_path / "wf")
    k.flush()
    real = saving.finish
    monkeypatch.setattr(saving, "finish", lambda *a, **kw: time.sleep(0.5) or real(*a, **kw))
    w["e"] = 'double[mod.map()](wf["d"])'
    started = time.time()
    w.run()
    assert time.time() - started < 0.4                                # back before the write ends
    k.flush()                                                         # and then it's there
    assert reopen(k, tmp_path / "wf")["e"].status == "completed"


def test_an_output_that_can_t_be_written_is_said_and_its_step_re_runs(tmp_path, monkeypatch):
    k, w = kept(tmp_path / "wf")
    k.flush()
    real = saving.write_table
    failing = {"on": True}

    def write(t, folder):
        if failing["on"] and "e" in t.names:
            return ["the disk said no"]
        return real(t, folder)
    monkeypatch.setattr(saving, "write_table", write)
    w["e"] = 'double[mod.map()](wf["d"])'
    w.run()
    k.flush()
    report = json.loads((tmp_path / "wf" / "report.json").read_text())
    assert report[-1] == {"step": "e", "what": "an output", "reasons": ["the disk said no"]}
    assert reopen(k, tmp_path / "wf")["e"].status == "staged"         # not kept: it runs again
    failing["on"] = False
    w.notes = "again"                                                 # the next write keeps it
    assert reopen(k, tmp_path / "wf")["e"].status == "completed"


def test_what_the_writer_couldn_t_do_is_raised_at_flush(tmp_path, monkeypatch):
    k, w = kept(tmp_path / "wf")
    k.flush()
    monkeypatch.setattr(saving, "finish", lambda *a, **kw: (_ for _ in ()).throw(OSError("disk full")))
    w.notes = "x"
    with pytest.raises(OSError, match="disk full"):
        k.flush()
    k.flush()                                                         # said once
