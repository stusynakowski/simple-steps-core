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

from ..planned import FEATURES, is_stub, say, stub as _planned
from .components import Expression, Literal, Modifier, Pick, Resource, Tool, mod, source
from .conditions import Problem
from .types import Schema

#: The shorthands, each a verb: its settings. HOW says how a tool is called
#: (one per call); WRAPS add to it (any number); TABLE verbs take a pick.
HOW = {"map": (), "filter": (), "expand": ("keep",), "collapse": ("by", "initial"), "assign": (),
       "fold": ("initial", "by"),               # D73: f(acc, …) row by row, carrying acc
       "sweep": None, "pipe": (), "source": (),
       # owner, 2026-12-01: "yes"
       "transform": ("by",), "rolling": ("n", "by"), "expanding": ("by",), "auto": ()}
WRAPS = {"retry": ("times",), "timeout": ("seconds",), "try_except": ("default",),
         "breaker": ("after",), "expect": ("rows",), "cast": None, "name": ("to",)}
TABLE = {"select": ("columns", "rows"), "drop": ("columns",), "slice": ("start", "stop", "at"),
         "sort": ("by", "ascending"), "distinct": ("columns",), "rename": ("columns",),
         "widen": ("column",), "pack": ("columns", "name")}
VERBS = {**HOW, **WRAPS, **TABLE}             # None: any settings (sweep's values, cast's columns)


@dataclass(frozen=True)
class Verb:
    """A shorthand in the brackets: ``mod.map()``, ``mod.collapse(by="ward")``."""

    name: str
    args: tuple[tuple[str, Any], ...] = ()
    is_shorthand = True

    def arg(self, name: str, default: Any = None) -> Any:
        return next((v for k, v in self.args if k == name), default)


    def __call__(self, *picks: Any, **settings: Any) -> "TableWritten":
        """A table verb applied: ``mod.drop(columns=["k"])(wf["p"])``."""
        if self.name not in TABLE:
            raise TypeError(f"{self.name} goes in a tool's brackets: tool[mod.{self.name}(…)](…)")
        return TableWritten(self.name, picks, (*self.args, *settings.items()))


@dataclass(frozen=True)
class TableWritten:
    """A table verb or a combine as written: ``mod.drop(columns=["k"])(wf["p"])``,
    ``join(wf["a"], wf["b"], on="id")``."""

    name: str
    picks: tuple[Any, ...]
    settings: tuple[tuple[str, Any], ...] = ()

    def setting(self, name: str, default: Any = None) -> Any:
        return next((v for k, v in self.settings if k == name), default)


def load_table(path: str | None = None, **settings: Any) -> "Written":
    """``load_table("patients.csv")``: a file read into a table, landing as the
    step by default (owner, 2026-11-30); several tables (an Excel file's
    sheets) each a cell. ``load_table(data='{"n": [1, 2]}')``: the table
    written in the text, a data step (owner, 2026-12-01, D14)."""
    from .components import core
    given = ((("path", path),) if path is not None else ()) + tuple(settings.items())
    return Written(core.load_table, (Verb("source"),), (), given)


def join(left: Pick, right: Pick, **settings: Any) -> TableWritten:
    return TableWritten("join", (left, right), tuple(settings.items()))


def stack(*tables: Pick, **settings: Any) -> TableWritten:
    return TableWritten("stack", tables, tuple(settings.items()))


def zip_(left: Pick, right: Pick, **settings: Any) -> TableWritten:
    return TableWritten("zip_", (left, right), tuple(settings.items()))


def cross(left: Pick, right: Pick) -> TableWritten:
    return TableWritten("cross", (left, right))


# owner, 2026-12-01 ("yes"): pivot and melt in
# pandas' words, unpivot and fill in core's, each opening into a core step
def pivot(table: Pick, index: Any, columns: str, values: str, aggfunc: str | None = None) -> TableWritten:
    """pandas' ``pivot``: core.pivot(rows=index, names_from=columns,
    values_from=values, agg=aggfunc)."""
    return TableWritten("pivot", (table,), (("rows", index), ("names_from", columns),
                                            ("values_from", values), ("agg", aggfunc)))


def melt(table: Pick, id_vars: Any, var_name: str = "variable", value_name: str = "value") -> TableWritten:
    """pandas' ``melt``: core.unpivot(keep=id_vars, names_to=var_name,
    values_to=value_name), pandas' default names."""
    return TableWritten("melt", (table,), (("keep", id_vars), ("names_to", var_name),
                                           ("values_to", value_name)))


def copy(table: Pick, rows_in: Any) -> TableWritten:
    """``copy(wf["f"], rows_in="p")`` (owner, 2026-12-01): lineage made data,
    each row's number in p as a column p_row: core.take(lineage=["p"])."""
    steps = [rows_in] if isinstance(rows_in, str) else list(rows_in)
    if not steps or not all(isinstance(s, str) and s for s in steps):
        raise TypeError(f'copy(…, rows_in=…) names a step, or a list of them: rows_in="p", not {rows_in!r}')
    return TableWritten("copy", (table,), (("lineage", steps),))


def unpivot(table: Pick, **settings: Any) -> TableWritten:
    """core.unpivot in its own words: keep=, names_to=, values_to=."""
    return TableWritten("unpivot", (table,), tuple(settings.items()))


def fill(table: Pick, **settings: Any) -> TableWritten:
    """core.fill in its own words: columns=, direction=, by=, limit=, only=."""
    return TableWritten("fill", (table,), tuple(settings.items()))


