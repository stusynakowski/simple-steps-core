"""The plan: what an expression will make, stated from the types before it
runs (roadmap phase 3, foundation 4: each primitive states its output from
the types, and the run is checked against that statement).

``plan(expression, inputs, step)`` takes the schemas of the steps the
expression reads and gives the output's :class:`Schema`, or the problems
that stop it, and what is said (warnings). Built here: a **user's cell
tool** under ``each_row``, ``each_group`` or ``once``, landing by
``place``, ``keep_if`` or ``unnest``, with ``rename`` and ``keep_input``.
Core's own tools, ``each_combination``, ``each_column`` and the spreads
come with their pieces (RP0 says so).

What isn't written is implied, by decided rules only: the landing by the
call (R18, R21: each row → ``"row"``; a group, or one call → ``"new_row"``),
a nest's scope ``"all"`` and its form ``list``.

Conditions: R11, R12, R17, R22, R23, R26 (conditions.md) and C2 (grammar.md
§2: the step or column isn't there). RP… are the plan's own, proposed
2026-11-29, listed in conditions.md.
"""

from __future__ import annotations

import collections.abc
import typing
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any


from .components import Expression, Group, Literal, Modifier, Pick, Resource, Window, mod
from .conditions import Problem, check
from .types import DECLARED, UNKNOWN, Column, Rows, Schema, may_fit, type_of, union

KEY = "key"                     # a mapping's keys unnested into rows (expand.md V2)


