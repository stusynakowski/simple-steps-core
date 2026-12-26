"""The kernel's messages (system/kernel/handle.md; system/interface.md): what
Python and the UI send to ``k.handle`` and what comes back, each a small
dataclass, the same field for field as JSON (UI2). Steps are named by their
identity, never their name (D70). Data only: what a message means is its
handler's (handle.py), never this module's (K1).

    k.handle(GetStatus(step="s2"))                      # Python: the dataclass
    k.handle({"type": "GetStatus", "step": "s2"})       # the wire: its JSON

A1 (D69, D70): access, Check, the changes (each made on a version) and Run
(synchronous); the JSON Schema follows.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

#: the contract the app pins (interface.md UI8)
CONTRACT = "2.0.0a5"


class MessageError(ValueError):
    """JSON that isn't a public message: its type unknown or internal, a
    field missing or not its own (UI1)."""


@dataclass(frozen=True)
class Message:
    """A message: its type is its class's name."""


# ── access (public; never recorded) ─────────────────────────────────────────

@dataclass(frozen=True)
class Snapshot(Message):
    """The workflow's structure and every step's status (IQ2: what a client
    reads on connecting)."""


@dataclass(frozen=True)
class GetStatus(Message):
    step: str                                   # its identity (D70)


@dataclass(frozen=True)
class GetSheet(Message):
    """A page of a step's sheet: rows *start* to *stop* (UI6)."""
    step: str
    start: int = 0
    stop: int = 100


@dataclass(frozen=True)
class GetCell(Message):
    step: str
    row: int
    column: str


@dataclass(frozen=True)
class Describe(Message):
    """The catalog: tools, resource types, ready-made resources, as data."""


# ── exploring (public; never recorded) ──────────────────────────────────────

@dataclass(frozen=True)
class Check(Message):
    """What assigning *text* would give, after the last step: nothing recorded."""
    text: str



@dataclass(frozen=True)
class CheckProposal(Message):
    """What a proposal would give, nothing recorded: *steps*, each ``{name,
    text}`` (a name that exists changes that step; a new one goes after the
    step listed before it), and the steps to *remove*, by id (D70)."""
    steps: tuple = ()
    remove: tuple = ()

# ── changes (public; recorded; each made on a version, UI3) ────────────────

@dataclass(frozen=True)
class SetExpression(Message):
    """Step *step*'s expression is *text* (refused text is kept, invalid: D52)."""
    version: int
    step: str
    text: str


@dataclass(frozen=True)
class AddStep(Message):
    """A new step *name*, *text* its expression, at position *at* (the end
    when None)."""
    version: int
    name: str
    text: str
    at: int | None = None


@dataclass(frozen=True)
class RemoveStep(Message):
    version: int
    step: str
    force: bool = False


@dataclass(frozen=True)
class RenameStep(Message):
    version: int
    step: str
    name: str


@dataclass(frozen=True)
class MoveStep(Message):
    version: int
    step: str
    at: int


@dataclass(frozen=True)
class SetCell(Message):
    """One cell of data step *step* set to *value* (row by number, column
    by name); a computed step's cells are refused (owner, 2026-12-22)."""
    version: int
    step: str
    row: int
    column: str
    value: Any = None


@dataclass(frozen=True)
class SetNotes(Message):
    version: int
    step: str
    text: str


@dataclass(frozen=True)
class DefineResource(Message):
    """Resource *name*: its type's name (None for a ready-made one) and
    settings. (Not ``type``: that's every message's own key on the wire.)"""
    version: int
    name: str
    resource_type: str | None = None
    settings: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Undo(Message):
    """Undo step *step*'s latest change (D44); with no step, the last thing
    done anywhere, as Ctrl-Z (``k.undo()``, owner 2026-12-22); *only*
    ``"workflow"``: the workflow's own latest action (D57)."""
    version: int
    step: str | None = None
    only: str | None = None


@dataclass(frozen=True)
class Redo(Message):
    """Redo step *step*'s latest undone change; with no step, what the last
    Undo with no step took back (``k.redo()``); *only* ``"workflow"``: the
    workflow's own (D57)."""
    version: int
    step: str | None = None
    only: str | None = None


@dataclass(frozen=True)
class Clear(Message):
    """Forget step *step*'s outputs (kept for undo, D44) and its memo: it's
    staged again, nothing runs. With no step, every computed step's (D76)."""
    version: int
    step: str | None = None


@dataclass(frozen=True)
class Restart(Message):
    """The kernel started again (D76): every output and cache dropped, the
    expressions and metadata kept, every computed step staged; not undone."""
    version: int