@dataclass(frozen=True)
class Packed:
    """``wf["p"]["y"].tolist(…)``: a method on a pick that is an input
    modifier for its argument (grammar.md §5): the pick, and the scope its
    cells are nested over (``"all"``, ``group(by=…)``, ``window(n, by=…)``)."""

    pick: Pick
    over: Any
    written: str
    said: str | None = None
    is_method_on_pick = True

    @classmethod
    def of(cls, pick: Pick, by: Any, window: Any) -> "Packed":
        from .components import Group, Window
        if not isinstance(pick.columns, str):
            raise TypeError(f'tolist() packs one column: wf["{pick.step}"]["…"].tolist()')
        if isinstance(by, str):
            by = Pick(pick.step, pick.rows, by)
        if by is not None and not isinstance(by, Pick):
            raise TypeError(f'tolist(by=…) takes a column\'s name or a pick, not {by!r}')
        args = ", ".join(a for a in (f"by={_shown(by)}" if by is not None else "",
                                     f"window={window}" if window is not None else "") if a)
        written = f"{_shown(pick)}.tolist({args})"
        if window is None:
            return cls(pick, "all" if by is None else Group(by), written)
        if isinstance(window, bool) or not isinstance(window, int) or window < 1:
            raise TypeError(f"tolist(window=n): window=n is 1 or more rows, counting this one, "
                            f"not {window!r}")
        return cls(pick, Window(window - 1, by), written,
                   f"window={window}: {window} rows counting this one, as pandas' rolling, "
                   f"so window({window - 1})")

    @property
    def fix(self) -> str:
        from .text import _value_text
        return f"mod.input.nest(\"…\", over={_value_text(self.over)})"


#: a method that computes: the core cell tool it opens into. An aggregate is
#: one row (or one per group); the rest keep the pick's rows.
METHODS = {"sum": "total", "mean": "mean", "min": "min", "max": "max", "count": "count",
           "cumsum": "total", "rank": "rank", "shift": "shift"}
AGGREGATES = frozenset({"sum", "mean", "min", "max", "count"})


@dataclass(frozen=True)
class Computed:
    """``wf["p"]["x"].cumsum()``: a method on a pick that computes, opening
    into one of core's cell tools (cells.py). A step of its own for now
    (``k["q"] = wf["p"]["x"].cumsum()``); as an argument, next."""

    pick: Pick
    method: str
    by: Pick | None = None
    window: int | None = None
    n: int = 1
    is_method_on_pick = True

    @classmethod
    def of(cls, pick: Pick, method: str, by: Any, window: int | None = None, n: int = 1) -> "Computed":
        if not isinstance(pick.columns, str):
            raise TypeError(f'{method}() computes from one column: wf["{pick.step}"]["…"].{method}()')
        if isinstance(by, str):
            by = Pick(pick.step, pick.rows, by)
        if by is not None and not isinstance(by, Pick):
            raise TypeError(f"{method}(by=…) takes a column's name or a pick, not {by!r}")
        if window is not None and (isinstance(window, bool) or not isinstance(window, int) or window < 1):
            raise TypeError(f"{method}(window=n): n is 1 or more rows, counting this one, not {window!r}")
        if method == "shift" and (isinstance(n, bool) or not isinstance(n, int) or n < 1):
            raise TypeError(f"shift(n): n is 1 or more rows before this one, not {n!r} "
                            f"(a row after comes later)")
        return cls(pick, method, by, window, n)

    @property
    def written(self) -> str:
        args = [f"{self.n}"] if self.method == "shift" and self.n != 1 else []
        if self.by is not None:
            args.append(f"by={_shown(self.by)}")
        if self.window is not None:
            args.append(f"window={self.window}")
        return f"{_shown(self.pick)}.{self.method}({', '.join(args)})"

    @property
    def fix(self) -> str:
        return f'it as a step of its own: k["q"] = {self.written}'

    def expression(self, said: list) -> Expression:
        from .components import Group, Literal, Window, core
        tool = getattr(core, METHODS[self.method])
        values = mod.input.nest("values", over="group" if self.by is not None else "all")
        if self.method in AGGREGATES:
            if self.by is None:
                return tool[values, mod.calls.once()].declare(values=self.pick)
            return tool[values, mod.calls.each_group(by=self.by),
                        mod.output.place("new_row")](values=self.pick)
        if self.method == "cumsum":
            n = None if self.window is None else self.window - 1
            if self.window is not None:
                said.append(f"window={self.window}: {self.window} rows counting this one, as pandas' "
                            f"rolling, so window({n})")
            said.append("cumsum: a gap is left out of the total, so a gap's row gets the total so far, "
                        "and a window of only gaps totals 0 (pandas gives a gap in both)")
            over = Window(n, self.by)
        elif self.method == "shift":
            over = Window(self.n, self.by)
        else:                                                    # rank: among the row's scope
            over = "all" if self.by is None else Group(self.by)
        each = [mod.input.nest("values", over=over), mod.calls.each_row(), mod.output.place("row")]
        binds: dict[str, Any] = {"values": self.pick}
        if self.method == "rank":
            binds = {"value": self.pick, "values": self.pick}
        if self.method == "shift":
            binds["n"] = Literal(self.n)
        return tool[tuple(each)].declare(**binds)


@dataclass(frozen=True)
class SurfaceApplied:
    """``tool[mod.map()]``: a shorthand waiting for its arguments."""

    tool: Tool
    parts: tuple[Any, ...]

    def __call__(self, *positional: Any, **keywords: Any) -> Any:
        from .components import reads_workflow
        w = self.declare(*positional, **keywords)
        if self.tool.run_at_declaration and not reads_workflow(w):
            return w.run()                         # D27: cheap, runs without staging
        return w

    def declare(self, *positional: Any, **keywords: Any) -> "Written":
        """The shorthand as written, never run: how the reader builds one."""
        return Written(self.tool, self.parts, positional, tuple(keywords.items()))


