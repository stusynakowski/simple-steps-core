"""The surface: shorthands, each defined only by the canonical form it
opens into (roadmap phase 4; shorthands.md; README.md's principle: a
spelling has no behaviour of its own).

    to_f[mod.map()](wf["p"], offset=1.0)
      opens into
    to_f[mod.calls.each_row(), mod.output.place("row")](temp_c=wf["p"]["temp_c"], offset=1.0)

``open_(written, schemas, step)`` is the **resolver**: it writes out what
the shorthand leaves to be worked out, by decided rules only, and **says
each choice** (H1, H2), or refuses, naming the fix:

- **R4**: a parameter given by name is bound to what is given.
- **R3**: a pick of one column, or a value, given by position, goes to the
  next parameter, as Python gives positions.
- **R1, R2**: a pick of several columns (a whole step) given by position
  binds each remaining parameter to **its column of the same name**, chosen
  among the pick's columns only.
- **R5**: a required parameter with no column of its name is refused,
  naming the fix ``param=wf["p"]["…"]``; no column is chosen by its type.
- **R6**: a column named like a parameter **with a default**: refused,
  naming both (the column, or the default).
- **R7**, **R8**: as Python: a required parameter left unbound, or one
  given twice, refused.

The opened expression is then checked, planned and run like any canonical
one: the surface needs no conditions of its own.
"""

from __future__ import annotations

import typing
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .components import Expression, Literal, Modifier, Pick, Resource, Tool, mod, source
from .conditions import Problem
from .types import Schema

#: The shorthands, each a verb: its settings.
VERBS = {
    "map": (),
    "filter": (),
    "expand": ("keep",),
    "collapse": ("by",),
}


@dataclass(frozen=True)
class Verb:
    """A shorthand in the brackets: ``mod.map()``, ``mod.collapse(by="ward")``."""

    name: str
    args: tuple[tuple[str, Any], ...] = ()
    is_shorthand = True

    def arg(self, name: str, default: Any = None) -> Any:
        return next((v for k, v in self.args if k == name), default)


@dataclass(frozen=True)
class SurfaceApplied:
    """``tool[mod.map()]``: a shorthand waiting for its arguments."""

    tool: Tool
    parts: tuple[Any, ...]

    def __call__(self, *positional: Any, **keywords: Any) -> "Written":
        return Written(self.tool, self.parts, positional, tuple(keywords.items()))


class _Verbs:
    """``sh``: the shorthands. ``sh.map()``, ``sh.collapse(by="ward")``."""

    __slots__ = ()

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        if name not in VERBS:
            raise AttributeError(f"no shorthand {name!r}: they are {', '.join(VERBS)}")

        def make(**settings: Any) -> Verb:
            bad = [k for k in settings if k not in VERBS[name]]
            if bad:
                raise TypeError(f"{name} takes {', '.join(VERBS[name]) or 'no settings'}, not {bad[0]!r}")
            return Verb(name, tuple(settings.items()))
        return make


sh = _Verbs()


@dataclass(frozen=True)
class Written:
    """A tool call as written on the surface: its tool, its verbs and
    modifiers, its arguments by position and by name."""

    tool: Tool
    parts: tuple[Any, ...]                    # Verbs and canonical Modifiers, as written
    positional: tuple[Any, ...] = ()
    keywords: tuple[tuple[str, Any], ...] = ()


def written(tool: Tool, parts: Any, *positional: Any, **keywords: Any) -> Written:
    parts = parts if isinstance(parts, tuple) else (parts,)
    return Written(tool, parts, positional, tuple(keywords.items()))


@dataclass(frozen=True)
class Opened:
    """What a shorthand opens into: the canonical expression (None when it
    can't be), what the resolver chose and why, and what stops it."""

    expression: Expression | None
    said: tuple[str, ...] = ()
    problems: tuple[Problem, ...] = ()


def open_(w: Written, schemas: Mapping[str, Schema], step: str) -> Opened:
    """*w* opened into its one canonical form."""
    said: list[str] = []
    problems: list[Problem] = []
    verbs = [p for p in w.parts if isinstance(p, Verb)]
    modifiers = [p for p in w.parts if isinstance(p, Modifier)]
    if len(verbs) > 1:
        problems.append(Problem("SH1", f"one shorthand per call: {', '.join(v.name for v in verbs)}",
                                "keep one"))
        return Opened(None, (), tuple(problems))
    verb = verbs[0] if verbs else None
    bindings = _bind(w, schemas, said, problems)
    if problems:
        return Opened(None, tuple(said), tuple(problems))
    opened = _verb(verb, w.tool, bindings, schemas, said, problems)
    if opened is None:
        return Opened(None, tuple(said), tuple(problems))
    extra, binds = opened
    return Opened(w.tool[tuple(extra + modifiers)](**binds), tuple(said), tuple(problems))


# ── binding (R1–R8) ─────────────────────────────────────────────────────────

