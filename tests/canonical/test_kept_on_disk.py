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


def same(a, b):
    assert list(a.steps) == list(b.steps) and a.version == b.version
    for n in a.steps:
        assert str(a[n].status) == str(b[n].status)
        pd.testing.assert_frame_equal(a[n].data.sheet, b[n].data.sheet)


def test_a_restart_loses_nothing_and_runs_nothing(tmp_path):
    k, w = kept(tmp_path / "wf")
    back = Kernel.open(tmp_path / "wf", tools=[double]).workflow     # no save was asked for
    same(w, back)
    assert back["d"].status == "completed" and CALLS == []
    assert back.history.equals(w.history) if hasattr(w, "history") else True


def test_every_change_is_on_disk_at_once(tmp_path):
    k, w = kept(tmp_path / "wf")
    w.edit("p", lambda t: t.set_value(0, "n", 10))
    same(w, Kernel.open(tmp_path / "wf", tools=[double]).workflow)  # stale, said, on disk too
    w.run()
    same(w, Kernel.open(tmp_path / "wf", tools=[double]).workflow)
    w.rename("d", "twice")
    w.section("all", first="p", last="twice")
    w.notes = "kept"
    back = Kernel.open(tmp_path / "wf", tools=[double]).workflow
    same(w, back)
    assert back.sections["all"].steps == ("p", "twice") and back.notes == "kept"


def test_it_carries_on_where_it_was(tmp_path):
    k, w = kept(tmp_path / "wf")
    k2 = Kernel.open(tmp_path / "wf", tools=[double])
    k2.workflow["e"] = 'double[mod.map()](wf["d"])'
    k2.workflow.run()
    assert CALLS == [2, 4, 6]                                         # only e
    back = Kernel.open(tmp_path / "wf", tools=[double]).workflow
    assert list(back.steps) == ["p", "d", "e"] and back["e"].status == "completed"


def test_a_check_writes_nothing(tmp_path):
    k, w = kept(tmp_path / "wf")
    before = (tmp_path / "wf" / "workflow.json").read_text()
    w.check('double[mod.map()](wf["d"])')
    w.check_proposal({"z": 'double[mod.map()](wf["d"])'}, remove=["d"])
    assert (tmp_path / "wf" / "workflow.json").read_text() == before


def test_a_change_waiting_inside_a_message_is_still_written(tmp_path):
    k, w = kept(tmp_path / "wf")
    with k._writes_held():
        w["e"] = 'double[mod.map()](wf["d"])'
        w.check('double[mod.map()](wf["e"])')                         # quiet: the wait stays
    assert "e" in Kernel.open(tmp_path / "wf", tools=[double]).workflow.steps


def test_one_message_one_run_one_write(tmp_path, monkeypatch):
    k, w = kept(tmp_path / "wf")
    writes = []
    real = saving.save
    monkeypatch.setattr(saving, "save", lambda *a, **kw: writes.append(1) or real(*a, **kw))
    w["e"] = 'double[mod.map()](wf["d"])'
    w["f"] = 'double[mod.map()](wf["e"])'
    writes.clear()
    w.run()
    assert len(writes) == 1
    writes.clear()
    v = k.handle(Snapshot()).version
    k.handle(SetSection(version=v, name="s", first=w["e"].identity, last=w["f"].identity))
    assert len(writes) == 1
    k.handle(Run())                                                   # nothing to run: nothing written
    assert len(writes) == 1
    k.handle(RenameStep(version=k.handle(Snapshot()).version, step=w["f"].identity, name="g"))
    assert len(writes) == 2                                           # a Snapshot writes nothing


def test_only_new_tables_are_written_and_unused_ones_removed(tmp_path):
    k, w = kept(tmp_path / "wf")
    tables = tmp_path / "wf" / "tables"
    for i in range(6):
        w.edit("p", lambda t, i=i: t.set_value(0, "n", 100 + i))
        w.run()
    named = json.loads((tmp_path / "wf" / "workflow.json").read_text())
    used = {r["output"] for r in named["records"]} | {s["data"] for s in named["steps"] if s.get("data")}
    assert {f"tables/{p.name}" for p in tables.iterdir()} == used     # nothing left over


def test_a_folder_holding_a_workflow_is_opened_not_made_again(tmp_path):
    kept(tmp_path / "wf")
    with pytest.raises(ValueError, match="Kernel.open"):
        Kernel(tools=[double], folder=tmp_path / "wf")


def test_load_reads_a_copy_and_leaves_the_folder_as_it_is(tmp_path):
    kept(tmp_path / "wf")
    before = (tmp_path / "wf" / "workflow.json").read_text()
    copy = Kernel.load(tmp_path / "wf", tools=[double])
    copy.workflow["e"] = 'double[mod.map()](wf["d"])'
    copy.workflow.run()
    assert (tmp_path / "wf" / "workflow.json").read_text() == before and copy.folder is None


def test_in_memory_as_before_without_a_folder(tmp_path):
    k = Kernel(tools=[double])
    k.workflow["p"] = pd.DataFrame({"n": [1]})
    assert k.folder is None and not any(tmp_path.iterdir())