class _Verbs:
    """``sh``: the shorthands. ``sh.map()``, ``sh.collapse(by="ward")``."""

    __slots__ = ()

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        if name not in VERBS:
            if f"mod.{name}" in FEATURES:                      # planned: says so when called
                return _planned(f"mod.{name}")
            raise AttributeError(f"no shorthand {name!r}: they are {', '.join(VERBS)}")

        def make(*names: Any, **settings: Any) -> Verb:
            allowed = VERBS[name]
            if names and not (name == "sweep" or (name in ("name", "rolling") and len(names) == 1)):
                raise TypeError(f"{name} takes its settings by name")
            if name == "name" and names:
                settings = {"to": names[0], **settings}
            if name == "rolling" and names:
                settings = {"n": names[0], **settings}
            if name == "rolling" and (isinstance(settings.get("n"), bool)
                                      or not isinstance(settings.get("n"), int) or settings["n"] < 1):
                raise TypeError(f"rolling(n): n is 1 or more rows, counting this one, not "
                                f"{settings.get('n')!r}")
            if name == "transform" and settings.get("by") is None:
                raise TypeError("transform(by=…): the group whose value goes beside each row")
            if allowed is not None:
                bad = [k for k in settings if k not in allowed]
                if bad:
                    raise TypeError(f"{name} takes {', '.join(allowed) or 'no settings'}, not {bad[0]!r}")
            if name == "sweep" and names:
                settings = {"__of__": tuple(names), **settings}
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

    def run(self) -> Any:
        """Run it now on its values (owner, 2026-12-01, D23, D27)."""
        return run_now(self)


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
    #: the steps it adds before its own, each (name, expression): a method
    #: on a pick given as an argument, a step named <step>__<parameter>
    steps: tuple[tuple[str, Expression], ...] = ()
    #: bound by name to an input whose columns aren't known yet (it hasn't
    #: run): to be opened again once they are (owner, 2026-12-01)
    provisional: bool = False
    #: can't be opened until this step has run (its columns aren't known):
    #: the step is staged and waits for it (owner, 2026-12-01, D17)
    waits_for: str | None = None


def open_(w: Any, schemas: Mapping[str, Schema], step: str) -> Opened:
    """*w* opened into its one canonical form."""
    said: list[str] = []
    problems: list[Problem] = []
    if isinstance(w, Expression):                    # canonical already: it is its own form
        return Opened(w)
    if isinstance(w, Computed):
        e = w.expression(said)
        said.insert(0, f"{w.written} opens into core.{METHODS[w.method]}")
        return Opened(e, tuple(said), ())
    if isinstance(w, TableWritten):
        flags: dict[str, Any] = {}
        e = _table(w, schemas, said, problems, flags)
        return Opened(e, tuple(said), tuple(problems), waits_for=flags.get("waits_for"))
    verbs = [p for p in w.parts if isinstance(p, Verb)]
    modifiers = [p for p in w.parts if isinstance(p, Modifier)]
    how = [v for v in verbs if v.name in HOW]
    if len(how) > 1:
        problems.append(Problem("SH1", f"one way of calling per step: {', '.join(v.name for v in how)}",
                                "keep one"))
        return Opened(None, (), tuple(problems))
    verb = how[0] if how else None
    if verb is not None and verb.name == "auto":
        verb = _auto(w, said, problems)
        if verb is None:
            return Opened(None, tuple(said), tuple(problems))
    first = w.tool.parameters[0].name if w.tool.parameters else None
    if verb is not None and verb.name == "collapse":
        if first in ACCUMULATOR_NAMES:                       # D73: a fold, said
            said.append(f"collapse: a fold, as {w.tool.name}'s first parameter, {first!r}, names "
                        f"the value so far (D73)")
            verb = Verb("fold", verb.args)
        elif verb.arg("initial") is not None:
            problems.append(Problem("RP0", f"collapse(initial=…) is a fold, and {w.tool.name}'s first "
                                           f"parameter, {first!r}, isn't the value so far",
                                    "a fold's tool is f(acc, …); for a tool taking a list, leave "
                                    "initial= out"))
            return Opened(None, tuple(said), tuple(problems))
    if verb is not None and verb.name == "sweep":
        w = _sweep_values(verb, w)
    if verb is not None and verb.name == "pipe" and w.positional and w.tool.parameters:
        first = w.tool.parameters[0].name                    # the whole table, to the first parameter
        said.append(f"{first} ← {_shown(w.positional[0])}, the whole table (pipe)")
        w = Written(w.tool, w.parts, (), ((first, w.positional[0]), *w.keywords))
    packs: dict[str, Any] = {}
    flags: dict[str, bool] = {}
    skip = {first} if verb is not None and verb.name == "fold" and first is not None else set()
    bindings = _bind(w, schemas, said, problems, packs, flags, skip)
    computed = {n: c for n, c in packs.items() if isinstance(c, Computed)}
    packs = {n: c for n, c in packs.items() if isinstance(c, Packed)}
    steps, lookups = _computed_steps(computed, bindings, step, said, problems)
    if problems:
        return Opened(None, tuple(said), tuple(problems))
    opened = _verb(verb, w.tool, bindings, schemas, said, problems)
    if opened is None:
        return Opened(None, tuple(said), tuple(problems))
    extra, binds = opened
    extra = lookups + _packed(extra, packs, said)
    wraps = [m for v in verbs if v.name in WRAPS for m in _wrap(v, said)]
    return Opened(w.tool[tuple(extra + wraps + modifiers)].declare(**binds), tuple(said), tuple(problems),
                  tuple(steps), flags.get("provisional", False))