def _bind(w: Written, schemas: Mapping[str, Schema], said: list, problems: list) -> dict[str, Any]:
    tool = w.tool
    params = list(tool.parameters)
    bound: dict[str, Any] = {}
    for name, value in w.keywords:                                   # R4
        bound[name] = source(value)
    queue = list(params)                                             # positions fill in order
    for value in w.positional:
        if isinstance(value, Pick) and _width(value, schemas) != 1:
            rest = [p for p in queue if p.name not in bound]
            _by_name(value, rest, bound, schemas, said, problems)    # R1, R2, R5, R6
            queue = []
            continue
        if not queue:
            problems.append(Problem("R8", f"{tool.name} takes {len(params)} parameters, and more are "
                                          f"given by position"))
            return bound
        p = queue.pop(0)                                             # R3: Python's positions
        if p.name in bound:
            problems.append(Problem("R8", f"{p.name!r} is given twice, by position and by name"))
            return bound
        bound[p.name] = source(value)
        if isinstance(value, Pick):
            said.append(f"{p.name} ← {_shown(value)}, by position")
    return bound


def _width(p: Pick, schemas: Mapping[str, Schema]) -> int | None:
    if isinstance(p.columns, str):
        return 1
    if p.columns is not None:
        return len(p.columns)
    s = schemas.get(p.step)
    return len(s.names) if s is not None else None


def _by_name(pick: Pick, queue: list, bound: dict, schemas: Mapping[str, Schema], said: list,
             problems: list) -> None:
    """R1, R2: each remaining parameter bound to the pick's column of its name;
    R5: a required one with none, refused; R6: a column named like a
    parameter with a default, refused."""
    schema = schemas.get(pick.step)
    names = (list(pick.columns) if isinstance(pick.columns, tuple)
             else list(schema.names) if schema is not None else [])
    for p in list(queue):
        if p.name in names:
            if not p.required:
                problems.append(Problem(
                    "R6", f"{pick.step!r} has a column {p.name!r}, and {p.name} has a default: "
                          f"which is meant?",
                    f'write one: {p.name}=wf["{pick.step}"]["{p.name}"], or {p.name}={p.default!r}'))
                continue
            bound[p.name] = Pick(pick.step, pick.rows, p.name)
            said.append(f"{p.name} ← {_shown(bound[p.name])}, by name (R2)")
            queue.remove(p)
        elif p.required:
            problems.append(Problem(
                "R5", f"{p.name!r} isn't a column of {pick.step!r}, and nothing else is bound to it; "
                      f"a column isn't chosen by its type",
                f'bind it: {p.name}=wf["{pick.step}"]["…"] (its columns: {", ".join(names) or "none"})'))
            queue.remove(p)


def _shown(p: Pick) -> str:
    from .text import _pick_text
    return _pick_text(p)


# ── the verbs ───────────────────────────────────────────────────────────────

def _verb(verb: Verb | None, tool: Tool, bindings: dict, schemas: Mapping[str, Schema],
          said: list, problems: list) -> tuple[list, dict] | None:
    if verb is None:
        return [], bindings
    if verb.name == "map":
        mods = [mod.calls.each_row()] + _nest_lists(tool, bindings, schemas, "all", said)
        return mods + [mod.output.place("row")], bindings
    if verb.name == "filter":
        return [mod.calls.each_row(), mod.output.keep_if()], bindings
    if verb.name == "expand":
        mods = [mod.calls.each_row(), mod.output.unnest(into="rows")]
        if verb.arg("keep", True):
            mods.append(mod.output.keep_input())                     # V10: repeated beside
        return mods, bindings
    if verb.name == "collapse":
        by = verb.arg("by")
        picks = [s for s in bindings.values() if isinstance(s, Pick)]
        if by is None:
            mods = [mod.input.nest(n, over="all") for n, s in bindings.items() if isinstance(s, Pick)]
            return mods + [mod.calls.once()], bindings
        if not picks:
            problems.append(Problem("RP2", "collapse(by=…) groups rows, and no argument gives them"))
            return None
        if isinstance(by, str):
            by = Pick(picks[0].step, picks[0].rows, by)
            said.append(f"by ← {_shown(by)}, the step the arguments come from")
        mods = [mod.input.nest(n, over="group") for n, s in bindings.items() if isinstance(s, Pick)]
        return mods + [mod.calls.each_group(by=by), mod.output.place("new_row")], bindings
    problems.append(Problem("RP0", f"the shorthand {verb.name!r} comes later"))
    return None


def _nest_lists(tool: Tool, bindings: dict, schemas: Mapping[str, Schema], over: str,
                said: list) -> list[Modifier]:
    """R10 (H6): a parameter that takes a list, bound to a column of single
    values, gets the cells nested into a list; opened, it is written out."""
    out = []
    for name, src in bindings.items():
        p = tool.parameter(name)
        if not (isinstance(src, Pick) and p is not None and p.type is not None):
            continue
        if (typing.get_origin(p.type) or p.type) is not list:
            continue
        schema = schemas.get(src.step)
        col = schema.column(src.columns) if schema is not None and isinstance(src.columns, str) else None
        if col is not None and col.type is not None and (typing.get_origin(col.type) or col.type) is list:
            continue                                        # its cells are lists already
        out.append(mod.input.nest(name, over=over))
        said.append(f"{name} takes a list, and {_shown(src)} holds single values: nested over "
                    f"{over} (R10)")
    return out
