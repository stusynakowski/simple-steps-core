"""What core means to build and hasn't yet: one list, said the same way
everywhere (owner, 2026-12-15: "a safe way to say hey want to build this but
we need to make sure it actually works").

Each feature says what it is, the decision behind it, and the piece that
brings it. A feature whose **name is decided** has a stub where it will live
(``k.handle``, ``mod.label``, ``wf["p"]["x"].to_dict()``): calling it, or
writing it in a step's text, says it is planned and stops there, never doing
something else in its place. A feature whose name isn't decided yet is in
the list only: nothing names it before the owner does.

Safe by construction: a stub changes nothing that exists, is never saved or
hashed, and is never counted as built (``scripts/capabilities.py`` lists
these as ✗). When a feature is built its entry says ``built`` and its stub
goes; ``tests/canonical/test_planned.py`` fails while either is left behind.

For the app: ``is_built(name)`` lets it put its side in place before core
has a feature, lit when core ships it.

No imports: the language reads this too, and stays pandas-free.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


class NotBuiltYet(NotImplementedError):
    """A planned feature, called: what it will be, and when it comes."""


@dataclass(frozen=True)
class Feature:
    name: str                       # how it's written, when decided; else what it does
    what: str
    decided: str                    # the decision or plan entry behind it
    arrives: str                    # the piece that brings it
    built: bool = False
    stub: bool = False              # a stub stands where it will live (its name is decided)


FEATURES: dict[str, Feature] = {f.name: f for f in (
    Feature("k.handle", "the app's message interface: one call per message (snapshot, "
            "view, versioned edits, run, events), its JSON Schema and contract version",
            "plan.md phase 6; 016 M8", "phase 6, 2.0.0a1", built=True),
    Feature("lazy runs", "a changed cell makes only the cells that read it stale, and only "
            "those are computed again; [-1] is the last row now",
            "D51, D58, D60", "2.0.0a1 (D69)", built=True),
    Feature("folds", "a fold: f(acc, row…) called once per row, in order, acc the value so far "
            "(mod.fold(initial=, by=))", "D65, D73", "2.0.0a1 (D69)", built=True),
    Feature("set one cell", "change one cell of a data step where you see it, one line: "
            'w["p"][row]["column"] = value, SetCell; a computed step\'s cells refused',
            "scripts/capabilities.py; proposed 2026-12-15; named 2026-12-22", "after 2.0.0a2",
            built=True),
    Feature("mod.label", "a label column, the same value on every row: "
            'mod.label(group="control")', "D67", "the grammar items", stub=True),
    Feature("mod.output.label", "mod.label's longhand, an output modifier", "D67",
            "the grammar items", stub=True),
    Feature(".to_dict()", "a pick arriving as each row's dict, one call per row", "D54",
            "plan.md piece 4", stub=True),
    Feature(".to_frame()", "a pick arriving as one DataFrame, one call", "D54",
            "plan.md piece 4", stub=True),
    Feature(".each()", "a pick arriving cell by cell, one call per cell", "D54",
            "plan.md piece 4", stub=True),
    Feature("plain calls", "a plain call reading the workflow is a step (X1)", "cleanup.md X1",
            "the grammar items"),
    Feature("re-run failed cells", "run again only the cells that failed, caught or blocked, "
            "every other cell kept: f.run(only=\"failed\"), w.run(only=\"failed\"), "
            "Run {target, only: \"failed\"}", "plan.md piece 10, D77",
            "the grammar items", built=True),
    Feature("check a proposal", "check several steps and removals together, each read in "
            "the order they'd end in, nothing recorded: w.check_proposal(steps, remove), "
            "CheckProposal (a step still reading a removed one said)",
            "the agent's need, 2026-12-21; named 2026-12-22", "after 2.0.0a1", built=True),
    Feature("cell summary", "a cell's type and its summary (\"64×64 RGB image\", "
            "\"bar chart · 1 trace\"), for the agent and a Python session: Cell.summary, "
            "CellOf, Sheet.summaries, Kernel(cell_types=[…]); the app keeps rendering",
            "core-handover M11; owner, 2026-12-22", "after 2.0.0a1", built=True),
    Feature("cancel and progress", "run in the background and hear its progress, pushed; "
            "cancel between calls, the cells done kept: w.run(wait=False), k.subscribe, "
            "k.cancel(), Run {wait: false}, Cancel {job}", "plan.md phase 7, D82", "phase 7",
            built=True),
    Feature("time limits", "mod.timeout(seconds=…): a call that overruns stopped, its cell "
            "failed; the step's calls in their own process", "OM36, D82, D83", "phase 7",
            built=True),
)}


def say(name: str) -> str:
    """What a planned feature is, and when it comes: the message it stops with."""
    f = FEATURES[name]
    return (f"{f.name} is planned, not built yet: {f.what} ({f.decided}; arrives with "
            f"{f.arrives}). What works today: scripts/capabilities.py")


def is_built(name: str) -> bool:
    """Whether a listed feature is built. A name not in the list is an error,
    never a guess: the list says every name it knows."""
    if name not in FEATURES:
        raise KeyError(f"{name!r} isn't a listed feature; the list: {', '.join(FEATURES)}")
    return FEATURES[name].built


def planned() -> tuple[Feature, ...]:
    """Every feature not built yet, in the list's order."""
    return tuple(f for f in FEATURES.values() if not f.built)


def stub(name: str) -> Callable[..., Any]:
    """What stands where *name* will live: calling it stops, saying so."""
    if not FEATURES[name].stub:
        raise ValueError(f"{name!r} has no decided name to stand in for")

    def planned_feature(*args: Any, **kwargs: Any) -> Any:
        raise NotBuiltYet(say(name))
    planned_feature.__planned__ = name
    planned_feature.__doc__ = say(name)
    return planned_feature


def is_stub(value: Any) -> str | None:
    """The feature *value* stands in for, if it's a stub."""
    return getattr(value, "__planned__", None)