def _computed_steps(computed: Mapping[str, Computed], bindings: dict, step: str, said: list,
                    problems: list) -> tuple[list, list]:
    """A method that computes, given as an argument (owner, 2026-11-30:
    "both are fine"; its step named <step>__<parameter>, "s__sum"): an
    aggregate is a step of its own, read as one fixed cell (R17), or by
    group, looked up on its key (joins.md §E)."""
    steps, lookups = [], []
    for name, c in computed.items():
        helper = f"{step}__{name}"
        steps.append((helper, c.expression([])))
        if c.method not in AGGREGATES:              # its rows the pick's, one to one (R17, a)
            bindings[name] = Pick(helper, columns=helper)
            said.append(f"{name} ← {c.written}: the step {helper!r}, its rows {c.pick.step!r}'s, "
                        f"each call reading its own row")
        elif c.by is None:
            bindings[name] = Pick(helper, 0, helper)
            said.append(f"{name} ← {c.written}: the step {helper!r}, its one cell for every call (R17)")
        else:
            bindings[name] = Pick(helper, columns=helper)
            lookups.append(mod.input.lookup(name, on=c.by.columns))
            said.append(f"{name} ← {c.written}: the step {helper!r}, one row per group, each row's "
                        f"looked up on {c.by.columns!r}")
    return steps, lookups


#: a first parameter named like an accumulator: a fold (today's rule 008 K2)
ACCUMULATOR_NAMES = frozenset({"acc", "accumulator", "memo", "carry"})


def _auto(w: Written, said: list, problems: list) -> Verb | None:
    """``mod.auto()`` (owner, 2026-12-01: "yes"): today's choice rules (checks.infer_verb),
    decided from the tool's signature when written, never from the data;
    never stored: it opens into the verb it chose, and says why."""
    import pandas as pd
    tool = w.tool
    params = [p for p in tool.parameters]
    given = {k for k, _ in w.keywords}
    if not any(isinstance(v, Pick) for v in (*w.positional, *(v for _, v in w.keywords))):
        said.append("auto: source, as it reads no step")
        return Verb("source")
    first = params[0] if params else None
    if first is not None and first.name not in given and first.type is pd.DataFrame:
        said.append(f"auto: pipe, as {first.name!r} is a DataFrame: the tool gets the whole table")
        return Verb("pipe")
    if params and params[0].name in ACCUMULATOR_NAMES and params[0].name not in given:
        said.append(f"auto: fold, as its first parameter, {params[0].name!r}, names the value so far "
                    f"(D73): one call per row, in order")
        return Verb("fold")
    returns = tool.returns
    origin = typing.get_origin(returns) or returns
    if returns is bool:
        said.append("auto: map, as it returns a bool per row: a column of them; to keep rows, write "
                    "mod.filter()")
        return Verb("map")
    if origin in (list, tuple, set):
        said.append("auto: expand, as it returns many values per row: each its own row")
        return Verb("expand")
    said.append("auto: map, applying it per row")
    return Verb("map")


def _sweep_values(verb: Verb, w: Written) -> Written:
    """``sweep(a=[1, 2])``: the values given in the brackets, as today, move
    into the call (D23)."""
    values = [(k, v) for k, v in verb.args if k != "__of__"]
    return Written(w.tool, w.parts, w.positional, (*w.keywords, *values))


def _wrap(v: Verb, said: list) -> list[Modifier]:
    """The wrappers: each one execution primitive at its level (grammar.md
    §6.4), or naming, or a check, or a conversion on the input."""
    if v.name == "retry":
        return [mod.run.on_failure(retry=v.arg("times"), per="call")]
    if v.name == "timeout":
        return [mod.run.time_limit(seconds=v.arg("seconds"), per="call")]
    if v.name == "try_except":
        if any(k == "default" for k, _ in v.args):     # a value in its place, shown
            return [mod.run.on_failure(default=v.arg("default"), per="call")]
        return [mod.run.on_failure(catch=True, per="call")]   # the error kept, caught (D72)
    if v.name == "breaker":
        return [mod.run.on_failure(stop_after=v.arg("after", 5), per="step")]
    if v.name == "expect":
        return [mod.output.expect(rows=v.arg("rows"))]
    if v.name == "name":
        return [mod.output.rename(v.arg("to"))]
    from .text import TYPES
    return [mod.input.convert(k, to=TYPES.get(t, t) if isinstance(t, str) else t) for k, t in v.args]


# ── binding (R1–R8) ─────────────────────────────────────────────────────────

def _packed(extra: list, packs: Mapping[str, Packed], said: list) -> list:
    """A method on a pick (``.tolist(…)``) is its argument's nest: it takes
    the place of any nest the verb gives that argument, else comes first."""
    if not packs:
        return extra
    out, placed = [], set()
    for m in extra:
        name = m.arg("param") if m.cls == "input" and m.word == "nest" else None
        if name in packs:
            if name not in placed:
                out.append(mod.input.nest(name, over=packs[name].over))
                placed.add(name)
            continue
        out.append(m)
    first = [mod.input.nest(n, over=pk.over) for n, pk in packs.items() if n not in placed]
    for n, pk in packs.items():
        said.append(f"{n} ← {pk.written}: nested over {_value_text(pk.over)}"
                    + (f" ({pk.said})" if pk.said else ""))
    return first + out