@dataclass(frozen=True)
class Refresh(Message):
    """Clear step *step*, then run it: the tool called again though nothing
    in its recipe changed (a source whose world changed). Synchronous (D70)."""
    version: int
    step: str


@dataclass(frozen=True)
class Run(Message):
    """Run step *target* (what it reads first), or the whole workflow when
    None. Synchronous in a1: the reply comes when the run ends (D70).
    *only* ``"failed"``: just the failed, caught and blocked cells called
    again, every other cell kept (plan.md piece 10). *wait* false: run in
    the background, the reply ``Queued {job}`` at once, the job's events
    pushed to ``k.subscribe``'s listeners (phase 7, owner 2026-12-23)."""
    target: str | None = None
    wait: bool = True
    version: int | None = None
    only: str | None = None



@dataclass(frozen=True)
class SetSection(Message):
    """Steps *first* to *last* (ids) as one section, *name*; a name again
    replaces it; a step is in one section (M6, sections.md; the app's A1)."""
    version: int
    name: str
    first: str
    last: str


@dataclass(frozen=True)
class RemoveSection(Message):
    """Section *name* removed; its steps stay."""
    version: int
    name: str


@dataclass(frozen=True)
class RenameSection(Message):
    """Section *name* is now *new*; its steps stay in it."""
    version: int
    name: str
    new: str


@dataclass(frozen=True)
class RunSection(Message):
    """Run section *name*'s steps, in order, and only them: an input outside
    it is read as it is (D7). Synchronous in a1 (D70): the reply is ``Done``,
    ``statuses`` every member's."""
    name: str
    version: int | None = None

@dataclass(frozen=True)
class Cancel(Message):
    """Stop job *job* between calls; with none, the run going now (in the
    background or not) and every job waiting. The cells done are kept, the
    rest not reached; running it again calls only those (owner, 2026-12-23)."""
    job: str | None = None


# ── replies ─────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Queued(Message):
    """``Run {wait: false}`` taken: job *job* runs in the background, its
    events pushed to ``k.subscribe``'s listeners."""
    job: str
    version: int

@dataclass(frozen=True)
class Done(Message):
    """Done: the workflow's version now, the step it was about (None for the
    workflow), its status, and every step's status after it (after a
    RunSection, every member's), so a reader the change turned stale is seen."""
    version: int
    step: str | None = None
    status: Any = None
    statuses: tuple = ()


@dataclass(frozen=True)
class Refused(Message):
    """The message couldn't be done: why, as problems (condition, message, fix)."""
    problems: tuple = ()


@dataclass(frozen=True)
class StatusOf(Message):
    step: str
    word: str
    why: str | None = None
    problems: tuple = ()
    warnings: tuple = ()


@dataclass(frozen=True)
class SnapshotOf(Message):
    """The workflow at *version*: its steps in order, each ``{id, name,
    status, written, text, reads}``, its resources by name, and its sections
    in order, each ``{name, steps, status, why, needs_run}`` (steps by id)."""
    contract: str
    version: int
    steps: tuple = ()
    resources: tuple = ()
    sections: tuple = ()


@dataclass(frozen=True)
class Sheet(Message):
    """A page of a step's sheet: each row's cells, a known cell as its value
    (``jsonable``) and any other as ``{"state", "why"}``; and each known cell
    richer than text or a number, its cell type and summary (M11)."""
    step: str
    columns: tuple
    row_count: int
    start: int
    stop: int
    rows: tuple = ()
    types: tuple = ()                           # each column's type, by name, as the ledger has it
    summaries: tuple = ()                       # each typed cell, {row, column, cell_type, summary} (M11)


@dataclass(frozen=True)
class CellOf(Message):
    step: str
    row: int
    column: str
    state: str
    value: Any = None
    why: str | None = None
    sources: tuple = ()
    cell_type: str | None = None                # what it holds, said (M11): None for a plain value
    summary: str | None = None


@dataclass(frozen=True)
class Description(Message):
    catalog: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Checked(Message):
    """What assigning the text would give: its canonical text (None when
    refused), what was written, and the status it would have."""
    text: str | None
    written: str | None
    status: StatusOf | None = None
    said: tuple = ()                            # what core chose for it, said (auto's choice, a take)


@dataclass(frozen=True)
class CheckedProposal(Message):
    """A proposal checked: the step names in their *order* after it, each
    proposed step ``{name, id, text, written, said, status}`` (id None for a new
    one), and the proposal's own *problems*; *ok* when none and no proposed
    step is invalid."""
    order: tuple
    steps: tuple = ()
    problems: tuple = ()
    ok: bool = True


# ── events: pushed to k.subscribe's listeners as a job runs (phase 7) ─────

@dataclass(frozen=True)
class JobStarted(Message):
    """Job *job* started: step *step* (its id), or the whole workflow (None)."""
    job: str
    step: str | None = None


