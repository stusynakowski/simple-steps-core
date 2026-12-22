"""Sections through ``k.handle`` and the 2.0 file (the app's 016 A1, owner
2026-12-22; M6, sections.md, D7): ``SetSection``, ``RemoveSection``,
``RenameSection`` (each on a version), ``RunSection {name}`` (synchronous,
every member's status), ``SnapshotOf.sections``, and the D71 file's
``sections``. Done when the app's adapter can make, read, run and save a
section with messages only."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core import examples
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import simple_step_tool
from simple_steps_core.messages import (PUBLIC, Done, RemoveSection, RenameSection, RunSection,
                                        SetSection, Snapshot, from_json, schema, to_json)


@simple_step_tool
def double(n: int) -> int:
    return n * 2


def session():
    k = Kernel(tools=[double])
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1, 2, 3]})
    w["a"] = 'double[mod.map()](wf["p"])'
    w["b"] = 'double[mod.map()](wf["a"])'
    w["c"] = 'double[mod.map()](wf["b"])'
    return k, w


def ids(w, *names):
    return [w[n].identity for n in names]


def send(k, cls, **fields):
    return k.handle(cls(version=k.handle(Snapshot()).version, **fields))


def test_make_read_and_run_a_section_with_messages_only():
    k, w = session()
    a, b = ids(w, "a", "b")
    assert isinstance(send(k, SetSection, name="prep", first=a, last=b), Done)
    snap = k.handle(Snapshot())
    assert snap.sections == ({"name": "prep", "steps": [a, b], "status": "staged",
                              "why": snap.sections[0]["why"], "needs_run": [a, b]},)
    done = k.handle(RunSection(name="prep"))
    assert [s.step for s in done.statuses] == [a, b]
    assert [s.word for s in done.statuses] == ["completed", "completed"]
    assert w["c"].status == "staged"                                 # only its steps
    after = k.handle(Snapshot()).sections[0]
    assert after["status"] == "completed" and after["needs_run"] == [] and after["why"] is None


def test_rename_and_remove():
    k, w = session()
    send(k, SetSection, name="prep", first=w["a"].identity, last=w["b"].identity)
    send(k, RenameSection, name="prep", new="setup")
    assert [s["name"] for s in k.handle(Snapshot()).sections] == ["setup"]
    send(k, RemoveSection, name="setup")
    assert k.handle(Snapshot()).sections == ()
    assert list(w.steps) == ["p", "a", "b", "c"]                     # its steps stay


@pytest.mark.parametrize("make, says", [
    (lambda k, w: SetSection(version=w.version, name="x", first=w["b"].identity, last=w["a"].identity),
     "first after last"),
    (lambda k, w: SetSection(version=w.version, name="x", first="s99", last=w["a"].identity),
     "no step with id 's99'"),
    (lambda k, w: RemoveSection(version=w.version, name="nope"), "no section 'nope'"),
    (lambda k, w: RunSection(name="nope"), "no section 'nope'"),
    (lambda k, w: SetSection(version=w.version - 1, name="x", first=w["a"].identity,
                             last=w["a"].identity), "made on version"),
])
def test_what_can_t_be_done_is_refused_saying_why(make, says):
    k, w = session()
    reply = k.handle(make(k, w))
    assert type(reply).__name__ == "Refused" and says in reply.problems[0]["message"]


def test_a_step_is_in_one_section():
    k, w = session()
    a, b, c = ids(w, "a", "b", "c")
    send(k, SetSection, name="one", first=a, last=b)
    reply = send(k, SetSection, name="two", first=b, last=c)
    assert type(reply).__name__ == "Refused" and "already in section 'one'" in reply.problems[0]["message"]


def test_the_wire():
    k, w = session()
    a, b = ids(w, "a", "b")
    reply = k.handle({"type": "SetSection", "version": w.version, "name": "prep", "first": a, "last": b})
    assert reply["type"] == "Done"
    reply = k.handle({"type": "RunSection", "name": "prep"})
    assert [s["word"] for s in reply["statuses"]] == ["completed", "completed"]
    assert k.handle({"type": "Snapshot"})["sections"][0]["steps"] == [a, b]
    for cls in (SetSection, RemoveSection, RenameSection, RunSection):
        assert cls.__name__ in PUBLIC and cls.__name__ in str(schema())
    m = RenameSection(version=3, name="a", new="b")
    assert from_json(to_json(m)) == m


def test_the_2_0_file_keeps_sections():
    from simple_steps_core.examples import _saved, from_saved
    k = examples.open("table-tools")
    k.workflow.section("prep", first="numbers", last="checked")
    doc = _saved(examples.get("table-tools"), k.workflow)
    assert doc["sections"] == {"prep": ["numbers", "doubled", "checked"]}
    back = from_saved(doc, tools=examples.get("table-tools").tools).workflow
    assert back.sections["prep"].steps == ("numbers", "doubled", "checked")
    assert "sections" not in examples.saved("table-tools")              # the example has none