def _value_text(value: Any) -> str:
    from .text import _value_text as text
    return text(value)


def _bind(w: Written, schemas: Mapping[str, Schema], said: list, problems: list,
          packs: dict | None = None, flags: dict | None = None,
          skip: set | frozenset = frozenset()) -> dict[str, Any]:
    tool = w.tool
    params = [p for p in tool.parameters if p.name not in skip]     # a fold's acc is its own
    bound: dict[str, Any] = {}
    packs = {} if packs is None else packs

    def unpack(name: str, value: Any) -> Any:
        if isinstance(value, (Packed, Computed)):
            packs[name] = value
            return value.pick
        return value

    for name, value in w.keywords:                                   # R4
        bound[name] = source(unpack(name, value))
    queue = list(params)                                             # positions fill in order
    for i, value in enumerate(w.positional):
        if isinstance(value, Pick) and _width(value, schemas) != 1:
            # a table spreads over the parameters left, but those the arguments
            # after it fill: summarize(wf["notes"], res["llm"]) gives llm the resource
            later = len(w.positional) - i - 1
            free = [p for p in queue if p.name not in bound]
            if later and later >= len(free):                 # nothing left for this table
                problems.append(Problem("R8", f"{tool.name} takes {len(params)} parameters, and more "
                                              f"are given by position"))
                return bound
            rest, kept = (free[:len(free) - later], free[len(free) - later:]) if later else (free, [])
            if _by_name(value, rest, bound, schemas, said, problems) and flags is not None:
                flags["provisional"] = True                          # R1, R2, R5, R6
            queue = kept
            continue
        if not queue:
            problems.append(Problem("R8", f"{tool.name} takes {len(params)} parameters, and more are "
                                          f"given by position"))
            return bound
        p = queue.pop(0)                                             # R3: Python's positions
        if p.name in bound:
            problems.append(Problem("R8", f"{p.name!r} is given twice, by position and by name"))
            return bound
        bound[p.name] = source(unpack(p.name, value))
        if isinstance(value, (Pick, Packed)):
            said.append(f"{p.name} ← {_shown(bound[p.name])}, by position")
    return bound


def _width(p: Pick, schemas: Mapping[str, Schema]) -> int | None:
    if isinstance(p.columns, str):
        return 1
    if p.columns is not None:
        return len(p.columns)
    s = schemas.get(p.step)
    return len(s.names) if s is not None and s.columns_known else None


def _by_name(pick: Pick, queue: list, bound: dict, schemas: Mapping[str, Schema], said: list,
             problems: list) -> None:
    """R1, R2: each remaining parameter bound to the pick's column of its name;
    R5: a required one with none, refused; R6: a column named like a
    parameter with a default, refused."""
    schema = schemas.get(pick.step)
    names = (list(pick.columns) if isinstance(pick.columns, tuple)
             else list(schema.names) if schema is not None else [])
    if pick.columns is None and (schema is None or not schema.columns_known):
        # its columns aren't known until it runs: each required parameter is read
        # from the column of its name, said, and checked again once they are
        for p in list(queue):
            if p.required and p.name not in names:
                bound[p.name] = Pick(pick.step, pick.rows, p.name)
                said.append(f"{p.name} ← {_shown(bound[p.name])}: {pick.step!r} hasn't run, so "
                            f"{p.name!r} is read from its column {p.name!r}, checked when it runs")
                queue.remove(p)
        if not any(p.name in names for p in queue):
            return True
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

def _returns_a_value(tool: Tool) -> bool:
    """Whether *tool* is declared to return something that is never a table
    (``-> str``, ``-> int``); not when undeclared, nor a union with one."""
    import typing
    r = tool.returns
    if r is None:
        return False
    parts = typing.get_args(r) if typing.get_origin(r) in (typing.Union, getattr(__import__("types"), "UnionType", None)) else (r,)
    return not any(getattr(p, "__name__", None) in ("DataFrame", "Table") for p in parts)