@dataclass(frozen=True)
class CellsFilled(Message):
    """Step *step* has had *done* of its *total* calls (at most ten a second
    a step, and its last)."""
    job: str
    step: str
    done: int
    total: int


@dataclass(frozen=True)
class StatusChanged(Message):
    """Step *step* landed: its status, and every step's after it (its
    readers stale, say)."""
    job: str
    step: str
    status: StatusOf
    statuses: tuple = ()


@dataclass(frozen=True)
class JobEnded(Message):
    """Job *job* ended: *cancelled* or not, every step's status, and why it
    couldn't run at all when it couldn't (*problems*)."""
    job: str
    cancelled: bool = False
    statuses: tuple = ()
    problems: tuple = ()


#: what a client may send (UI1): only these are read from JSON
PUBLIC: dict[str, type] = {c.__name__: c for c in (
    Snapshot, GetStatus, GetSheet, GetCell, Describe, Check, CheckProposal,
    SetExpression, SetCell, AddStep, RemoveStep, RenameStep, MoveStep, SetNotes, DefineResource, Undo, Redo,
    Clear, Restart, Refresh, Run, Cancel, SetSection, RemoveSection, RenameSection, RunSection)}
#: what comes back
REPLIES: dict[str, type] = {c.__name__: c for c in (Done, Refused, StatusOf, SnapshotOf, Sheet, CellOf,
                                                     Description, Checked, CheckedProposal, Queued)}
#: what a job pushes to k.subscribe's listeners
EVENTS: dict[str, type] = {c.__name__: c for c in (JobStarted, CellsFilled, StatusChanged, JobEnded)}


# ── JSON, both ways (UI2) ───────────────────────────────────────────────────

def to_json(message: Message) -> dict:
    """*message* as JSON: ``{"type": its class, **its fields}``."""
    out = {"type": type(message).__name__}
    for f in dataclasses.fields(message):
        out[f.name] = _json_field(getattr(message, f.name))
    return out


def _json_field(value: Any) -> Any:
    if isinstance(value, Message):
        return to_json(value)
    if isinstance(value, (list, tuple)):
        return [_json_field(v) for v in value]
    if isinstance(value, Mapping):
        return {str(k): _json_field(v) for k, v in value.items()}
    return value


def from_json(data: Mapping, kinds: Mapping[str, type] = PUBLIC) -> Message:
    """The message *data* spells: only a public one (UI1), its fields its
    own, the ones without a default given."""
    if not isinstance(data, Mapping) or not isinstance(data.get("type"), str):
        raise MessageError('a message is a JSON object with a "type"')
    kind = kinds.get(data["type"])
    if kind is None:
        raise MessageError(f"no public message {data['type']!r}: they are {', '.join(kinds)}")
    fields = {f.name: f for f in dataclasses.fields(kind)}
    unknown = sorted(set(data) - set(fields) - {"type"})
    if unknown:
        raise MessageError(f"{data['type']} has no field {unknown[0]!r}: its fields are "
                           f"{', '.join(fields) or 'none'}")
    missing = [n for n, f in fields.items() if n not in data and f.default is dataclasses.MISSING
               and f.default_factory is dataclasses.MISSING]
    if missing:
        raise MessageError(f"{data['type']} needs {missing[0]!r}")
    import typing
    hints = typing.get_type_hints(kind)
    for n in fields:                                    # each field the type the schema says (UI8)
        if n in data and not _fits(hints[n], data[n]):
            raise MessageError(f"{data['type']}'s {n!r} is {_json_kind(hints[n])}, not {data[n]!r}")
    return kind(**{n: data[n] for n in fields if n in data})


def _fits(hint: Any, value: Any) -> bool:
    """*value* is what *hint* allows, as JSON spells it: true is not a
    number, a number is not text, null only where the field may be empty."""
    import types
    import typing
    if hint is Any:
        return True
    origin, args = typing.get_origin(hint), typing.get_args(hint)
    if origin in (typing.Union, types.UnionType):
        return any(_fits(a, value) for a in args)
    if hint is type(None):
        return value is None
    base = origin or hint
    if base is bool:
        return isinstance(value, bool)
    if base is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if base is float:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    if base in (tuple, list):
        return isinstance(value, (list, tuple))
    if base is dict:
        return isinstance(value, Mapping)
    return isinstance(value, base) if isinstance(base, type) else True


def _json_kind(hint: Any) -> str:
    """*hint* in JSON's words: "a whole number", "text or null"."""
    import types
    import typing
    origin, args = typing.get_origin(hint), typing.get_args(hint)
    if origin in (typing.Union, types.UnionType):
        return " or ".join(_json_kind(a) for a in args)
    words = {str: "text", int: "a whole number", bool: "true or false", float: "a number",
             dict: "an object", tuple: "a list", list: "a list", type(None): "null"}
    return words.get(origin or hint, "something else")


