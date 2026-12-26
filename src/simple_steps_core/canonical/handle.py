"""``k.handle``: each public message to the one place that answers it
(system/kernel/handle.md, K1–K4). It routes; what a step's status or sheet
is stays the kernel's and the workflow's. Imports nothing of the kernel: it's
given one (test_boundaries' ratchet).

A1 (D69, D70): access, Check, the changes (each made on a version: UI3) and
Run (synchronous), over what's built.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from .messages import (AddStep, Cancel, Queued, Check, Checked, CheckedProposal, CheckProposal, CellOf, Clear, DefineResource, Refresh, Describe, Description, Done,
                       GetCell, GetSheet, GetStatus, Message, MessageError, MoveStep, Redo, Refused,
                       RemoveSection, RemoveStep, RenameSection, RenameStep, Restart, Run, RunSection, SetCell, SetExpression,
                       SetNotes, SetSection, Sheet, Snapshot, SnapshotOf, StatusOf, Undo, CONTRACT, from_json,
                       jsonable)


def handle(kernel: Any, message: Message | Mapping) -> Message:
    """The reply to *message*: a dataclass, or its JSON (then the reply's
    JSON too). A message that can't be done is answered ``Refused``; only a
    message that isn't one raises (MessageError)."""
    if isinstance(message, Mapping):                    # the wire: JSON in, JSON out
        from .messages import to_json
        return to_json(handle(kernel, from_json(message)))
    route = ROUTES.get(type(message))
    if route is None:
        raise MessageError(f"no public message {type(message).__name__!r}")
    from .messages import to_json
    from_json(to_json(message))                         # its fields the types JSON would need (UI8)
    from .text import NotPython
    version = getattr(message, "version", None)
    if version is not None and version != kernel.workflow.version:          # UI3
        return Refused((_problem("H0", f"made on version {version}; the workflow is at "
                                       f"{kernel.workflow.version}", "read the Snapshot again"),))
    try:
        return route(kernel, message)
    except _NoStep as e:
        return Refused((_problem("H1", str(e), "the steps' ids are in the Snapshot"),))
    except NotPython as e:                              # Python's own error: said, not kept (D52)
        return Refused((_problem("RT0", str(e), "write it as Python"),))
    except (ValueError, KeyError, IndexError, TypeError) as e:     # a change core won't make: said
        return Refused((_problem("H3", e.args[0] if e.args else str(e)),))


class _NoStep(KeyError):
    def __str__(self) -> str:
        return self.args[0]


def _problem(condition: str, message: str, fix: str | None = None) -> dict:
    return {"condition": condition, "message": message, "fix": fix}


def _problems(problems: Any) -> tuple:
    return tuple(_problem(p.condition, p.message, p.fix) for p in problems)


def _name(kernel: Any, identity: str) -> str:
    """The step whose identity is *identity* (D70): its name now."""
    w = kernel.workflow
    for name in w.steps:
        if w[name].identity == identity:
            return name
    raise _NoStep(f"no step with id {identity!r}")


def _status(kernel: Any, name: str) -> StatusOf:
    w = kernel.workflow
    st = w[name].status
    return StatusOf(w[name].identity, str(st), st.why, _problems(st.problems),
                    tuple(str(x) for x in st.warnings))


# ── access ──────────────────────────────────────────────────────────────────

def _snapshot(kernel: Any, message: Snapshot) -> SnapshotOf:
    w = kernel.workflow
    steps = []
    for name in w.steps:
        step = w[name]
        e = step.expression
        steps.append({"id": step.identity, "name": name, "status": _status(kernel, name),
                      "written": e.written, "text": e.text, "said": list(e.said),
                      "reads": [w[r].identity for r in e.reads if r in w.steps]})
    return SnapshotOf(CONTRACT, w.version, tuple(steps), tuple(w.resources), _sections(kernel))


def _sections(kernel: Any) -> tuple:
    """Each section in order (the app's A1): its name, its steps by id, its
    status (its worst step's), why, and the steps that aren't completed."""
    w = kernel.workflow
    out = []
    for name, section in w.sections.items():
        st = section.status
        out.append({"name": name, "steps": [w[m].identity for m in section.steps], "status": str(st),
                    "why": st.why, "needs_run": [w[m].identity for m in st.needs_run]})
    return tuple(out)


def _get_status(kernel: Any, message: GetStatus) -> StatusOf:
    return _status(kernel, _name(kernel, message.step))