def _type_name(t: Any) -> str:
    return getattr(t, "__name__", None) or str(t)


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
    if verb.name == "assign":
        return [mod.calls.each_row(), mod.output.place("row"), mod.output.keep_input()], bindings
    if verb.name == "sweep":
        of = list(dict(verb.args).get("__of__") or [k for k, _ in verb.args if k != "__of__"])
        nests = [mod.input.nest(n, over="all") for n, s in bindings.items() if isinstance(s, Pick)]
        return nests + [mod.calls.each_combination(of)], bindings
    if verb.name == "source":                        # one call, its table the step's; a tool
        if _returns_a_value(tool):                   # declared to return a value, never a table:
            said.append(f"{tool.name} returns {_type_name(tool.returns)}, not a table: "
                        f"one cell (D41)")           # one cell
            return [mod.calls.once()], bindings
        return [mod.calls.once(), mod.output.unnest(into="table")], bindings
    if verb.name == "pipe":                          # the whole table to the tool, its table back
        nests = [mod.input.nest(n, over="all", form="table")
                 for n, s in bindings.items() if isinstance(s, Pick)]
        if _returns_a_value(tool):                   # declared to return a value: one cell, as
            said.append(f"{tool.name} returns {_type_name(tool.returns)}, not a table: "
                        f"one cell (D41)")           # source does (D59; owner, 2026-12-22)
            return nests + [mod.calls.once()], bindings
        return nests + [mod.calls.once(), mod.output.unnest(into="table")], bindings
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
    if verb.name == "fold":                                       # D73: row by row, carrying acc
        by = verb.arg("by")
        picks = [s for s in bindings.values() if isinstance(s, Pick)]
        if by is None:
            mods = [mod.input.nest(n, over="all") for n, s in bindings.items() if isinstance(s, Pick)]
            return mods + [mod.calls.fold(initial=verb.arg("initial"))], bindings
        if not picks:
            problems.append(Problem("RP2", "fold(by=…) groups rows, and no argument gives them"))
            return None
        if isinstance(by, str):
            by = Pick(picks[0].step, picks[0].rows, by)
            said.append(f"by ← {_shown(by)}, the step the arguments come from")
        mods = [mod.input.nest(n, over="group") for n, s in bindings.items() if isinstance(s, Pick)]
        return mods + [mod.calls.fold(initial=verb.arg("initial"), by=by),
                       mod.output.place("new_row")], bindings
    if verb.name in ("transform", "rolling", "expanding"):      # each row, beside it, over a scope
        from .components import Group, Window
        picks = [s for s in bindings.values() if isinstance(s, Pick)]
        by = verb.arg("by")
        if isinstance(by, str):
            if not picks:
                problems.append(Problem("RP2", f"{verb.name}(by=…) needs an argument giving the rows"))
                return None
            by = Pick(picks[0].step, picks[0].rows, by)
            said.append(f"by ← {_shown(by)}, the step the arguments come from")
        if verb.name == "transform":
            over: Any = Group(by)
        elif verb.name == "rolling":
            n = verb.arg("n")
            over = Window(n - 1, by)
            said.append(f"rolling({n}): {n} rows counting this one, as pandas' rolling, so window({n - 1})")
        else:
            over = Window(None, by)
        nests = [mod.input.nest(n_, over=over) for n_, s_ in bindings.items() if isinstance(s_, Pick)]
        return nests + [mod.calls.each_row(), mod.output.place("row")], bindings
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


# ── the table verbs and the combines ────────────────────────────────────────

def _table(w: TableWritten, schemas: Mapping[str, Schema], said: list, problems: list,
           flags: dict | None = None) -> Expression | None:
    from .components import Literal as L
    from .components import core
    once = mod.calls.once()
    picks = list(w.picks)
    bad = [p for p in picks if not isinstance(p, Pick)]
    if bad or not picks:
        problems.append(Problem("SH2", f"{w.name} takes picks: {w.name}(wf[\"p\"], …)"))
        return None
    p = picks[0]
    names = list(schemas[p.step].names) if p.step in schemas else []
    n = w.name
    known = p.step in schemas and schemas[p.step].columns_known
    if n in ("drop", "widen") and p.columns is None and not known and not (n == "widen" and w.setting("column")):
        if flags is not None:                         # its columns come when it runs: waits for it (D17)
            flags["waits_for"] = p.step
            said.append(f"{n} needs {p.step!r}'s columns: waits for {p.step!r} to run")
        else:
            problems.append(Problem("RP0", f"{n} needs {p.step!r}'s columns, which aren't known until "
                                           f"it runs", f"run {p.step!r} first"))
        return None
    if n == "select":
        rows, cols = w.setting("rows"), w.setting("columns")
        return core.take[once](table=Pick(p.step, rows if rows is not None else p.rows,
                                          tuple(cols) if isinstance(cols, list) else cols or p.columns))
    if n == "drop":
        gone = list(w.setting("columns") or [])
        missing = [c for c in gone if c not in names]
        if missing:
            problems.append(Problem("TK23", f"drop names {missing[0]!r}, which {p.step!r} doesn't have",
                                    f"its columns: {', '.join(names)}"))
            return None
        have = names if p.columns is None else ([p.columns] if isinstance(p.columns, str) else list(p.columns))
        keep = [c for c in have if c not in gone]
        said.append(f"drop {gone}: the columns kept, {keep}")
        return core.take[once](table=Pick(p.step, p.rows, tuple(keep)))
    if n == "slice":
        at = w.setting("at")
        rows = tuple(at) if at is not None else slice(w.setting("start", 0) or None, w.setting("stop"))
        return core.take[once](table=Pick(p.step, rows, p.columns))
    if n == "sort":
        by = w.setting("by")
        by = [by] if isinstance(by, str) else list(by or [])
        settings = {"sort": by}
        if w.setting("ascending", True) is False:
            settings["descending"] = True
        return core.take[once](table=p, **settings)
    if n == "distinct":
        cols = w.setting("columns")
        return core.take[once](table=p, distinct=list(cols) if cols else True)
    if n == "rename":
        return core.rename[once](table=p, to=dict(w.setting("columns") or {}))
    if n == "widen":
        column = w.setting("column")
        if column is None:                            # D31: the one column holding dicts
            schema = schemas.get(p.step)
            dicts = [c.name for c in (schema.columns if schema else ())
                     if c.type is not None and isinstance(typing.get_origin(c.type) or c.type, type)
                     and issubclass(typing.get_origin(c.type) or c.type, dict)]
            if len(dicts) != 1:
                problems.append(Problem("SH3", f"widen with no column= opens the one column holding "
                                               f"dicts, and {p.step!r} has {len(dicts)}: "
                                               f"{', '.join(dicts) or 'none'}", 'widen(column="…")'))
                return None
            column = dicts[0]
            said.append(f"widen {column!r}: the one column holding dicts (D31)")
        return core.unnest[once](table=p, column=column, into="columns")
    if n == "pack":
        cols = w.setting("columns") or names
        return core.nest[once](table=p, columns=list(cols), into=w.setting("name", "value"))
    if n == "join":
        return core.join[once](left=picks[0], right=picks[1],
                               **{k: v for k, v in w.settings if k in ("on", "how", "expect")})
    if n == "stack":
        return core.append[once](tables=L(list(picks)), **({"columns": "shared"}
                                                           if w.setting("join") == "inner" else {}))
    if n == "zip_":
        return core.align[once](left=picks[0], right=picks[1],
                                **({"match_ids": True} if w.setting("match_ids") else {}))
    if n == "cross":
        return core.cross[once](left=picks[0], right=picks[1])
    if n == "pivot":
        return core.pivot[once](table=p, **{k: v for k, v in w.settings if v is not None})
    if n == "melt":
        said.append(f"melt: names_to={w.setting('names_to')!r}, values_to={w.setting('values_to')!r}"
                    f" (pandas' var_name and value_name, its defaults \"variable\" and \"value\")")
        return core.unpivot[once](table=p, **dict(w.settings))
    if n == "copy":
        return core.take[once](table=p, lineage=list(w.setting("lineage")))
    if n in ("unpivot", "fill"):
        return getattr(core, n)[once](table=p, **dict(w.settings))
    problems.append(Problem("RP0", f"the shorthand {n!r} comes later"))
    return None