# ── a value as JSON carries it ──────────────────────────────────────────────

def jsonable(value: Any) -> Any:
    """A value as JSON carries it, the same on every layer: numpy's scalars
    and 1-d arrays as Python's, a tuple as a list, a missing value (None,
    NaN, pandas' NA and NaT) as None; an infinity, or a whole number past
    2**53 (where JavaScript loses digits), as ``{"kind": "number", "text"}``,
    so every reply is strict JSON. A rich value is described by its kind
    (``{"kind": ...}``), never sent whole (UI6): an array of 2+ dimensions
    by its shape, dtype and a hash of its bytes; a table in a cell by its
    columns and rows; a figure by its JSON. Anything else as its text, and
    never a memory address."""
    if value is None:
        return None
    if type(value).__name__ == "Stored":                    # a big cell on disk (D74): as its value
        return value.described
    if type(value).__name__ in ("NAType", "NaTType"):      # pandas' missing markers
        return None
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, int):                   # past 2**53 a JavaScript number loses digits: as text
        return int(value) if abs(value) <= 2 ** 53 else {"kind": "number", "text": str(int(value))}
    if isinstance(value, str):
        return str(value)
    if isinstance(value, float):                 # numpy's float64 is a float too
        if math.isnan(value):
            return None
        if math.isinf(value):                    # strict JSON has no infinity: said, never dropped
            return {"kind": "number", "text": "inf" if value > 0 else "-inf"}
        return float(value)
    if isinstance(value, Mapping):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if hasattr(value, "ndim") and hasattr(value, "tobytes") and value.ndim >= 2:
        return {"kind": "array", "shape": list(value.shape), "dtype": str(value.dtype),
                "sha1": hashlib.sha1(value.tobytes()).hexdigest()[:12]}
    if hasattr(value, "columns") and hasattr(value, "itertuples"):         # a table in a cell
        return {"kind": "table", "columns": [str(c) for c in value.columns],
                "rows": [jsonable(list(r)) for r in value.itertuples(index=False)]}
    if hasattr(value, "to_plotly_json"):                                   # a figure
        figure = value.to_plotly_json()
        figure.get("layout", {}).pop("template", None)
        return {"kind": "figure", **jsonable(figure)}
    if hasattr(value, "tolist"):                 # numpy array or scalar
        return jsonable(value.tolist())
    if hasattr(value, "item"):
        return jsonable(value.item())
    text = str(value)
    return {"kind": type(value).__name__} if " at 0x" in text else text


# ── the schema (UI8): generated from the dataclasses, never written by hand ──

def schema() -> dict:
    """The messages' JSON Schema (draft 2020-12), with the contract version:
    every message under ``$defs``; ``oneOf`` the public ones a client may send
    (UI1), and ``replies`` the ones that come back."""
    import typing
    defs = {}
    for name, kind in {**PUBLIC, **REPLIES, **EVENTS}.items():
        hints = typing.get_type_hints(kind)
        properties: dict = {"type": {"const": name}}
        required = ["type"]
        for f in dataclasses.fields(kind):
            properties[f.name] = _schema_of(hints[f.name])
            if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING:
                required.append(f.name)
        defs[name] = {"type": "object", "description": (kind.__doc__ or name).strip().split("\n\n")[0],
                      "properties": properties, "required": required, "additionalProperties": False}
    return {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": f"https://simple-steps/core/messages/{CONTRACT}", "title": "simple-steps-core messages",
            "contract": CONTRACT, "$defs": defs,
            "oneOf": [{"$ref": f"#/$defs/{n}"} for n in PUBLIC],
            "replies": [{"$ref": f"#/$defs/{n}"} for n in REPLIES],
            "events": [{"$ref": f"#/$defs/{n}"} for n in EVENTS]}


def _schema_of(hint: Any) -> dict:
    import types
    import typing
    if hint is Any:
        return {}
    origin, args = typing.get_origin(hint), typing.get_args(hint)
    if origin in (typing.Union, types.UnionType):
        return {"anyOf": [_schema_of(a) for a in args]}
    if hint is type(None):
        return {"type": "null"}
    if isinstance(hint, type) and issubclass(hint, Message):
        return {"$ref": f"#/$defs/{hint.__name__}"}
    plain = {str: "string", int: "integer", bool: "boolean", float: "number", dict: "object",
             tuple: "array", list: "array"}
    base = origin or hint
    if base in plain:
        return {"type": plain[base]}
    return {}