@dataclass(frozen=True)
class Plan:
    """What a step will make: its schema, or the problems that stop it; and
    what is said about it."""

    schema: Schema | None
    problems: tuple[Problem, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def valid(self) -> bool:
        return self.schema is not None and not self.problems


def plan(expression: Expression, inputs: Mapping[str, Schema], step: str) -> Plan:
    """The plan of *expression* as step *step*, reading the steps in *inputs*."""
    return planned(expression, inputs, step)[0]


def planned(expression: Expression, inputs: Mapping[str, Schema], step: str
            ) -> tuple[Plan, "_Planner | None"]:
    """The plan, and the planner's working (for the run, which reuses it)."""
    problems = list(check(expression))
    if problems:
        return Plan(None, tuple(problems)), None
    calls = expression.of_class("calls")
    if calls and calls[0].word == "fold" and (expression.tool.core or not expression.tool.parameters):
        return Plan(None, (Problem("RF2", f"a fold calls a tool f(acc, …), the value so far first; "
                                          f"{expression.tool.name} isn't one",
                                   "fold a tool of yours whose first parameter is acc"),)), None
    expression, fold = _fold_as_shape(expression)
    expression, by_read = _key_read(expression)
    planner = _Planner(expression, inputs, step)
    planner.by_read = by_read
    planner.fold = fold
    return planner.run(), planner


def _fold_as_shape(e: Expression) -> tuple[Expression, tuple | None]:
    """D73: ``calls.fold(initial=…, by=…)`` planned and landed as the shape
    it has, ``each_group(by=…)`` or ``once()``; ``(initial, acc's name)``
    kept for the run, which calls the tool row by row within each unit."""
    from .components import Modifier
    calls = e.of_class("calls")
    if not (calls and calls[0].word == "fold"):
        return e, None
    by = calls[0].arg("by")
    shaped = (Modifier("calls", "each_group", (("by", by),)) if by is not None
              else Modifier("calls", "once", ()))
    mods = tuple(shaped if m is calls[0] else m for m in e.modifiers)
    return Expression(e.tool, mods, e.bindings), (calls[0].arg("initial"), e.tool.parameters[0].name)


def _key_read(e: Expression) -> tuple[Expression, str | None]:
    """``each_group(by=key(pick, read=…))`` as the plain pick and its reading,
    so everything after reads one shape (nest.md §A.1)."""
    from .components import Key, Modifier
    calls = e.of_class("calls")
    by = calls[0].arg("by") if calls else None
    if not (calls and calls[0].word == "each_group" and isinstance(by, Key)):
        return e, None
    mods = tuple(Modifier(m.cls, m.word, tuple((k, by.of if k == "by" else v) for k, v in m.args))
                 if m is calls[0] else m for m in e.modifiers)
    return Expression(e.tool, mods, e.bindings), by.read


@dataclass(frozen=True)
class _Arg:
    """One bound argument, as the tool will get it."""

    param: str
    source: Any
    nest: Modifier | None
    type: Any                   # what each call gets, as a hint (None: unknown)


class _Planner:
    def __init__(self, e: Expression, inputs: Mapping[str, Schema], step: str) -> None:
        self.e, self.inputs, self.step = e, inputs, step
        self.problems: list[Problem] = []
        self.warnings: list[str] = []
        written = e.of_class("calls")
        self.calls = written[0].word if written else None       # take checks its own
        # what the run reuses, so the plan and the run take one path (foundation 4)
        self.args: list[_Arg] = []
        self.source: tuple[Pick, Schema] | None = None
        self.matched: set[str] = set()              # steps read row by row through relate (R17, a)
        self.raw: list[Column] = []          # the written columns, before rename and suffix

    def stop(self, condition: str, message: str, fix: str | None = None) -> Plan:
        return Plan(None, (*self.problems, Problem(condition, message, fix)), tuple(self.warnings))

    def run(self) -> Plan:
        e = self.e
        if e.tool.core and e.tool.name == "take":
            from .core_tools import take_schema, take_spec
            pick = dict(e.bindings).get("table")
            schema = self.inputs.get(pick.step) if isinstance(pick, Pick) else None
            if isinstance(pick, Pick) and schema is None:
                self.schema_of(pick)
                return Plan(None, tuple(self.problems))
            if isinstance(pick, Pick) and (self.columns_of(pick, schema) is None
                                           or not self.condition_fits(pick, schema)):
                return Plan(None, tuple(self.problems))
            spec = take_spec(e, schema, self.problems, steps=list(self.inputs))
            if spec is None:
                return Plan(None, tuple(self.problems))
            self.take = spec
            return Plan(take_schema(spec, schema), (), tuple(self.warnings))
        from .steps import SETTINGS as STEPS
        if e.tool.core and e.tool.name in STEPS:
            from .steps import schema_of_step, spec_of as step_spec
            spec = step_spec(e, self.inputs, self.problems)
            if spec is not None:
                self.condition_fits(spec.pick, self.inputs[spec.pick.step])
            if spec is None or self.problems:
                return Plan(None, tuple(self.problems), tuple(self.warnings))
            self.step_spec = spec
            return Plan(schema_of_step(spec, self.inputs, self.warnings), (), tuple(self.warnings))
        from .combines import SETTINGS as COMBINES
        if e.tool.core and e.tool.name in COMBINES:
            from .combines import schema_of_combine, spec_of
            spec = spec_of(e, self.inputs, self.problems)
            if spec is not None:
                for p in spec.picks:
                    if not self.condition_fits(p, self.inputs[p.step]):
                        break
            if spec is None or self.problems:
                return Plan(None, tuple(self.problems), tuple(self.warnings))
            self.combine = spec
            return Plan(schema_of_combine(spec, self.inputs, self.warnings), (), tuple(self.warnings))
        if e.tool.core and e.tool.fn is None:
            return self.stop("RP0", f"core.{e.tool.name}'s plan comes with core's own tools "
                                    f"(a later piece)")
        if self.calls == "each_column":
            from .percolumn import plan_each_column
            return plan_each_column(self)
        if self.calls == "each_combination":
            from .sweep import plan_each_combination
            return plan_each_combination(self)
        spreads = [m for m in e.of_class("input") if m.word in ("as_keywords", "as_positions")]
        if spreads and self.calls != "each_row":
            return self.stop("RP0", f"mod.input.{spreads[0].word} with {self.calls} comes later; "
                                    f"with mod.calls.each_row() it works now")
        if len(spreads) > 1:
            return self.stop("RF4", "one spread per call: a cell into the keywords, or the positions")
        args = [self.arg(param, src) for param, src in e.bindings]
        if self.problems:
            return Plan(None, tuple(self.problems), tuple(self.warnings))
        self.lookups = {m.arg("param"): m for m in e.of_class("input") if m.word == "lookup"}
        self.args = args
        source = self.source = self.row_source(args)
        if not self.problems:
            self.lookup_fits(source)
        if not self.problems and source is not None:
            self.keys_readable(source)
        if self.problems:
            return Plan(None, tuple(self.problems), tuple(self.warnings))
        for a in args:
            self.fit(a)
        schema = self.output(source)
        if self.problems or schema is None:
            return Plan(None, tuple(self.problems), tuple(self.warnings))
        return Plan(replace(schema, rows_of=self.same_rows(source), rows_from=self.rows_from(source)),
                    (), tuple(self.warnings))

    def rows_from(self, source: tuple[Pick, Schema] | None) -> tuple[str, ...]:
        """The steps each output row came from exactly one row of: one call
        per row, each output row from its call's row (kept, dropped, or
        unnested into several: never several input rows into one)."""
        if source is None or self.calls != "each_row":
            return ()
        out = {m.word: m for m in self.e.of_class("output")}
        if out.get("place", mod.output.place("row")).arg("where") != "row" and "keep_if" not in out:
            return ()
        if "unnest" in out and out["unnest"].arg("into") == "table":
            return ()
        step = source[0].step
        return tuple(dict.fromkeys((step, *source[1].rows_from, self.origin(step))))

    def same_rows(self, source: tuple[Pick, Schema] | None) -> str | None:
        """The step whose rows this step's are, one to one: one call per row
        of a whole step, landing on its row, none kept out, none unnested
        into more (Schema.rows_of)."""
        if source is None or source[0].rows is not None:
            return None
        out = {m.word: m for m in self.e.of_class("output")}
        if (self.calls == "each_group" and "keep_if" not in out and "unnest" not in out
                and out.get("place", mod.output.place("new_row")).arg("where") == "group_rows"):
            return source[1].rows_of or source[0].step     # each group's value on its rows (X19)
        if self.calls != "each_row":
            return None
        if "keep_if" in out or out.get("place", mod.output.place("row")).arg("where") != "row":
            return None
        if "unnest" in out and out["unnest"].arg("into") in ("rows", "table"):
            return None
        return source[1].rows_of or source[0].step

    # ── the arguments ───────────────────────────────────────────────────────
    def arg(self, param: str, src: Any) -> _Arg | None:
        nest = next((m for m in self.e.of_class("input")
                     if m.word == "nest" and m.arg("param") == param), None)
        if isinstance(src, Literal):
            return _Arg(param, src, None, type_of(src.value))
        if isinstance(src, Resource):
            return _Arg(param, src, None, None)
        schema = self.schema_of(src)
        if schema is None:
            return None
        columns = self.columns_of(src, schema)
        if columns is None or not self.condition_fits(src, schema):
            return None
        looked = any(m.word == "lookup" and m.arg("param") == param for m in self.e.of_class("input"))
        if looked:
            if len(columns) != 1:
                self.problems.append(Problem("RP1", f"{param!r} is looked up, one value per row, "
                                                    f"and its pick has {len(columns)} columns",
                                             f"pick one column, wf[{src.step!r}][\"…\"]"))
                return None
            p = self.e.tool.parameter(param)
            cell = columns[0].type
            takes_list = p is not None and (typing.get_origin(p.type) or p.type) is list
            kind = (list[cell] if cell is not None else list) if takes_list else (
                cell | None if cell is not None else None)       # no match: absent (JN19)
            return _Arg(param, src, None, kind)
        convert = next((m.arg("to") for m in self.e.of_class("input")
                        if m.word == "convert" and m.arg("param") == param), None)
        form = nest.arg("form", "list") if nest is not None else None
        if form in (None, "list", "array") and len(columns) != 1:
            what = "a cell per row" if nest is None else f"nested as a {form}"
            self.problems.append(Problem(
                "RP1", f"{param!r} is {what}, and its pick has {len(columns)} columns",
                f"pick one column, wf[{src.step!r}][\"…\"], or nest it as a table: "
                f"mod.input.nest({param!r}, form=\"table\")"))
            return None
        if form == "dict":
            self.problems.append(Problem("RP0", "the plan of nest(form=\"dict\") is a later piece"))
            return None
        col = columns[0] if len(columns) == 1 else None
        cell = convert if convert is not None else (col.type if col is not None else None)
        if cell is not None and col is not None and col.gaps:
            cell = cell | None if convert is None else cell
        if form is None:
            kind = cell
        elif form == "list":
            kind = list[cell] if cell is not None else list
        elif form == "array":                       # numpy and pandas only for these forms
            import numpy as np
            kind = np.ndarray
        else:
            import pandas as pd
            kind = pd.DataFrame
        return _Arg(param, src, nest, kind)

    def schema_of(self, pick: Pick) -> Schema | None:
        schema = self.inputs.get(pick.step)
        if schema is None:
            known = ", ".join(sorted(self.inputs)) or "none"
            self.problems.append(Problem("C2", f"no step {pick.step!r} to read (the steps: {known})"))
        return schema

    def condition_fits(self, pick: Pick, schema: Schema) -> bool:
        """A pick's condition: its columns there (C2), its tests decidable on
        their types (TK8, TK20), its row tests on the pick's own step."""
        from .rows import Condition, columns_of, steps_of, tests_of, type_problem
        if not isinstance(pick.rows, Condition):
            return True
        missing = [n for n in columns_of(pick.rows) if schema.column(n) is None]
        if missing and schema.columns_known:
            self.problems.append(Problem("C2", f"the condition reads cols[{missing[0]!r}], which "
                                               f"{pick.step!r} doesn't have",
                                         f"its columns: {', '.join(schema.names) or 'none'}"))
            return False
        other = [s for s in steps_of(pick.rows) if s != pick.step and s not in self.inputs]
        if other:
            self.problems.append(Problem("C2", f"the condition tests row[{other[0]!r}], and there is "
                                               f"no step {other[0]!r} to trace its rows to",
                                         f"the steps: {', '.join(sorted(self.inputs)) or 'none'}"))
            return False
        for t in tests_of(pick.rows):
            col = schema.column(t.on.name) if hasattr(t.on, "name") else None
            why = type_problem(t, col.type if col is not None else None)
            if why is not None:
                self.problems.append(Problem("TK20" if "TK20" in why else "TK8", why))
                return False
        return True

    def columns_of(self, pick: Pick, schema: Schema) -> tuple[Column, ...] | None:
        if pick.columns is None:
            return schema.columns
        names = (pick.columns,) if isinstance(pick.columns, str) else pick.columns
        missing = [n for n in names if schema.column(n) is None]
        if missing and schema.columns_known:
            self.problems.append(Problem(
                "C2", f"{pick.step!r} has no column {missing[0]!r}",
                f"its columns: {', '.join(schema.names) or 'none'}"))
            return None
        if missing:                                 # never silent before the run (the app's M12)
            said = f"{pick.step!r} hasn't run: its column {missing[0]!r} is checked when it runs"
            if said not in self.warnings:
                self.warnings.append(said)
        return tuple(schema.column(n) or Column(n) for n in names)

    # ── whose rows the calls go over ────────────────────────────────────────
    def lookup_fits(self, source: tuple[Pick, Schema] | None) -> None:
        """A lookup (joins.md §E): one call per row (JN18); its key on this
        side a column of the rows the calls go over, on the other a column
        of the step looked in; the keys' types agreeing (JN21: JN11, JN14)."""
        from .combines import _holds_lists, _keys_agree, _name
        for param, m in self.lookups.items():
            if self.calls != "each_row":
                self.problems.append(Problem("JN18", f"a lookup finds a value for each row: "
                                                     f"mod.calls.each_row(), not {self.calls}"))
                return
            on = m.arg("on")
            pairs = ({on: on} if isinstance(on, str) else dict(on) if isinstance(on, dict) else None)
            if not pairs or not all(isinstance(k, str) and isinstance(v, str) for k, v in pairs.items()):
                self.problems.append(Problem("RF8", "a lookup's on= is a column's name, or a dict of "
                                                    "this step's column: the other step's",
                                             'on="sku", or on={"sku": "code"}'))
                return
            other: Pick = dict(self.e.bindings)[param]
            there = self.inputs[other.step]
            if source is None:
                self.problems.append(Problem("RP2", "a lookup goes with the rows the calls go over, "
                                                    "and no argument gives them"))
                return
            here = source[1]
            for mine, theirs in pairs.items():
                a, b = here.column(mine), there.column(theirs)
                if a is None or b is None:
                    which, step, name = (("this", source[0].step, mine) if a is None
                                         else ("the other", other.step, theirs))
                    self.problems.append(Problem("C2", f"the lookup's key {name!r} isn't a column of "
                                                       f"{step!r} ({which} side)"))
                    return
                if _holds_lists(a.type) or _holds_lists(b.type):
                    self.problems.append(Problem("JN14", f"the lookup's key {mine!r} holds lists, "
                                                         f"matched by key(…, read=…), which comes later"))
                elif a.type is not None and b.type is not None and not _keys_agree(a.type, b.type):
                    self.problems.append(Problem("JN11", f"the lookup's key is {_name(a.type)} here "
                                                         f"({mine!r}) and {_name(b.type)} in "
                                                         f"{other.step!r} ({theirs!r})",
                                                 "convert one"))

    def keys_readable(self, source: tuple[Pick, Schema]) -> None:
        """nest.md §A.1, H2: a group key holding lists or dicts has several
        readings, so with none written it is refused, naming them."""
        from .combines import _holds_lists
        keys = []
        calls = self.e.of_class("calls")
        if self.calls == "each_group" and getattr(self, "by_read", None) is None:
            keys.append(calls[0].arg("by"))
        for m in self.e.of_class("input"):
            over = m.arg("over") if m.word == "nest" else None
            if isinstance(over, (Group, Window)) and getattr(over, "by", None) is not None:
                keys.append(over.by)
        for k in keys:
            col = source[1].column(k.columns) if isinstance(k.columns, str) else None
            if col is not None and _holds_lists(col.type):
                self.problems.append(Problem(
                    "NS6", f"the key {k.columns!r} holds lists: grouped by each item, the exact "
                           f"list, or its items in any order?",
                    f'write one: key(wf["{k.step}"]["{k.columns}"], read="each" | "exact" | "set")'))

    def row_source(self, args: list[_Arg]) -> tuple[Pick, Schema] | None:
        """The pick whose rows the calls are made over: every argument given
        per row, or per group, must come from those rows (R17)."""
        picks: list[tuple[str, Pick]] = []
        whole: list[tuple[str, Pick]] = []          # nested over "all": rows only if nothing else gives them
        for a in args:
            if not isinstance(a.source, Pick) or a.param in getattr(self, "lookups", {}):
                continue                         # a looked-up value comes from other rows (§E)
            over = a.nest.arg("over", "all") if a.nest is not None else None
            if over is None and fixed_cell(a.source) and self.calls in ("each_row", "each_group"):
                whole.append((a.param, a.source))   # R17: one fixed cell, the same for every call
                continue
            if self.calls == "each_row":
                if over is None or isinstance(over, Window):
                    picks.append((a.param, a.source))
                    if isinstance(over, Window) and over.by is not None:
                        picks.append((f"{a.param}'s window key", over.by))
                elif isinstance(over, Group):
                    picks += [(a.param, a.source), (f"{a.param}'s group key", over.by)]
                elif over == "all":
                    whole.append((a.param, a.source))
            elif self.calls == "each_group" and over == "group":
                picks.append((a.param, a.source))
            elif self.calls == "once":
                picks.append((a.param, a.source))
        by = self.e.of_class("calls")[0].arg("by") if self.calls == "each_group" else None
        if isinstance(by, Pick):                    # none: RF2 refuses it already
            picks.insert(0, ("the group key", by))
        if not picks and whole and self.calls == "each_row":   # RP2 as written (owner, 2026-11-30):
            picks = whole[:1]                       # a column given whole, or a fixed cell, gives its rows
        if not picks:
            if self.calls == "once":
                return None                         # one call, nothing read: one row
            self.problems.append(Problem(
                "RP2", f"mod.calls.{self.calls}() goes over rows, and no argument gives them",
                "bind an argument to a pick: param=wf[\"…\"][\"…\"]"))
            return None
        first_name, first = picks[0]
        unnested = {a.param for a in args if a.nest is None}
        self.matched = set()                        # steps read row by row through relate (R17, a)
        for name, p in picks[1:]:
            if (p.step, p.rows) != (first.step, first.rows):
                if self.calls == "once":
                    continue                        # each given whole: any steps (R15)
                if (self.calls == "each_row" and name in unnested and p.rows is None
                        and self.origin(p.step) in self.reach(first.step)):
                    self.matched.add(p.step)        # the call's rows, one to one (owner, 2026-11-30)
                    continue
                self.problems.append(Problem(
                    "R17", f"{name} comes from {_rows_text(p)}, and {first_name} from "
                           f"{_rows_text(first)}: one call per row needs one set of rows",
                    "join them first, or look the value up in the call (mod.input.lookup)"))
                return None
        missing = [p for _, p in picks if p.step not in self.inputs]
        if missing:                                 # a step that isn't there: C2, never a crash
            self.problems.append(Problem("C2", f"no step {missing[0].step!r} to read (the steps: "
                                               f"{', '.join(sorted(self.inputs)) or 'none'})"))
            return None
        schema = self.inputs[first.step]
        return first, schema

    def reach(self, step: str) -> set[str]:
        """The steps each of *step*'s rows has exactly one row of: itself,
        the steps it came from (Schema.rows_from), and their origins."""
        s = self.inputs.get(step)
        back = (step, *(s.rows_from if s is not None else ()))
        return {x for b in back for x in (b, self.origin(b))}

    def origin(self, step: str) -> str:
        s = self.inputs.get(step)
        return (s.rows_of if s is not None else None) or step

    # ── the types ───────────────────────────────────────────────────────────
    def fit(self, a: _Arg) -> None:
        p = self.e.tool.parameter(a.param)
        if p is None or p.type is None or a.type is None:
            return
        if not may_fit(a.type, p.type):
            self.warnings.append(
                f"R11: {a.param!r} gets {_name(a.type)}, and {self.e.tool.name} takes "
                f"{_name(p.type)}: the cells that don't fit fail, naming their input")
        elif _may_be_none(a.type) and not _may_be_none(p.type) and a.nest is None:
            self.warnings.append(
                f"R12: {a.param!r} may get a gap, and {self.e.tool.name}'s {a.param} isn't "
                f"Optional: such a cell fails, with its reason")

    # ── the output ──────────────────────────────────────────────────────────
    def output(self, source: tuple[Pick, Schema] | None) -> Schema | None:
        e = self.e
        out_mods = {m.word: m for m in e.of_class("output")}
        place = out_mods["place"].arg("where") if "place" in out_mods else (
            "row" if self.calls == "each_row" else "new_row")
        into = out_mods["unnest"].arg("into") if "unnest" in out_mods else None
        rows_in = _rows_of(source) if source is not None else Rows.exactly(1)

        if into == "table":                         # the returned table is the step's (or each a cell)
            return Schema((), Rows(0, None), columns_known=False)
        if "keep_if" in out_mods:                   # take on the output (R19)
            pick, schema = source
            return Schema(schema.columns, Rows(0, rows_in.at_most), schema.columns_known)

        written, known = self.written(into)
        if written is None:
            return None
        self.raw = list(written)
        written, known = self.renamed(written, known, out_mods.get("rename"))
        if written is None:
            return None

        # the rows
        if self.calls == "each_group" and place == "new_row":
            rows = Rows(min(1, rows_in.at_least), rows_in.at_most)
        elif self.calls == "once" and place == "new_row":
            rows = Rows.exactly(1)
        else:
            rows = rows_in
        if into == "rows":
            rows = Rows(rows.at_least, None)        # a row never lost by unnesting (V4, V19)

        # what is kept beside
        beside: list[Column] = []
        if self.calls == "each_group" and place == "new_row":
            by = e.of_class("calls")[0].arg("by")
            key = source[1].column(by.columns) if isinstance(by.columns, str) else None
            read = getattr(self, "by_read", None)
            if key is not None and read in ("each", "set"):
                item = typing.get_args(key.type)[0] if typing.get_args(key.type) else None
                key = Column(key.name, (item if read == "each" else list), "observed" if
                             (item if read == "each" else list) is not None else "unknown")
            beside.append(key or Column(by.columns if isinstance(by.columns, str) else "group"))
        if "keep_input" in out_mods:
            if place == "new_row" and self.calls != "each_row":
                self.problems.append(Problem(
                    "RP6", "keep_input keeps the input's columns beside the output, and the "
                           "output lands on new rows, one per call, which have no input row",
                    "place(\"group_rows\"), or leave keep_input out"))
                return None
            beside += [c for c in source[1].columns if c not in beside]
        return Schema(tuple(beside) + self.suffixed(beside, written), rows,
                      known and (source is None or source[1].columns_known
                                 or "keep_input" not in out_mods))

    def written(self, into: str | None) -> tuple[list[Column] | None, bool]:
        """The columns the tool's output makes, and whether they are all known."""
        ret = self.e.tool.returns
        cert = DECLARED if ret is not None else UNKNOWN

        def col(name: str, hint: Any) -> Column:
            return Column(name, hint, DECLARED if hint is not None else UNKNOWN)

        if into is None:
            return [Column(self.step, ret, cert)], True
        fields = _record_fields(ret)
        origin = typing.get_origin(ret) or ret
        if into == "rows":
            if ret is None:
                return [Column(self.step)], True
            if fields is not None:                  # a record by field (V3)
                return [col(KEY, str), col(self.step, union(set(fields.values())))], True
            if _is_mapping(origin):
                k, v = (typing.get_args(ret) or (None, None))
                return [col(KEY, k), col(self.step, v)], True
            if _is_sequence(origin):
                args = typing.get_args(ret)
                item = (args[0] if len(args) == 1 or (len(args) == 2 and args[1] is Ellipsis)
                        else union(set(args)) if args else None)
                return [col(self.step, item)], True
            self.warnings.append(f"R22: {self.e.tool.name} returns {_name(ret)}, one value: "
                                 f"unnested into rows it passes through as one item")
            return [Column(self.step, ret, DECLARED)], True
        # into columns (R23)
        if fields is not None:
            return [col(f, t) for f, t in fields.items()], True
        if ret is None or _is_mapping(origin) or _is_sequence(origin):
            return [], False                        # names known only by running
        self.warnings.append(f"R23: {self.e.tool.name} returns {_name(ret)}, one value, which "
                             f"has no fields to make columns of: each row fails")
        return [], False

    def renamed(self, written: list[Column], known: bool, rename: Modifier | None
                ) -> tuple[list[Column] | None, bool]:
        if rename is None:
            return written, known
        to = rename.arg("to")
        names = [c.name for c in written]
        if isinstance(to, str):
            if len(written) != 1:
                self.problems.append(Problem("RP5", f"rename gives one name, and the output "
                                                    f"has {len(written) if known else 'unknown'} "
                                                    f"columns", "give a list, or a dict old: new"))
                return None, known
            return [_with_name(written[0], to)], known
        if isinstance(to, list):
            if not known or len(to) != len(written) or not all(isinstance(n, str) and n for n in to):
                self.problems.append(Problem("RP5", f"rename gives {len(to)} names, and the output "
                                                    f"has {len(written) if known else 'unknown'} "
                                                    f"columns", f"its columns: {names}"))
                return None, known
            return [_with_name(c, n) for c, n in zip(written, to)], known
        bad = [k for k in to if k not in names]
        if known and bad:
            self.problems.append(Problem("RP5", f"rename names {bad[0]!r}, which the output "
                                                f"doesn't have", f"its columns: {names}"))
            return None, known
        return [_with_name(c, to.get(c.name, c.name)) for c in written], known

    def suffixed(self, beside: list[Column], written: list[Column]) -> tuple[Column, ...]:
        """R26: an output named like a column kept beside it is suffixed, and said."""
        taken = {c.name for c in beside}
        out = []
        for c in written:
            name, n = c.name, 1
            while name in taken:
                name, n = f"{c.name}_{n}", n + 1
            if name != c.name:
                self.warnings.append(f"R26: the output {c.name!r} is named {name!r}, since the "
                                     f"input's {c.name!r} is kept beside it")
            taken.add(name)
            out.append(_with_name(c, name))
        return tuple(out)


# ── helpers ─────────────────────────────────────────────────────────────────

def _rows_of(source: tuple[Pick, Schema]) -> Rows:
    from .rows import Condition
    pick, schema = source
    rows, n = pick.rows, schema.rows
    if rows is None:
        return n
    if isinstance(rows, Condition):
        return Rows(0, n.at_most)                     # at most the input's (TK25)
    if isinstance(rows, int):
        return Rows.exactly(1)
    if isinstance(rows, tuple):
        return Rows.exactly(len(rows))
    if n.exact is not None:
        return Rows.exactly(len(range(n.exact)[rows]))
    return Rows(0, n.at_most)


def _rows_text(p: Pick) -> str:
    return f"{p.step!r}" + ("" if p.rows is None else f" rows {p.rows!r}")


def _with_name(c: Column, name: str) -> Column:
    return Column(name, c.type, c.certainty, c.gaps)


def _record_fields(hint: Any) -> dict | None:
    import dataclasses
    if isinstance(hint, type) and issubclass(hint, tuple) and hasattr(hint, "_fields"):
        ann = typing.get_type_hints(hint)
        return {f: ann.get(f) for f in hint._fields}
    if isinstance(hint, type) and dataclasses.is_dataclass(hint):
        return dict(typing.get_type_hints(hint))
    return None


def _is_mapping(origin: Any) -> bool:
    return isinstance(origin, type) and issubclass(origin, collections.abc.Mapping)


def _is_sequence(origin: Any) -> bool:
    return isinstance(origin, type) and issubclass(origin, (list, tuple)) \
        and not hasattr(origin, "_fields")


def _may_be_none(hint: Any) -> bool:
    return type(None) in typing.get_args(hint)


def _name(hint: Any) -> str:
    return getattr(hint, "__name__", None) if isinstance(hint, type) else str(hint)


def fixed_cell(p: Any) -> bool:
    """``wf["q"][0]["y"]``: one row by number, one column: one fixed cell,
    fine beside any rows (R17, as written)."""
    return (isinstance(p, Pick) and isinstance(p.columns, str) and isinstance(p.rows, int)
            and not isinstance(p.rows, bool))