# ── reading the surface: shorthand and longhand, never run (app-surface.md §8) ─
#: the functions the surface reads by name
FUNCTIONS = {"join": join, "stack": stack, "zip_": zip_, "cross": cross, "load_table": load_table,
             "pivot": pivot, "melt": melt, "unpivot": unpivot, "fill": fill, "copy": copy}
#: the methods on picks
PICK_METHODS = frozenset({"tolist", *METHODS, "to_dict", "to_frame", "each"})   # the last planned (D54)


def read(text: str, tools: Any = ()) -> Any:
    """*text* as Python builds it, read by Python's grammar and never run:
    a canonical expression, a shorthand as written (``Written``,
    ``TableWritten``) or a method on a pick (``Computed``). The parity
    property: ``read(text) == eval(text)`` with core's names in scope, or
    both refuse. *tools*: the catalog's tools, by name."""
    import ast
    from .text import NotPython, _catalog
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except SyntaxError as e:
        raise NotPython(f"not Python: {e.msg}", (e.offset or 1) - 1) from None
    return _SurfaceReader(_catalog(tools)).statement(tree.body)


def _surface_reader_base():
    from .text import _Reader
    return _Reader


class _SurfaceReader(_surface_reader_base()):
    """The canonical reader, and the surface beside it."""

    def statement(self, node: Any) -> Any:
        import ast
        if not isinstance(node, ast.Call):
            try:                                     # a value written as text (a number, text,
                return ast.literal_eval(node)        # a list, a dict) is that value, as in
            except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):   # Python (D38)
                pass
            self.refuse(node, f"a step is a call: tool[…](…), a table verb, a combine or a method "
                              f"on a pick: found {self.describe(node)}")
        f = node.func
        if isinstance(f, ast.Name) and f.id in FUNCTIONS:                 # join(…), copy(…), …
            return self.called(node, FUNCTIONS[f.id])
        if isinstance(f, ast.Call) and self.is_verb(f.func):                # mod.drop(…)(wf["p"])
            return self.called(node, self.verb(f))
        if isinstance(f, ast.Attribute) and f.attr in PICK_METHODS and not self.is_tool(f):
            return self.method(node)                                        # wf["p"]["x"].sum()
        items: list[Any] = []
        head = f
        if isinstance(f, ast.Subscript):
            elts = f.slice.elts if isinstance(f.slice, ast.Tuple) else [f.slice]
            items = [self.verb(m) if isinstance(m, ast.Call) and self.is_verb(m.func) else self.modifier(m)
                     for m in elts]
            head = f.value
        tool = self.tool(head)
        if not items:                           # a plain call runs the function (D1): not a step
            from .text import _head_text
            self.refuse(node, f"a step has brackets: {_head_text(tool)}[mod.map()](…); "
                              f"{_head_text(tool)}(…) alone calls the function")
        try:
            applied = tool[tuple(items)]
        except TypeError as e:
            self.refuse(f, str(e))
        return self.called(node, applied.declare)          # reading never runs a tool

    # ── the pieces ──────────────────────────────────────────────────────────
    def is_verb(self, f: Any) -> bool:
        import ast
        return isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "mod"

    def is_tool(self, f: Any) -> bool:
        import ast
        return isinstance(f.value, ast.Name) and f.value.id == "core"

    def verb(self, node: Any) -> Any:
        """``mod.map()``, ``mod.collapse(by="k")``, ``mod.rolling(3)``: a shorthand."""
        try:
            make = getattr(mod, node.func.attr)
        except AttributeError as e:
            self.refuse(node, str(e))
        return self.called(node, make)

    def method(self, node: Any) -> Any:
        """``wf["p"]["x"].sum(by="k")``: a method on a pick."""
        pick = self.value(node.func.value)
        if not isinstance(pick, Pick):
            self.refuse(node.func.value, f".{node.func.attr}() is a method on a pick: wf[\"p\"][\"x\"]")
        return self.called(node, getattr(pick, node.func.attr))

    def called(self, node: Any, fn: Any) -> Any:
        """*fn* called with *node*'s arguments, each read as a value; what
        Python would refuse, refused here, naming where."""
        if is_stub(fn):                                        # planned: refused, saying so
            self.refuse(node, say(is_stub(fn)))
        if any(kw.arg is None for kw in node.keywords) or any(
                type(a).__name__ == "Starred" for a in node.args):
            self.refuse(node, "arguments are written one by one, never * or ** spread")
        args = [self.value(a) for a in node.args]
        kwargs: dict[str, Any] = {}
        for kw in node.keywords:
            if kw.arg in kwargs:
                self.refuse(kw.value, f"{kw.arg!r} is given twice")
            kwargs[kw.arg] = self.value(kw.value)
        try:
            return fn(*args, **kwargs)
        except (TypeError, ValueError, AttributeError) as e:
            self.refuse(node, str(e))

    def value(self, node: Any) -> Any:
        import ast
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr in PICK_METHODS and isinstance(node.func.value, ast.Subscript):
            return self.method(node)                                        # an argument's method
        return super().value(node)

    def describe(self, node: Any) -> str:
        from .text import _describe
        return _describe(node)