def _get_sheet(kernel: Any, message: GetSheet) -> Sheet:
    name = _name(kernel, message.step)
    data = kernel.workflow[name].data
    sheet = data.sheet
    odd = {(int(r["row"]), str(r["column"])): (str(r["state"]), None if r["why"] is None else str(r["why"]))
           for _, r in data.ledger.cells.iterrows()}
    columns = [str(c) for c in sheet.columns]
    typed = {str(r["column"]): (None if r["type"] is None else str(r["type"]))
             for _, r in data.ledger.columns.iterrows()}
    start, stop = max(0, message.start), max(0, min(message.stop, len(sheet)))
    from .cell_types import summary_of
    rows, summaries = [], []
    for position in range(start, stop):
        row = []
        for i, column in enumerate(columns):
            if (position, column) in odd:
                state, why = odd[(position, column)]
                row.append({"state": state, "why": why})
            else:
                value = sheet.iat[position, i]
                row.append(jsonable(value))
                kind, summary = summary_of(value, kernel.cell_types)
                if kind is not None:
                    summaries.append({"row": position, "column": column, "cell_type": kind,
                                      "summary": summary})
        rows.append(row)
    return Sheet(message.step, tuple(columns), len(sheet), start, max(start, stop), tuple(rows),
                 tuple(typed.get(c) for c in columns), tuple(summaries))


def _get_cell(kernel: Any, message: GetCell) -> Message:
    name = _name(kernel, message.step)
    try:
        c = kernel.workflow[name].data.cell(message.row, message.column)
    except KeyError as e:
        return Refused((_problem("H2", str(e.args[0])),))
    return CellOf(message.step, message.row, message.column, c.state,
                  jsonable(c.value) if c.state == "known" else None, c.why, tuple(c.sources),
                  c.cell_type, c.summary)


def _describe(kernel: Any, message: Describe) -> Description:
    return Description(jsonable(kernel.catalog.describe()))


# ── exploring ───────────────────────────────────────────────────────────────

def _check(kernel: Any, message: Check) -> Message:
    from .text import NotPython
    try:
        c = kernel.workflow.check(message.text)
    except NotPython as e:                              # Python's own error: said, not kept (D52)
        return Refused((_problem("RT0", str(e), "write it as Python"),))
    st = c.status
    return Checked(c.expression.text, c.expression.written,
                   StatusOf("", str(st), st.why, _problems(st.problems), tuple(str(x) for x in st.warnings)),
                   tuple(c.expression.said))


def _check_proposal(kernel: Any, message: CheckProposal) -> CheckedProposal:
    w = kernel.workflow
    ids = {w[n].identity: n for n in w.steps}
    missing = [i for i in message.remove if i not in ids]
    if missing:
        raise _NoStep(f"no step with id {missing[0]!r}")
    steps = [(str(s["name"]), s["text"]) for s in message.steps]
    got = w.check_proposal(steps, [ids[i] for i in message.remove])
    out = []
    for n, c in got.steps.items():
        st = c.status
        out.append({"name": n, "id": w[n].identity if n in w.steps else None,
                    "text": c.expression.text if c.expression is not None else None,
                    "written": c.expression.written if c.expression is not None else None,
                    "said": list(c.expression.said) if c.expression is not None else [],
                    "status": StatusOf(w[n].identity if n in w.steps else "", str(st), st.why,
                                       _problems(st.problems), tuple(str(x) for x in st.warnings))})
    return CheckedProposal(got.order, tuple(out), _problems(got.problems), got.ok)


# ── changes ─────────────────────────────────────────────────────────────────

def _done(kernel: Any, name: str | None) -> Done:
    """The reply to a change: the version, the step it named, and every
    step's status, so readers a change turned stale are seen at once."""
    w = kernel.workflow
    every = tuple(_status(kernel, n) for n in w.steps)
    if name is None or name not in w.steps:
        return Done(w.version, None, None, every)
    return Done(w.version, w[name].identity, _status(kernel, name), every)


def _set_cell(kernel: Any, message: SetCell) -> Done:
    name = _name(kernel, message.step)
    kernel.workflow.set_cell(name, message.row, message.column, message.value)
    return _done(kernel, name)


def _set_expression(kernel: Any, message: SetExpression) -> Done:
    name = _name(kernel, message.step)
    kernel.workflow[name] = message.text
    return _done(kernel, name)


def _add_step(kernel: Any, message: AddStep) -> Done:
    w = kernel.workflow
    if message.name in w.steps:
        raise ValueError(f"{message.name!r} already exists: SetExpression changes it")
    if message.at is None:
        w[message.name] = message.text
    else:
        w.insert(message.at, message.name, message.text)
    return _done(kernel, message.name)


def _remove_step(kernel: Any, message: RemoveStep) -> Done:
    kernel.workflow.remove(_name(kernel, message.step), force=message.force)
    return _done(kernel, None)


def _rename_step(kernel: Any, message: RenameStep) -> Done:
    kernel.workflow.rename(_name(kernel, message.step), message.name)
    return _done(kernel, message.name)


def _move_step(kernel: Any, message: MoveStep) -> Done:
    name = _name(kernel, message.step)
    kernel.workflow.move(name, message.at)
    return _done(kernel, name)


