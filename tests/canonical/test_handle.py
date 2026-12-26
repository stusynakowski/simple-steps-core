"""``k.handle``, the app's one way in (system/kernel/handle.md,
system/interface.md; D69, D70): public messages in, replies out, as
dataclasses in Python and the same as JSON on the wire. Steps by identity.
A1's first piece: the access messages and Check."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from simple_steps_core.canonical.messages import (CONTRACT, Check, Checked, CellOf, Describe, Description,
                                                  GetCell, GetSheet, GetStatus, MessageError, Refused,
                                                  Sheet, Snapshot, SnapshotOf, StatusOf, from_json,
                                                  to_json)
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf


@simple_step_tool
def to_f(temp: float) -> float:
    """Celsius to Fahrenheit."""
    if temp > 90:
        raise ValueError("too hot")
    return temp * 9 / 5 + 32


def session():
    k = Kernel(tools=[to_f])
    w = k.workflow
    w["p"] = pd.DataFrame({"temp": [10.0, 95.0, 20.0]})
    w["f"] = to_f[mod.map()](wf["p"]["temp"])
    w["f"].run()
    return k, w


def test_the_snapshot_gives_every_step_by_id_with_its_name_and_status():
    k, w = session()
    snap = k.handle(Snapshot())
    assert isinstance(snap, SnapshotOf) and snap.contract == CONTRACT and snap.version == w.version
    assert [(s["id"], s["name"]) for s in snap.steps] == [(w["p"].identity, "p"), (w["f"].identity, "f")]
    f = snap.steps[1]
    assert f["status"].word == "failed" and f["written"] == 'to_f[mod.map()](wf["p"]["temp"])'
    assert f["reads"] == [w["p"].identity]


def test_a_status_by_id():
    k, w = session()
    st = k.handle(GetStatus(w["f"].identity))
    assert st == StatusOf(w["f"].identity, "failed", w["f"].status.why, (), ())


def test_a_step_is_named_by_id_so_a_rename_never_misdirects_a_message():
    k, w = session()
    identity = w["f"].identity
    w.rename("f", "fahrenheit")
    assert k.handle(GetStatus(identity)).word == "failed"


def test_an_unknown_id_is_refused_not_raised():
    k, w = session()
    reply = k.handle(GetStatus("s999"))
    assert isinstance(reply, Refused) and "no step with id 's999'" in reply.problems[0]["message"]


def test_a_sheet_comes_in_pages_each_cell_its_value_or_its_state():
    k, w = session()
    page = k.handle(GetSheet(w["f"].identity, start=0, stop=2))
    assert isinstance(page, Sheet) and page.columns == ("f",) and page.row_count == 3
    assert (page.start, page.stop) == (0, 2)
    assert page.rows == ([50.0], [{"state": "failed", "why": "ValueError: too hot"}])
    rest = k.handle(GetSheet(w["f"].identity, start=2, stop=100))
    assert (rest.start, rest.stop, rest.rows) == (2, 3, ([68.0],))


def test_one_cell_with_its_state_why_and_sources():
    k, w = session()
    c = k.handle(GetCell(w["f"].identity, 1, "f"))
    assert c == CellOf(w["f"].identity, 1, "f", "failed", None, "ValueError: too hot", ("p[1].temp",))
    assert k.handle(GetCell(w["f"].identity, 0, "f")).value == 50.0
    assert isinstance(k.handle(GetCell(w["f"].identity, 9, "f")), Refused)


def test_describe_gives_the_catalog_as_data():
    k, w = session()
    d = k.handle(Describe())
    assert isinstance(d, Description) and d.catalog["tools"]["to_f"]["summary"] == "Celsius to Fahrenheit."
    json.dumps(to_json(d))                                   # all of it JSON


def test_check_says_what_assigning_would_give_and_records_nothing():
    k, w = session()
    before = (w.steps, w.version)
    ok = k.handle(Check('to_f[mod.map()](wf["p"]["temp"])'))
    assert isinstance(ok, Checked) and ok.status.word == "staged" and ok.text
    bad = k.handle(Check('to_g[mod.map()](wf["p"]["temp"])'))          # kept, invalid (D52)
    assert bad.status.word == "invalid" and bad.text is None and "no tool 'to_g'" in bad.status.problems[0]["message"]
    broken = k.handle(Check('to_f[mod.map()](wf["p"]'))                 # not Python: said
    assert isinstance(broken, Refused) and "not Python" in broken.problems[0]["message"]
    assert (w.steps, w.version) == before


# ── the wire (UI1, UI2) ─────────────────────────────────────────────────────

def test_json_in_gives_json_out_the_same_field_for_field():
    k, w = session()
    reply = k.handle({"type": "GetSheet", "step": w["f"].identity, "start": 0, "stop": 1})
    assert reply == {"type": "Sheet", "step": w["f"].identity, "columns": ["f"], "row_count": 3,
                     "start": 0, "stop": 1, "rows": [[50.0]], "types": ["float"], "summaries": []}
    snap = k.handle({"type": "Snapshot"})
    assert snap["type"] == "SnapshotOf" and snap["steps"][1]["status"]["type"] == "StatusOf"
    json.dumps(snap)


@pytest.mark.parametrize("message", [GetStatus("s1"), GetSheet("s2", 5, 10), GetCell("s2", 0, "x"),
                                     Snapshot(), Describe(), Check("x")])
def test_a_public_message_round_trips_through_json(message):
    assert from_json(json.loads(json.dumps(to_json(message)))) == message


@pytest.mark.parametrize("data,says", [
    ({"type": "Nope"}, "no public message 'Nope'"),
    ({"type": "StatusOf", "step": "s1", "word": "x"}, "no public message 'StatusOf'"),   # a reply isn't sent
    ({"type": "GetStatus"}, "GetStatus needs 'step'"),
    ({"type": "GetStatus", "step": "s1", "stpe": 2}, "GetStatus has no field 'stpe'"),
    ({"step": "s1"}, 'a JSON object with a "type"'),
])
def test_only_a_public_message_is_read_from_json(data, says):
    k, w = session()
    with pytest.raises(MessageError, match=says):
        k.handle(data)


# ── changes, each made on a version (UI3), and Run (synchronous, D70) ───────

from simple_steps_core.canonical.messages import (AddStep, DefineResource, Done, MoveStep, Redo,  # noqa: E402
                                                  RemoveStep, RenameStep, Run, SetExpression, SetNotes,
                                                  Undo, SetCell)


def test_set_expression_by_id_answers_the_new_version_and_status():
    k, w = session()
    v = w.version
    done = k.handle(SetExpression(v, w["f"].identity, 'to_f[mod.map()](wf["p"][0:1]["temp"])'))
    assert isinstance(done, Done) and done.version == w.version > v
    assert done.step == w["f"].identity and done.status.word == "stale"     # it had run: changed


def test_a_change_made_on_an_older_version_is_refused_and_changes_nothing():
    k, w = session()
    v = w.version
    k.handle(SetNotes(v, w["f"].identity, "first"))
    late = k.handle(SetNotes(v, w["f"].identity, "second"))          # made on v, now v + 1
    assert isinstance(late, Refused) and late.problems[0]["condition"] == "H0"
    assert w["f"].notes == "first"


def test_refused_text_is_kept_invalid_and_done_says_so():
    k, w = session()
    done = k.handle(SetExpression(w.version, w["f"].identity, 'to_g[mod.map()](wf["p"]["temp"])'))
    assert isinstance(done, Done) and done.status.word == "invalid"
    assert w["f"].expression.written == 'to_g[mod.map()](wf["p"]["temp"])'
    broken = k.handle(SetExpression(w.version, w["f"].identity, 'to_f[mod.map()](wf["p"]'))
    assert isinstance(broken, Refused) and broken.problems[0]["condition"] == "RT0"


def test_add_rename_move_remove_by_id():
    k, w = session()
    added = k.handle(AddStep(w.version, "g", 'to_f[mod.map()](wf["p"]["temp"])', at=1))
    assert w.steps == ("p", "g", "f") and added.step == w["g"].identity
    renamed = k.handle(RenameStep(w.version, added.step, "celsius_twice"))
    assert renamed.step == added.step and "celsius_twice" in w.steps
    k.handle(MoveStep(w.version, added.step, 2))
    assert w.steps == ("p", "f", "celsius_twice")
    k.handle(RemoveStep(w.version, added.step))
    assert w.steps == ("p", "f")


def test_a_change_core_refuses_is_answered_refused_saying_why():
    k, w = session()
    reply = k.handle(RemoveStep(w.version, w["p"].identity))              # f reads it
    assert isinstance(reply, Refused) and "cannot remove 'p'" in reply.problems[0]["message"]
    assert w.steps == ("p", "f")
    dup = k.handle(AddStep(w.version, "f", 'to_f[mod.map()](wf["p"]["temp"])'))
    assert isinstance(dup, Refused) and "already exists" in dup.problems[0]["message"]


def test_undo_and_redo_a_step_or_the_workflow():
    k, w = session()
    f = w["f"].identity
    k.handle(SetExpression(w.version, f, 'to_f[mod.map()](wf["p"][0:1]["temp"])'))
    k.handle(Undo(w.version, f))
    assert w["f"].expression.written == 'to_f[mod.map()](wf["p"]["temp"])'
    k.handle(Redo(w.version, f))
    assert w["f"].expression.written == 'to_f[mod.map()](wf["p"][0:1]["temp"])'
    k.handle(AddStep(w.version, "g", 'to_f[mod.map()](wf["p"]["temp"])'))
    k.handle(Undo(w.version))
    assert w.steps == ("p", "f")


def test_define_a_resource():
    from simple_steps_core.examples.dummy_llm import tools as T
    k = Kernel(tools=[T.summarize], resources=[T.FakeLLM])
    w = k.workflow
    done = k.handle(DefineResource(w.version, "llm", "FakeLLM", {"model": "m-1"}))
    assert isinstance(done, Done) and w.resources == ("llm",)


def test_run_is_synchronous_and_answers_every_steps_status():
    k, w = session()
    k.handle(SetExpression(w.version, w["f"].identity, 'to_f[mod.map()](wf["p"][0:1]["temp"])'))
    done = k.handle(Run(w["f"].identity))
    assert done.status.word == "completed"
    assert [(s.step, s.word) for s in done.statuses] == [(w["p"].identity, "completed"),
                                                         (w["f"].identity, "completed")]
    k.handle(AddStep(w.version, "g", 'to_f[mod.map()](wf["p"]["temp"])'))
    everything = k.handle({"type": "Run"})
    assert [s["word"] for s in everything["statuses"]] == ["completed", "completed", "failed"]


def test_the_change_messages_round_trip_through_json():
    for m in (SetExpression(3, "s2", "x"), AddStep(1, "g", "x", at=0), RemoveStep(1, "s2", force=True),
              RenameStep(1, "s2", "h"), MoveStep(1, "s2", 0), SetNotes(1, "s2", "n"),
              DefineResource(1, "db", "FakeDB", {"a": 1}), Undo(1), Redo(1, "s2"), Run(), Run("s2")):
        assert from_json(json.loads(json.dumps(to_json(m)))) == m


def test_written_is_what_the_step_holds_through_notes_moves_and_undo():
    """.written was the log's latest line for the step, so an undo, a note or
    a move showed as its expression (found building the Snapshot, 2026-12-21)."""
    k, w = session()
    f, text = w["f"].identity, 'to_f[mod.map()](wf["p"]["temp"])'
    k.handle(SetNotes(w.version, f, "a note"))
    k.handle(AddStep(w.version, "g", 'to_f[mod.map()](wf["p"][0:1]["temp"])'))
    k.handle(MoveStep(w.version, f, 2))
    assert w["f"].expression.written == text
    k.handle(SetExpression(w.version, f, 'to_f[mod.map()](wf["p"][0:1]["temp"])'))
    k.handle(Undo(w.version, f))
    assert w["f"].expression.written == text
    snap = k.handle(Snapshot())
    assert next(s for s in snap.steps if s["id"] == f)["written"] == text


def test_written_survives_save_and_load(tmp_path):
    k, w = session()
    w["f"].notes = "a note"
    k.save(tmp_path)
    back = Kernel.load(tmp_path, tools=[to_f]).workflow
    assert back["f"].expression.written == 'to_f[mod.map()](wf["p"]["temp"])'


# ── the schema (UI8) ────────────────────────────────────────────────────────

def test_the_schema_is_generated_with_the_contract_and_every_message():
    from simple_steps_core.messages import PUBLIC, REPLIES, schema
    s = schema()
    assert s["contract"] == CONTRACT
    assert set(s["$defs"]) == set(PUBLIC) | set(REPLIES)
    assert [r["$ref"].rsplit("/", 1)[1] for r in s["oneOf"]] == list(PUBLIC)
    json.dumps(s)


def test_every_message_and_reply_of_a_session_fits_the_schema():
    jsonschema = pytest.importorskip("jsonschema")
    from simple_steps_core.messages import schema
    s = schema()
    sent = jsonschema.Draft202012Validator({**s, "oneOf": s["oneOf"]})
    came = jsonschema.Draft202012Validator({**s, "oneOf": s["replies"]})
    k, w = session()
    f = w["f"].identity
    for m in ({"type": "Snapshot"}, {"type": "GetStatus", "step": f}, {"type": "GetSheet", "step": f},
              {"type": "GetCell", "step": f, "row": 1, "column": "f"}, {"type": "Describe"},
              {"type": "Check", "text": 'to_f[mod.map()](wf["p"]["temp"])'},
              {"type": "SetNotes", "version": w.version, "step": f, "text": "n"},
              {"type": "AddStep", "version": w.version + 1, "name": "g", "text": "to_g()"},
              {"type": "Run"}, {"type": "GetStatus", "step": "s999"}):
        sent.validate(m)
        came.validate(k.handle(m))


def test_the_schema_refuses_what_from_json_refuses():
    jsonschema = pytest.importorskip("jsonschema")
    from simple_steps_core.messages import schema
    v = jsonschema.Draft202012Validator(schema())
    for bad in ({"type": "GetStatus"}, {"type": "GetStatus", "step": "s1", "stpe": 1},
                {"type": "StatusOf", "step": "s1", "word": "x"}, {"type": "Run", "wait": "yes"}):
        assert not v.is_valid(bad), bad


# ── each field its schema's type (airtight pass 3, owner 2026-12-23) ───────

@pytest.mark.parametrize("data,says", [
    ({"type": "RemoveStep", "version": 0, "step": "s1", "force": "false"}, "'force' is true or false"),
    ({"type": "SetExpression", "version": None, "step": "s1", "text": "x"}, "'version' is a whole number"),
    ({"type": "AddStep", "version": 0, "name": "g", "text": 5}, "'text' is text, not 5"),
    ({"type": "DefineResource", "version": 0, "name": "db", "resource_type": 1}, "'resource_type' is text or null"),
    ({"type": "GetSheet", "step": "s1", "start": True}, "'start' is a whole number"),
    ({"type": "MoveStep", "version": 0, "step": "s1", "at": 1.0}, "'at' is a whole number"),
    ({"type": "SetSection", "version": 0, "name": None, "first": "s1", "last": "s1"}, "'name' is text"),
    ({"type": "CheckProposal", "steps": "abc"}, "'steps' is a list"),
    ({"type": "Run", "wait": "yes"}, "'wait' is true or false"),
])
def test_a_field_of_the_wrong_type_is_not_a_message(data, says):
    k, w = session()
    before = (w.steps, w.version)
    with pytest.raises(MessageError, match=says):
        k.handle(data)
    assert (w.steps, w.version) == before


def test_force_false_as_text_never_removes_a_step_that_is_read():
    k, w = session()
    with pytest.raises(MessageError):
        k.handle(RemoveStep(version=w.version, step=w["p"].identity, force="false"))
    assert w.steps == ("p", "f")


def test_a_cell_value_may_be_anything_json_carries():
    k, w = session()
    reply = k.handle({"type": "SetCell", "version": w.version, "step": w["p"].identity,
                      "row": 1, "column": "temp", "value": 30})
    assert reply["type"] == "Done" and w["p"].data.sheet["temp"].tolist() == [10.0, 30.0, 20.0]


# ── what a reply carries (airtight pass 3) ──────────────────────────────────

def test_a_change_answers_every_steps_status_so_stale_readers_are_seen():
    k, w = session()
    k.handle(Run())
    reply = k.handle(SetCell(version=w.version, step=w["p"].identity, row=1, column="temp", value=30.0))
    assert [(s.step, s.word) for s in reply.statuses] == [(w["p"].identity, "completed"),
                                                          (w["f"].identity, "stale")]


def test_an_undo_with_no_step_answers_what_it_changed():
    k, w = session()
    reply = k.handle(Undo(version=w.version))                       # takes back f's run
    assert [s.word for s in reply.statuses] == [str(w[n].status) for n in w.steps]
    assert any(s.word != "failed" for s in reply.statuses if s.step == w["f"].identity)


def test_what_core_chose_is_said_through_messages():
    k, w = session()
    text = 'to_f[mod.auto()](wf["p"]["temp"])'
    checked = k.handle(Check(text))
    assert any("auto" in x for x in checked.said)
    k.handle(AddStep(version=w.version, name="a", text=text))
    step = k.handle(Snapshot()).steps[-1]
    assert step["name"] == "a" and any("auto" in x for x in step["said"])


def test_a_run_in_the_background_is_refused_until_phase_7():
    k, w = session()
    reply = k.handle({"type": "Run", "wait": False})
    assert reply["type"] == "Refused" and "phase 7" in reply["problems"][0]["message"]


@pytest.mark.parametrize("value,sent", [
    (float("inf"), {"kind": "number", "text": "inf"}), (float("-inf"), {"kind": "number", "text": "-inf"}),
    (2 ** 60, {"kind": "number", "text": str(2 ** 60)}), (2 ** 53, 2 ** 53), (float("nan"), None)])
def test_every_reply_is_strict_json(value, sent):
    from simple_steps_core.messages import jsonable
    assert jsonable(value) == sent
    json.dumps(jsonable(value), allow_nan=False)


def test_a_sheet_with_an_infinity_is_strict_json():
    k = Kernel(tools=[to_f])
    w = k.workflow
    w["p"] = pd.DataFrame({"x": [float("inf"), 1.0], "big": [2 ** 60, 1]})
    sheet = k.handle({"type": "GetSheet", "step": w["p"].identity})
    json.dumps(sheet, allow_nan=False)
    assert sheet["rows"][0] == [{"kind": "number", "text": "inf"}, {"kind": "number", "text": str(2 ** 60)}]