def _written_picks(w: Any) -> list[str]:
    """The steps a shorthand as written reads (a step waiting to open)."""
    values = list(getattr(w, "picks", ())) + list(getattr(w, "positional", ())) + \
        [v for _, v in getattr(w, "keywords", ())]
    steps = []
    for v in values:
        v = getattr(v, "pick", v)
        if isinstance(v, Pick):
            steps.append(v.step)
    return steps


# ── printing the surface: a shorthand as the text Python reads ──────────────
#: each function's settings as its own words, where they differ from core's
_SPOKEN = {"pivot": {"rows": "index", "names_from": "columns", "values_from": "values", "agg": "aggfunc"},
           "melt": {"keep": "id_vars", "names_to": "var_name", "values_to": "value_name"},
           "copy": {"lineage": "rows_in"}}


def surface_text(w: Any) -> str:
    """*w* (a shorthand as written, a method on a pick, or a canonical
    expression) as text that ``read`` gives back as *w*: what a step was
    written as, kept beside its canonical form (saving, a step waiting for
    its input)."""
    from .text import _head_text, _modifier_text, to_text
    if isinstance(w, Expression):
        return to_text(w)
    if isinstance(w, (Computed, Packed)):
        return w.written
    if isinstance(w, TableWritten):
        settings = [(_SPOKEN.get(w.name, {}).get(k, k), v) for k, v in w.settings if v is not None]
        picks = ", ".join(_arg_text(p) for p in w.picks)
        kws = ", ".join(f"{k}={_arg_text(v)}" for k, v in settings)
        if w.name in TABLE:
            return f"mod.{w.name}({kws})({picks})"
        return f"{w.name}({', '.join(x for x in (picks, kws) if x)})"
    if isinstance(w, Written):
        head = _head_text(w.tool)                # a bound tool keeps its res["…"].
        parts = ", ".join(_verb_text(p) if isinstance(p, Verb) else _modifier_text(p) for p in w.parts)
        args = [_arg_text(v) for v in w.positional] + [f"{k}={_arg_text(v)}" for k, v in w.keywords]
        return f"{head}[{parts}]({', '.join(args)})" if parts else f"{head}({', '.join(args)})"
    raise TypeError(f"no text for {type(w).__name__}")


def _verb_text(v: Verb) -> str:
    of = next((x for k, x in v.args if k == "__of__"), ())
    args = [_arg_text(x) for x in of] + [f"{k}={_arg_text(x)}" for k, x in v.args if k != "__of__"]
    return f"mod.{v.name}({', '.join(args)})"


def _arg_text(v: Any) -> str:
    from .components import Literal
    from .text import _value_text
    if isinstance(v, Pick):
        return _shown(v)
    if isinstance(v, Resource):
        return f'res["{v.name}"]'
    if isinstance(v, (Packed, Computed)):
        return v.written
    if isinstance(v, Literal):
        return _value_text(v.value)
    return _value_text(v)


# ── running an expression now, on values (owner, 2026-12-01: D23, D27) ──────
def run_now(w: Any) -> Any:
    """*w* (an expression, or a shorthand as written) run now on its values,
    exactly as the same step would run: a DataFrame is a table (its rows the
    grid), anything else one cell, passed whole. Gives the output as a
    DataFrame. One reading the workflow runs only in a kernel."""
    import pandas as pd

    from .components import Literal, reads_workflow
    from .run import run, schemas_of
    from .table import Table
    if reads_workflow(w):
        raise TypeError(f"{surface_text(w)} reads the workflow: assign it to a kernel, "
                        f'k["…"] = …, or try it there with k.explore')
    tables: dict[str, Table] = {}

    def as_table(v: Any) -> Any:
        raw = v.value if isinstance(v, Literal) else v
        if isinstance(raw, pd.DataFrame):
            name = f"_{len(tables)}"
            tables[name] = Table.of(raw, id=name)
            return Pick(name)
        return v
    if isinstance(w, Expression):
        w = Expression(w.tool, w.modifiers, tuple((n, as_table(s)) for n, s in w.bindings))
    else:
        w = Written(w.tool, w.parts, tuple(as_table(v) for v in w.positional),
                    tuple((k, as_table(v)) for k, v in w.keywords))
    step = w.tool.name
    opened = open_(w, schemas_of(tables), step)
    if opened.expression is None:
        raise ValueError(_why(opened.problems))
    result = run(opened.expression, tables, step)
    if result.output is None:
        raise ValueError(_why(result.problems))
    return result.output.frame()


def _why(problems: Any) -> str:
    text = "; ".join(str(p) for p in problems)
    if any(p.condition == "RP2" for p in problems):
        text += (" — no rows to go over: map is for the grid, not the elements in a cell; "
                 "make a table first (a DataFrame)")
    return text