def _set_notes(kernel: Any, message: SetNotes) -> Done:
    name = _name(kernel, message.step)
    kernel.workflow._set_notes(name, message.text)
    return _done(kernel, name)


def _define_resource(kernel: Any, message: DefineResource) -> Done:
    kernel.workflow.define(message.name, message.resource_type, **dict(message.settings))
    return _done(kernel, None)


def _undo(kernel: Any, message: Undo) -> Done:
    if message.only not in (None, "workflow"):
        raise ValueError(f'Undo only= takes "workflow", not {message.only!r}')
    if message.step is None:
        kernel.workflow.undo() if message.only == "workflow" else kernel.undo()
        return _done(kernel, None)
    name = _name(kernel, message.step)
    kernel.workflow[name].undo()
    return _done(kernel, name)


def _redo(kernel: Any, message: Redo) -> Done:
    if message.only not in (None, "workflow"):
        raise ValueError(f'Redo only= takes "workflow", not {message.only!r}')
    if message.step is None:
        kernel.workflow.redo() if message.only == "workflow" else kernel.redo()
        return _done(kernel, None)
    name = _name(kernel, message.step)
    kernel.workflow[name].redo()
    return _done(kernel, name)


def _clear(kernel: Any, message: Clear) -> Done:
    w = kernel.workflow
    if message.step is None:                            # every computed step (D76)
        w.clear()
        return Done(w.version, None, None, tuple(_status(kernel, n) for n in w.steps))
    name = _name(kernel, message.step)
    w[name].clear()
    return _done(kernel, name)


def _restart(kernel: Any, message: Restart) -> Done:
    w = kernel.workflow
    kernel.restart()
    return Done(w.version, None, None, tuple(_status(kernel, n) for n in w.steps))


def _refresh(kernel: Any, message: Refresh) -> Done:
    name = _name(kernel, message.step)
    kernel.workflow[name].refresh()
    return _done(kernel, name)


def _run(kernel: Any, message: Run) -> Done:
    """Synchronous in a1 (D70): the reply when the run ends, every step's status."""
    w = kernel.workflow
    if message.only not in (None, "failed"):
        raise ValueError(f'Run only= takes "failed", not {message.only!r}')
    if not message.wait:                                # in the background: Queued now, events pushed
        if message.target is None:
            job = w.run(only=message.only, wait=False)
        else:
            job = w[_name(kernel, message.target)].run(only=message.only, wait=False)
        return Queued(job.id, w.version)
    if message.target is None:
        w.run(only=message.only)                        # carries on past a failure (D50)
        name = None
    else:
        name = _name(kernel, message.target)
        w[name].run(only=message.only)
    done = _done(kernel, name)
    return Done(done.version, done.step, done.status, tuple(_status(kernel, n) for n in w.steps))


def _cancel(kernel: Any, message: Cancel) -> Done:
    """Stop job *job*, or the run going and every job waiting (phase 7)."""
    kernel.cancel(message.job)                          # an unknown job: KeyError, Refused
    w = kernel.workflow
    return Done(w.version, None, None, tuple(_status(kernel, n) for n in w.steps))


def _set_section(kernel: Any, message: SetSection) -> Done:
    kernel.workflow.section(message.name, first=_name(kernel, message.first),
                            last=_name(kernel, message.last))
    return _done(kernel, None)


def _remove_section(kernel: Any, message: RemoveSection) -> Done:
    kernel.workflow.unsection(message.name)
    return _done(kernel, None)


def _rename_section(kernel: Any, message: RenameSection) -> Done:
    kernel.workflow.rename_section(message.name, message.new)
    return _done(kernel, None)


def _run_section(kernel: Any, message: RunSection) -> Done:
    """Synchronous in a1 (D70): the reply when the section's run ends, every member's status."""
    w = kernel.workflow
    if message.name not in w.sections:
        raise KeyError(f"no section {message.name!r}: the sections are {', '.join(w.sections) or 'none'}")
    w.sections[message.name].run()
    return Done(w.version, None, None, tuple(_status(kernel, m) for m in w.sections[message.name].steps))


#: each public message → its one handler (K2)
ROUTES: dict[type, Callable[[Any, Any], Message]] = {
    Snapshot: _snapshot, GetStatus: _get_status, GetSheet: _get_sheet, GetCell: _get_cell,
    Describe: _describe, Check: _check, CheckProposal: _check_proposal,
    SetExpression: _set_expression, SetCell: _set_cell, AddStep: _add_step, RemoveStep: _remove_step,
    RenameStep: _rename_step, MoveStep: _move_step, SetNotes: _set_notes,
    DefineResource: _define_resource, Undo: _undo, Redo: _redo, Run: _run,
    Clear: _clear, Restart: _restart, Refresh: _refresh, Cancel: _cancel, SetSection: _set_section, RemoveSection: _remove_section,
    RenameSection: _rename_section, RunSection: _run_section,
}
