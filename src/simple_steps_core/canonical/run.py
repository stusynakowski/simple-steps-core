"""Running an expression: each call made, each cell's state and lineage
written, and the output checked against its plan (roadmap phase 3:
foundation 4, hooks 5 and 7).

``run(expression, inputs, step)`` plans the expression from its inputs'
schemas, runs it on their :class:`Table`s, and gives a :class:`Run`: the
output table (its data, every cell's id, its state table, its lineage), the
plan, and what is said. The run takes the plan's own working (its arguments,
its rows, its columns), so the two never take different paths, and
``conforms`` checks the output against the plan's schema; a difference is a
problem (PL1), never let through.

**The run loop** (hook 5): before each call, a :class:`Cancel` is looked
at; after each, an :class:`Event` goes to ``on_event``. A cancelled run
stops between calls; the cells not reached are ``pending``, "cancelled".

**Each cell's state** (model.md §2): ``known``; ``failed`` with its reason
(the call raised; it returned what its type doesn't allow; a gap into a
parameter that isn't ``Optional``, R12); ``blocked``, naming the input cell
that stops it (an input failed or blocked, V8; a value that doesn't
convert, CV14; the step stopped after n failures); ``pending``, "cancelled".
A ``None`` a tool returns is ``known``; a gap is ``absent``.

Built here: what the plan builds (a user's cell tool; each_row, each_group,
once; place, keep_if, unnest, rename, keep_input), with ``on_failure``
(retry, default, stop_after) and ``progress`` per step; a time limit per
call or per step (D83: each call in its own process, :mod:`.limited`; one
past its limit stopped, its cell failed). Pace beyond one call at a time is
refused until it's built (RN0).
"""

from __future__ import annotations

import json
import math
import time
import dataclasses
import functools
import typing
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from dataclasses import replace as replace_lineage
from types import MappingProxyType
from typing import Any

import numpy as np
import pandas as pd

from .components import Expression, Group, Literal, Pick, Resource, Window, strict
from .conditions import Problem
from .plan import KEY, Plan, _record_fields, fixed_cell, planned
from .table import ABSENT, CellId, CellState, Lineage, Table
from .types import GAP, conforms, fits, for_tool, is_gap, schema_of


# ── the run loop's hooks ────────────────────────────────────────────────────

class Cancel:
    """A run's cancel: whoever holds it may cancel; the run looks before
    each call. One per run, held by its caller (nothing at module level)."""

    __slots__ = ("_cancelled",)

    def __init__(self) -> None:
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    @property
    def cancelled(self) -> bool:
        return self._cancelled


@dataclass(frozen=True)
class Event:
    """What the run loop says: ``"call"`` after each call (its number, of how
    many, the state it left, its seconds), then ``"done"`` or ``"cancelled"``."""

    kind: str
    call: int
    calls: int
    state: str | None = None
    seconds: float = 0.0


@dataclass(frozen=True)
class Run:
    """A run's output table (None when it couldn't run), its plan, what
    stopped it, what is said, whether it was cancelled, and how many calls
    were made."""

    output: Table | None
    plan: Plan
    problems: tuple[Problem, ...] = ()
    warnings: tuple[str, ...] = ()
    cancelled: bool = False
    calls: int = 0
    #: D58: each clean call's outcome by its arguments, for the next run to reuse
    memo: dict = field(default_factory=dict, compare=False, repr=False)


def schemas_of(tables: Mapping[str, Table]) -> dict[str, Schema]:
    """Each table's schema, with the step whose rows its rows are, one to
    one, as its lineage records (Schema.rows_of; R17, a)."""
    return {name: dataclasses.replace(schema_of(t.frame()), rows_of=rows_of(name, tables),
                                      rows_from=rows_from(name, tables))
            for name, t in tables.items()}


def rows_from(name: str, tables: Mapping[str, Table], seen: frozenset = frozenset()) -> tuple[str, ...]:
    """The steps each of *name*'s rows came from exactly one row of, as its
    lineage records (Schema.rows_from): every row mapped to a row there."""
    t = tables[name]
    lin = t.lineage
    if lin is None or lin.rows_of is None or name in seen:
        return ()
    src = next((s for s, u in tables.items() if u.id == lin.rows_of and s != name), None)
    if src is None:
        return ()
    back = dict(lin.rows)
    there = set(tables[src].row_ids)
    if set(back) != set(t.row_ids) or not set(back.values()) <= there:
        return ()
    further = rows_from(src, tables, seen | {name})
    return tuple(dict.fromkeys((src, *further, rows_of(src, tables) or src)))


def rows_of(name: str, tables: Mapping[str, Table], seen: frozenset = frozenset()) -> str | None:
    """The step whose rows *name*'s are, one to one: its lineage names the
    table its rows came from, each row from a different one, every one of
    them; and so on back (None: its own)."""
    t = tables[name]
    lin = t.lineage
    if lin is None or lin.rows_of is None or name in seen:
        return None
    src = next((s for s, u in tables.items() if u.id == lin.rows_of and s != name), None)
    if src is None:
        return None
    back = dict(lin.rows)
    if (set(back) != set(t.row_ids) or len(set(back.values())) != len(back)
            or set(back.values()) != set(tables[src].row_ids)):
        return None
    return rows_of(src, tables, seen | {name}) or src


def _back_to(t: Table, target: str, tables: Mapping[str, Table]) -> dict[int, int]:
    """Each of *t*'s rows, the row of table *target* it was made from,
    following lineage row by row; empty when lineage doesn't reach it."""
    by_id = {u.id: u for u in tables.values()}
    out = {r: r for r in t.row_ids}
    seen = set()
    while t.id != target:
        if t.lineage is None or t.lineage.rows_of not in by_id or t.id in seen:
            return {}
        seen.add(t.id)
        back = dict(t.lineage.rows)
        out = {r: back[x] for r, x in out.items() if x in back}
        t = by_id[t.lineage.rows_of]
    return out


def run(expression: Expression, inputs: Mapping[str, Table], step: str, *,
        resources: Mapping[str, Any] | None = None,
        on_event: Callable[[Event], None] | None = None,
        cancel: Cancel | None = None, table_id: str | None = None,
        previous: Table | None = None, memo: Mapping | None = None) -> Run:
    """Run *expression* as step *step* on the tables in *inputs*. Given the
    step's *previous* output, a row made from the same place (the same input
    row, group key, or item) keeps its row id, and a column of the same name
    its column id, so a pick of a computed step's rows follows them across
    reruns (identity.md §2). Given *memo*, the last run's clean outcomes by
    their arguments (D58, lazy runs), a call whose arguments are the same
    isn't made again: its outcome is reused."""
    schemas = schemas_of(inputs)
    pl, planner = planned(expression, schemas, step)
    if not pl.valid:
        return Run(None, pl, pl.problems, pl.warnings)
    resources = resources or {}
    problems = _cant_run_yet(expression, planner) + tuple(
        Problem("RN1", f"no resource {s.name!r}", f"the resources: {', '.join(resources) or 'none'}")
        for _, s in expression.bindings if isinstance(s, Resource) and s.name not in resources)
    if problems:
        return Run(None, pl, problems, pl.warnings)
    if expression.tool.core and expression.tool.name == "take":
        from .core_tools import TakeFails, run_take
        warnings = list(pl.warnings)
        pick = planner.take.pick
        try:
            out = run_take(planner.take, inputs[pick.step], table_id or (
                previous.id if previous is not None else uuid.uuid4().hex), previous, warnings, inputs)
        except TakeFails as e:
            return Run(None, pl, (e.problem,), tuple(warnings))
        differs = conforms(pl.schema, out.frame())
        return Run(out, pl, tuple(Problem("PL1", f"the run differs from its plan: {d}")
                                  for d in differs), tuple(warnings), False, 1)
    from .steps import SETTINGS as STEPS
    if expression.tool.core and expression.tool.name in STEPS:
        from .steps import StepFails, run_step
        warnings = list(pl.warnings)
        try:
            out = run_step(planner.step_spec, inputs, pl.schema, table_id or (
                previous.id if previous is not None else uuid.uuid4().hex), previous, warnings)
        except StepFails as e:
            return Run(None, pl, (e.problem,), tuple(warnings))
        differs = conforms(pl.schema, out.frame())
        return Run(out, pl, tuple(Problem("PL1", f"the run differs from its plan: {d}")
                                  for d in differs), tuple(warnings), False, 1)
    from .combines import SETTINGS as COMBINES
    if expression.tool.core and expression.tool.name in COMBINES:
        from .combines import CombineFails, run_combine
        warnings = list(pl.warnings)
        try:
            out = run_combine(planner.combine, inputs, pl.schema, table_id or (
                previous.id if previous is not None else uuid.uuid4().hex), previous, warnings)
        except CombineFails as e:
            return Run(None, pl, (e.problem,), tuple(warnings))
        differs = conforms(pl.schema, out.frame())
        return Run(out, pl, tuple(Problem("PL1", f"the run differs from its plan: {d}")
                                  for d in differs), tuple(warnings), False, 1)
    if planner.calls == "each_combination":
        from .sweep import run_each_combination
        out, calls, cancelled = run_each_combination(
            expression, planner, inputs, resources,
            table_id or (previous.id if previous is not None else uuid.uuid4().hex),
            previous, on_event, cancel or Cancel())
        differs = conforms(pl.schema, out.frame())
        return Run(out, pl, tuple(Problem("PL1", f"the run differs from its plan: {d}")
                                  for d in differs), tuple(pl.warnings), cancelled, calls)
    if planner.calls == "each_column":
        from .combines import CombineFails
        from .percolumn import run_each_column
        warnings = list(pl.warnings)
        try:
            out, calls, cancelled = run_each_column(
                expression, planner, pl, inputs, resources,
                table_id or (previous.id if previous is not None else uuid.uuid4().hex),
                previous, on_event, cancel or Cancel(), warnings)
        except CombineFails as e:
            return Run(None, pl, (e.problem,), tuple(warnings))
        differs = conforms(pl.schema, out.frame())
        return Run(out, pl, tuple(Problem("PL1", f"the run differs from its plan: {d}")
                                  for d in differs), tuple(warnings), cancelled, calls)
    return _Runner(planner.e, inputs, step, pl, planner, resources, on_event,
                   cancel or Cancel(), table_id or (previous.id if previous is not None
                                                    else uuid.uuid4().hex), previous, memo).go()


def _cant_run_yet(e: Expression, planner: Any = None) -> tuple[Problem, ...]:
    out = []
    for m in e.of_class("run"):
        if m.word == "time_limit" and (e.tool.core or getattr(planner, "calls", None)
                                       in ("each_combination", "each_column")):
            out.append(Problem("RN0", f"a time limit applies to a tool's own calls, made one "
                                      f"by one; {'a core tool' if e.tool.core else planner.calls} "
                                      f"isn't limited yet (D83)", "leave the time limit out"))
        if m.word == "pace" and (m.arg("per_second") is not None or (m.arg("at_once") or 1) > 1):
            out.append(Problem("RN0", "more than one call at a time, or a rate, comes with phase 5"))
        if m.word == "progress" and m.arg("per") == "call":
            out.append(Problem("RN0", "a call's own progress needs the tool to report it (R25a); "
                                      "it comes with phase 5"))
    return tuple(out)


# ── a unit's outcome ────────────────────────────────────────────────────────

def _memo_key(kwargs: Mapping) -> str | None:
    """A call's arguments as one comparable text (D58), or None when one of
    them can't be compared (an object JSON can't describe): that call is
    always made."""
    from .messages import jsonable
    out = {}
    for k, v in kwargs.items():
        j = jsonable(v)
        if isinstance(j, dict) and set(j) == {"kind"}:            # opaque: never reused
            return None
        out[k] = [type(v).__name__, j]
    try:
        return json.dumps(out, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return None


def _takes_int(t: Any) -> bool:
    """Whether a parameter declared *t* takes an int: ``int`` or ``int |
    None`` (``bool`` is never a number, D68)."""
    if t is int:
        return True
    args = typing.get_args(t)
    return bool(args) and type(None) in args and [a for a in args if a is not type(None)] == [int]


def _as_int(param: str, value: Any, cell: CellId) -> tuple[Any, CellState | None]:
    """D68: a whole float given to an int parameter (``3.0``, pandas'
    spelling of an integer in a column with a gap) is the int ``3``; a float
    with a fraction fails its cell, never rounded; anything else is passed
    as it is."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (float, np.floating)):
        return value, None
    if float(value).is_integer():
        return int(value), None
    return None, CellState("failed", f"{param} takes an int, and {value!r} is not a whole number "
                                     f"(a value is never rounded): accept float, or convert it first "
                                     f"(D68)", came_from=(cell,))


@dataclass(frozen=True)
class _Outcome:
    value: Any = None
    state: CellState | None = None          # None: known


_PENDING = CellState("pending", "cancelled")
_NOTHING = object()


class _StepFails(Exception):
    """The step can't run on this data: one problem, named."""

    def __init__(self, problem: Problem) -> None:
        super().__init__(str(problem))
        self.problem = problem


class _Runner:
    def __init__(self, e, inputs, step, pl, planner, resources, on_event, cancel, table_id,
                 previous=None, memo=None):
        self.previous = previous
        self.memo_in, self.memo_out = dict(memo or {}), {}
        self.fold = getattr(planner, "fold", None)   # D73: (initial, acc's name), or None
        self.e, self.inputs, self.step, self.plan, self.p = e, inputs, step, pl, planner
        self.resources, self.on_event, self.cancel, self.table_id = resources, on_event, cancel, table_id
        self.calls_kind = planner.calls
        self.warnings: list[str] = list(pl.warnings)
        out = {m.word: m for m in e.of_class("output")}
        self.place = out["place"].arg("where") if "place" in out else (
            "row" if self.calls_kind == "each_row" else "new_row")
        self.into = out["unnest"].arg("into") if "unnest" in out else None
        self.keep_if = "keep_if" in out
        self.keep_input = "keep_input" in out
        self.rename = out["rename"].arg("to") if "rename" in out else None
        self.fail = {(m.arg("per") or "call"): m for m in e.of_class("run") if m.word == "on_failure"}
        self.stop_after = next((m.arg("stop_after") for m in e.of_class("run")
                                if m.word == "on_failure" and m.arg("stop_after") is not None), None)
        self.retries = next((m.arg("retry") for m in e.of_class("run")
                             if m.word == "on_failure" and m.arg("retry") is not None), 0)
        limits = {(m.arg("per") or "call"): (m.arg("seconds") if m.arg("seconds") is not None
                                             else m.arg("minutes") * 60)
                  for m in e.of_class("run") if m.word == "time_limit"}
        self.call_limit, self.step_limit = limits.get("call"), limits.get("step")
        self.deadline: float | None = None          # the step's, from its first call (D83)
        self.worker = None                          # a limited call's process, made at its first call
        self.default = next(((True, m.arg("default")) for m in e.of_class("run")
                             if m.word == "on_failure" and any(k == "default" for k, _ in m.args)),
                            (False, None))
        self.converts = {m.arg("param"): m.arg("to") for m in e.of_class("input") if m.word == "convert"}
        # D68: the parameters declared int (or int | None), never bool: a whole float arrives as an int
        self.whole = {p.name for p in e.tool.parameters if _takes_int(p.type)}
        self.groupings: dict[str, tuple[dict, list]] = {}
        self.group_shown: dict[str, list] = {}
        self._taken: dict[tuple, list[int]] = {}
        self.lookups = {m.arg("param"): m for m in e.of_class("input") if m.word == "lookup"}
        self.spread = next(((m.arg("param"), m.word) for m in e.of_class("input")
                            if m.word in ("as_keywords", "as_positions")), None)
        self.found: dict[str, dict[int, tuple[int, ...]]] = {p: {} for p in self.lookups}
        self._indexes: dict[str, dict] = {}

    # ── the rows the calls go over ──────────────────────────────────────────
    def ids(self, pick: Pick, table: Table) -> list[int]:
        """The row ids a pick takes, in order. A condition's undecided rows
        are dropped and said (TK9); a test that can't be made fails the step
        (TK8), naming the values."""
        from .rows import Condition, evaluate
        if not isinstance(pick.rows, Condition):
            return _row_ids(pick, table)
        key = (pick.step, id(pick.rows))
        if key not in self._taken:
            taken = evaluate(pick.rows, table, list(table.row_ids), pick.step, self.inputs)
            if taken.failed:
                r, why = taken.failed[0]
                raise _StepFails(Problem("TK8", f"{pick.step!r} row {table.row_number(r)}: {why}"))
            if taken.undecided:
                first = ", ".join(str(table.row_number(r)) for r in taken.undecided[:5])
                self.warnings.append(
                    f"TK9: {len(taken.undecided)} row{'s' if len(taken.undecided) != 1 else ''} of "
                    f"{pick.step!r} couldn't be decided (a gap) and {'were' if len(taken.undecided) != 1 else 'was'} "
                    f"dropped: row{'s' if len(taken.undecided) != 1 else ''} {first}")
            self._taken[key] = list(taken.kept)
        return self._taken[key]

    def source_rows(self) -> tuple[Table | None, list[int]]:
        if self.p.source is None:
            return None, []
        pick, _ = self.p.source
        table = self.inputs[pick.step]
        return table, self.ids(pick, table)

    def grouping(self, name: str, table: Table, rows: list[int], column: str
                 ) -> tuple[dict[int, int], list[list[int]]]:
        """Rows grouped by *column*'s value, groups in order of first
        appearance; a gap is a key like any other value. A key holding lists
        is read as written (nest.md §A.1): with ``"each"`` a row is in each
        of its items' groups; with no reading, refused (H2)."""
        if name not in self.groupings:
            read = getattr(self.p, "by_read", None) if name == "calls" else None
            of, groups, index, shown = {}, [], {}, []
            empty = 0
            for r in rows:
                v = table.value(CellId(table.id, r, table.column_id(column)))
                if isinstance(v, (list, tuple, dict, set)) and read is None:
                    raise _StepFails(Problem(
                        "NS6", f"the key {column!r} holds lists (row {table.row_number(r)}: {v!r}): "
                               f"grouped by each item, the exact list, or its items in any order?",
                        f'write one: key(wf[…][{column!r}], read="each" | "exact" | "set")'))
                keys = [(read_key(v, read), read_shown(v, read))] if read != "each" else \
                    [(_key(x), x) for x in (v if isinstance(v, (list, tuple)) else [])]
                if not keys:
                    empty += 1
                for k, s in keys:
                    if k not in index:
                        index[k] = len(groups)
                        groups.append([])
                        shown.append(s)
                    if r not in groups[index[k]]:
                        groups[index[k]].append(r)
                    of.setdefault(r, index[k])
            if empty:
                self.warnings.append(f"NS6: {empty} row{'s' if empty != 1 else ''} with no items "
                                     f"{'are' if empty != 1 else 'is'} in no group (read=\"each\")")
            self.groupings[name] = (of, groups)
            self.group_shown[name] = shown
        return self.groupings[name]

    # ── the units: one call each ────────────────────────────────────────────
    def units(self, table: Table | None, rows: list[int]) -> list[tuple[Any, list[int]]]:
        """Each call's unit: (its row id or group number, the source rows it covers)."""
        if self.calls_kind == "each_row":
            return [(r, [r]) for r in rows]
        if self.calls_kind == "each_group":
            by = self.e.of_class("calls")[0].arg("by")
            _, groups = self.grouping("calls", table, rows, by.columns)
            return [(g, members) for g, members in enumerate(groups)]
        return [(0, rows)]

    def go(self) -> Run:
        try:
            return self._go()
        except _StepFails as e:
            return Run(None, self.plan, (e.problem,), tuple(self.warnings))
        finally:
            if self.worker is not None:
                self.worker.end()

    def _go(self) -> Run:
        table, rows = self.source_rows()
        units = self.units(table, rows)
        outcomes: list[_Outcome] = []
        failures, calls, cancelled, reached = 0, 0, False, 0
        for i, (unit, members) in enumerate(units):
            if self.cancel.cancelled:
                cancelled, reached = True, i
                outcomes += [_Outcome(None, _PENDING)] * (len(units) - i)
                break
            if self.stop_after is not None and failures >= self.stop_after:
                outcomes.append(_Outcome(None, CellState(
                    "blocked", f"the step stopped after {failures} failed calls")))
                continue
            if self.deadline is not None and time.monotonic() >= self.deadline:
                outcomes.append(_Outcome(None, CellState(
                    "blocked", f"the step ran past its time limit, {self.step_limit:g} s (D83)")))
                continue
            started = time.perf_counter()
            kwargs, blocked = self.arguments(unit, members, table, rows)
            if blocked is not None:
                outcome = _Outcome(None, blocked)
            elif self.fold is not None:                # D73: row by row, carrying acc
                outcome, made = self.folded(kwargs)
                calls += made
            else:
                key = _memo_key(kwargs)
                if key is not None and key in self.memo_in:     # D58: the same arguments: reused
                    outcome = self.memo_in[key]
                else:
                    outcome = self.call(kwargs)
                    calls += 1
                if key is not None and outcome.state is None:    # only a clean outcome is kept
                    self.memo_out[key] = outcome
            if outcome.state is not None and outcome.state.state == "failed":
                failures += 1
            outcomes.append(outcome)
            if self.on_event is not None:
                self.on_event(Event("call", i + 1, len(units),
                                    outcome.state.state if outcome.state else "known",
                                    time.perf_counter() - started))
        if self.on_event is not None:
            self.on_event(Event("cancelled" if cancelled else "done",
                                reached if cancelled else len(units), len(units)))
        output, problems = self.land(table, rows, units, outcomes)
        return Run(output, self.plan, problems, tuple(self.warnings), cancelled, calls,
                   {**self.memo_in, **self.memo_out} if cancelled else self.memo_out)   # cancelled:
                                                     # what's done is kept, the rest called next time

    def folded(self, kwargs: dict) -> tuple["_Outcome", int]:
        """A fold's unit (D73): the tool called once per row, in order, its
        first parameter the value so far (``initial`` at the first row), the
        other arguments that row's; the last value is the unit's. Each call
        goes through ``call`` (retry, default, catch) and the memo (D58: the
        value so far is an argument, so an unchanged prefix isn't called
        again). A call that fails ends the unit, saying which row."""
        initial, acc_name = self.fold
        lists = {k: (list(v) if isinstance(v, (list, tuple)) or hasattr(v, "tolist") else None)
                 for k, v in kwargs.items()}
        nested = [k for k, v in lists.items() if v is not None]
        length = len(lists[nested[0]]) if nested else 0
        acc, made = initial, 0
        for i in range(length):
            row = {k: (lists[k][i] if k in nested else v) for k, v in kwargs.items()}
            args = {acc_name: acc, **row}
            key = _memo_key(args)
            if key is not None and key in self.memo_in:
                outcome = self.memo_in[key]
            else:
                outcome = self.call(args)
                made += 1
            if key is not None and outcome.state is None:
                self.memo_out[key] = outcome
            if outcome.state is not None and outcome.state.state != "known":
                why = outcome.state.reason
                return _Outcome(None, CellState(outcome.state.state, f"at row {i}: {why}")), made
            acc = outcome.value
        return _Outcome(acc, None), made

    def matching(self, step: str, src: Table) -> dict[int, int]:
        """Each row of the call's rows, the same row of *step* (relate)."""
        cache = self.__dict__.setdefault("_matching", {})
        if step not in cache:
            target = self.inputs[step]                 # one to one with its origin: walk both there
            origin = self.inputs[rows_of(step, self.inputs) or step]
            mine = _back_to(src, origin.id, self.inputs)
            theirs = {o: r for r, o in _back_to(target, origin.id, self.inputs).items()}
            cache[step] = {r: theirs[o] for r, o in mine.items() if o in theirs}
        return cache[step]

    # ── the arguments of one call ───────────────────────────────────────────
    def arguments(self, unit: Any, members: list[int], src: Table | None, rows: list[int]
                  ) -> tuple[dict, CellState | None]:
        kwargs = {}
        for a in self.p.args:
            if isinstance(a.source, Literal):
                kwargs[a.param] = a.source.value
                continue
            if isinstance(a.source, Resource):
                kwargs[a.param] = self.resources[a.source.name]
                continue
            pick: Pick = a.source
            table = self.inputs[pick.step]
            names = _names(pick, table)
            if a.param in self.lookups:               # another step's value, by key (§E)
                value, bad = self.looked_up(a.param, pick, table, names[0], members[0], src)
                if bad is not None:
                    return {}, bad
                kwargs[a.param] = value
                continue
            if a.nest is None:                        # its row's cell, as it is
                if fixed_cell(pick) and (self.p.source is None or self.p.source[0] != pick):
                    if not 0 <= pick.rows < len(table.row_ids):   # one fixed cell, every call (R17)
                        return {}, CellState("failed", f"{a.param}: {pick.step!r} has no row {pick.rows}")
                    cell = table.cell(pick.rows, names[0])
                elif pick.step in self.p.matched:     # the call's rows, one to one (R17, a)
                    there = self.matching(pick.step, src).get(members[0])
                    if there is None:
                        return {}, CellState("failed", f"{a.param}: {pick.step!r} has no row matching "
                                                       f"this one")
                    cell = CellId(table.id, there, table.column_id(names[0]))
                else:
                    cell = table.cell(table.row_number(members[0]), names[0])
                state = table.state(cell)
                if state.state in ("failed", "blocked", "pending", "invalid"):
                    # worded as a step's reasons are, the input first (cleanup.md X17)
                    how = "failed" if state.state == "failed" else f"is {state.state}"
                    return {}, CellState("blocked", f"input {pick.step!r} {how} ({a.param})",
                                         came_from=(cell,))
                value = table.value(cell)
                if is_gap(value) and state.state == "absent":
                    p = self.e.tool.parameter(a.param)
                    if p is not None and p.type is not None and type(None) not in typing.get_args(p.type):
                        return {}, CellState("failed", f"a gap into {a.param}, which isn't Optional "
                                                       f"(R12)", came_from=(cell,))
                    value = None
                value, bad = self.converted(a.param, value, cell)
                if bad is not None:
                    return {}, bad
                kwargs[a.param] = value
                continue
            over = a.nest.arg("over", "all")
            covered = self.nested_rows(over, unit, members, src, rows, pick, table)
            cells = [table.cell(table.row_number(r), n) for r in covered for n in names]
            for c in cells:
                st = table.state(c)
                if st.state in ("failed", "blocked", "pending", "invalid"):
                    return {}, CellState("blocked", f"a cell nested into {a.param} is {st.state}",
                                         came_from=(c,))
            form = a.nest.arg("form", "list")
            if form == "table":
                kwargs[a.param] = table.data.loc[covered, list(names)].reset_index(drop=True)
                continue
            values = []
            for c in cells:
                v = table.value(c)
                v = None if is_gap(v) else v               # a tool sees None for a gap (NS10)
                if form == "array":                       # D74: an array of the values, not handles
                    from .stored import loaded
                    v = loaded(v)
                v, bad = self.converted(a.param, v, c)
                if bad is not None:
                    return {}, bad
                values.append(v)
            kwargs[a.param] = np.array(values) if form == "array" else values
        return kwargs, None

    def looked_up(self, param: str, pick: Pick, there: Table, column: str, r: int, here: Table
                  ) -> tuple[Any, CellState | None]:
        """JN18–JN21: this row's key found in the other step: one match, its
        cell; none, absent (a gap's rule, R12); several, nested into a list
        the parameter takes, else the row fails, naming the key."""
        on = self.lookups[param].arg("on")
        pairs = {on: on} if isinstance(on, str) else dict(on)
        if param not in self._indexes:
            index: dict[tuple, list[int]] = {}
            for x in self.ids(pick, there):
                k = _match_key([there.value(CellId(there.id, x, there.column_id(t)))
                                for t in pairs.values()])
                if k is not None:
                    index.setdefault(k, []).append(x)
            self._indexes[param] = index
        mine = [here.value(CellId(here.id, r, here.column_id(m))) for m in pairs]
        k = _match_key(mine)
        matches = tuple(self._indexes[param].get(k, ())) if k is not None else ()
        self.found[param][r] = matches
        p = self.e.tool.parameter(param)
        takes_list = p is not None and (typing.get_origin(p.type) or p.type) is list
        cells = [CellId(there.id, x, there.column_id(column)) for x in matches]
        for c in cells:
            st = there.state(c)
            if st.state in ("failed", "blocked", "pending", "invalid"):
                return None, CellState("blocked", f"the value looked up for {param} is {st.state}",
                                       came_from=(c,))
        values = [None if is_gap(there.value(c)) else there.value(c) for c in cells]
        shown = mine[0] if len(mine) == 1 else tuple(mine)
        if takes_list:
            return values, None                       # every match, nested in order (JN20)
        if len(values) > 1:
            return None, CellState("failed", f"the key {shown!r} matches {len(values)} rows of "
                                             f"{pick.step!r}, and {param} takes one value (JN20)",
                                   came_from=cells)
        if not values:
            if p is not None and p.type is not None and type(None) not in typing.get_args(p.type):
                return None, CellState("failed", f"the key {shown!r} matches no row of {pick.step!r}, "
                                                 f"and {param} isn't Optional (JN19)")
            return None, None
        return values[0], None

    def nested_rows(self, over, unit, members, src, rows, pick, table) -> list[int]:
        if over == "all":
            return self.ids(pick, table)
        if over == "group":                           # this call's group
            return members
        if isinstance(over, Group):                   # this row's group, by its key
            of, groups = self.grouping(f"by:{over.by.columns}", src, rows, over.by.columns)
            return groups[of[members[0]]]
        order = rows                                  # a window, in the current order
        if over.by is not None:                       # … inside this row's group
            of, groups = self.grouping(f"by:{over.by.columns}", src, rows, over.by.columns)
            order = groups[of[members[0]]]
        at = order.index(members[0])
        start = 0 if over.n is None else max(0, at - over.n)  # window(): from the first row
        return order[start:at + 1]

    def converted(self, param: str, value: Any, cell: CellId) -> tuple[Any, CellState | None]:
        to = self.converts.get(param)
        if to is None and param in self.whole:        # D68: a value as it is, not as pandas stored it
            return _as_int(param, value, cell)
        if to is None or value is None:               # a missing value stays missing (CV13)
            return value, None
        out, error = convert(value, to)
        if error is not None:
            return None, CellState("blocked", f"convert {param} to {to.__name__}: {error} (CV14)",
                                   came_from=(cell,))
        return out, None

    # ── one call ────────────────────────────────────────────────────────────
    def call(self, kwargs: dict) -> _Outcome:
        fn = self.e.tool.fn
        if self.e.tool.resource is not None:                         # a resource's method (M3)
            fn = functools.partial(fn, self.resources[self.e.tool.resource])
        error = None
        from .stored import loaded
        kwargs = {k: for_tool(loaded(v)) for k, v in kwargs.items()}   # NS10: a tool sees None; D74: a big cell read now
        positions: tuple = ()
        how = ""                                                    # D19: how a spread bound it
        if self.spread is not None:                                 # f(**cell) or f(*cell)
            param, word = self.spread
            cell = kwargs.pop(param)
            if word == "as_keywords":
                if not (isinstance(cell, dict) and all(isinstance(k, str) for k in cell)):
                    return _Outcome(None, CellState("failed", f"{param} spreads into keywords, and its "
                                                              f"cell is {type(cell).__name__}, not a dict "
                                                              f"of names"))
                twice = sorted(set(cell) & set(kwargs))
                if twice:
                    return _Outcome(None, CellState("failed", f"{twice[0]!r} is bound, and {param}'s "
                                                              f"cell gives it too"))
                kwargs = {**kwargs, **cell}
                how = f" ({param}'s cell spread into keywords: {', '.join(cell) or 'none'})"
            else:
                if not isinstance(cell, (list, tuple)):
                    return _Outcome(None, CellState("failed", f"{param} spreads into positions, and "
                                                              f"its cell is {type(cell).__name__}, not "
                                                              f"a list or tuple"))
                positions = tuple(cell)
                how = (f" ({param}'s cell spread into {len(positions)} "
                       f"position{'s' if len(positions) != 1 else ''})")
        for _attempt in range(1 + (self.retries or 0)):
            if self.call_limit is None and self.step_limit is None:
                try:
                    value = fn(*positions, **kwargs)
                except Exception as exc:                  # a failed call is a cell's state
                    error = f"{type(exc).__name__}: {exc}{how}"
                    continue
            else:
                value, error, again = self.limited(fn, positions, kwargs, how)
                if error is not None:
                    if again:
                        continue
                    break
            ret = self.e.tool.returns
            if ret is not None and not fits(value, ret):
                error = (f"{self.e.tool.name} returned {value!r}, which isn't "
                         f"{getattr(ret, '__name__', ret)} as it declares")
                break
            return _Outcome(value, None)
        has_default, default = self.default
        if has_default:
            return _Outcome(default, CellState("known", f"the default, after: {error}"))
        return _Outcome(None, CellState("failed", error))

    def limited(self, fn, positions: tuple, kwargs: dict, how: str) -> tuple[Any, str | None, bool]:
        """A call with a time limit, made in its own process (D83): its
        value, or why it failed and whether a retry may try again (a call
        that overran or raised may; one that can't be sent there can't)."""
        from .limited import CantSend, Overran, Raised, Worker
        if self.step_limit is not None and self.deadline is None:
            self.deadline = time.monotonic() + self.step_limit
        left = None if self.deadline is None else max(0.0, self.deadline - time.monotonic())
        seconds = min(x for x in (self.call_limit, left) if x is not None)
        by_step = self.call_limit is None or (left is not None and left < self.call_limit)
        if self.worker is None:
            self.worker = Worker()
        try:
            return self.worker.call(fn, positions, kwargs, seconds), None, False
        except Overran:
            if by_step:
                return None, (f"TimeoutError: the step ran past its time limit, "
                              f"{self.step_limit:g} s, during this call; it was stopped (D83)"), False
            return None, (f"TimeoutError: the call ran past its time limit, {self.call_limit:g} s; "
                          f"it was stopped (D83)"), True
        except Raised as exc:
            return None, f"{exc.kind}: {exc.message}{how}", True
        except CantSend as exc:
            return None, (f"with a time limit, a call runs in its own process, and it couldn't "
                          f"go there and back: {exc} (D83)"), False

    # ── where the outputs land ──────────────────────────────────────────────
    def land(self, src: Table | None, rows: list[int], units: list, outcomes: list[_Outcome]
             ) -> tuple[Table, tuple[Problem, ...]]:
        out_rows: list[dict] = []          # per output row: column → (value, state or None)
        row_of: dict[int, int] = {}        # output row → source row
        group_of: dict[int, int] = {}      # output row → the call's group
        keys: list[tuple] = []             # output row → where it came from (its row key)
        beside = self.beside(src)

        def kept(r: int) -> dict:
            return {name: ("__kept__", r) for name in beside_input}

        if self.into == "table":
            return self.land_table(outcomes[0] if outcomes else _Outcome(None, _PENDING))
        beside_input = (list(src.names) if src is not None and (self.keep_input or self.keep_if)
                        else [])

        if self.keep_if:
            for (unit, members), o in zip(units, outcomes):
                r = members[0]
                if o.state is None:
                    if o.value is True:
                        row = kept(r)
                    elif o.value is False:
                        continue
                    elif o.value is None and type(None) in typing.get_args(self.e.tool.returns):
                        self.warnings.append(f"row {src.row_number(r)}: the test said neither yes "
                                             f"nor no (None): dropped (TK12)")
                        continue
                    else:
                        row = {**kept(r), "__state__": CellState(
                            "failed", f"the test returned {o.value!r}, not yes or no (TK12)")}
                else:
                    row = {**kept(r), "__state__": o.state}
                row_of[len(out_rows)] = r
                keys.append(("row", r))
                out_rows.append(row)
            return self.finish(src, rows, out_rows, row_of, group_of, beside, [], beside_input, keys)

        raw = [c.name for c in self.p.raw]
        if self.place == "group_rows":
            # a group's value beside each of its rows, in the input's row order:
            # the same output as each row nested over its group (R20)
            of = {r: (unit, o) for (unit, members), o in zip(units, outcomes) for r in members}
            units = [(of[r][0], [r]) for r in rows]
            outcomes = [of[r][1] for r in rows]
        for (unit, members), o in zip(units, outcomes):
            pieces = self.pieces(o, raw)               # each output row this call makes
            if self.place == "group_rows":
                targets = members
            elif self.calls_kind == "each_row":
                targets = [members[0]]
            else:
                targets = [None]
            for target in targets:
                for k, piece in enumerate(pieces):
                    row = dict(piece)
                    item = row.pop("__item__", k)
                    keys.append(self.row_key(target, unit, members, item, len(pieces)))
                    if target is not None:
                        row.update(kept(target) if self.keep_input else {})
                        row_of[len(out_rows)] = target
                    if self.calls_kind == "each_group":
                        group_of[len(out_rows)] = unit
                        if self.place == "new_row":
                            by = self.e.of_class("calls")[0].arg("by").columns
                            row[("__key__", by)] = members[0]
                            if getattr(self.p, "by_read", None) in ("each", "set"):
                                row["__keyshown__"] = self.group_shown["calls"][unit]
                    out_rows.append(row)
        return self.finish(src, rows, out_rows, row_of, group_of, beside, raw, beside_input, keys)

    def row_key(self, target, unit, members, item, pieces: int) -> tuple:
        """Where an output row came from: its input row, its group's key, or
        the one call; and, unnested into rows, its item (by key for a
        mapping, by place for a list)."""
        if target is not None:
            base: tuple = ("row", target)
        elif self.calls_kind == "each_group":
            by = self.e.of_class("calls")[0].arg("by").columns
            src = self.inputs[self.p.source[0].step]
            base = ("group", _key(src.value(CellId(src.id, members[0], src.column_id(by)))))
        else:
            base = ("once",)
        return base + ((item,) if self.into == "rows" else ())

    def land_table(self, o: _Outcome) -> tuple[Table, tuple[Problem, ...]]:
        """``unnest(into="table")`` (owner, 2026-11-30): one table returned is
        the step's, its names tidied and said; several (a list, or a dict:
        sheets) are each a cell, one row per table."""
        from .core_tools import assign_column_ids, assign_row_ids
        if o.state is not None and o.state.state != "known":
            frame, states, keys = pd.DataFrame({self.step: [None]}), {(0, self.step): o.state}, [("call",)]
        elif isinstance(o.value, pd.DataFrame):
            frame, said = tidy_frame(o.value)
            self.warnings.extend(said)
            states, keys = {}, [("table", i) for i in range(len(frame))]
        elif isinstance(o.value, (list, tuple, dict)) and o.value and all(
                isinstance(v, pd.DataFrame) for v in (o.value.values() if isinstance(o.value, dict) else o.value)):
            items = list(o.value.items()) if isinstance(o.value, dict) else list(enumerate(o.value))
            data = {self.step: pd.Series([v for _, v in items], dtype=object)}
            if isinstance(o.value, dict):
                data = {KEY: [str(k) for k, _ in items], **data}
            frame, states = pd.DataFrame(data), {}
            keys = [("table", str(k)) for k, _ in items]
            self.warnings.append(f"{len(items)} tables returned: each is a cell (owner, 2026-11-30)")
        else:
            frame = pd.DataFrame({self.step: [None]})
            got = type(o.value).__name__                 # never silent: the fix said (commitment 8)
            states = {(0, self.step): CellState("failed", f"{self.e.tool.name} returned {got}, not "
                                                          f"a table; if it gives one value, declare "
                                                          f"it: def {self.e.tool.name}(…) -> {got} (D59)")}
            keys = [("call",)]
        names = list(frame.columns)
        ids, next_row = assign_row_ids(keys, self.previous)
        column_ids, next_column = assign_column_ids(names, self.previous)
        frame = frame.copy()
        frame.index = pd.Index(ids, dtype="int64")
        written_from = []
        for a in self.p.args:
            if isinstance(a.source, Pick):
                t = self.inputs[a.source.step]
                written_from += [(t.id, t.column_id(c), "all") for c in _names(a.source, t)]
        lineage = Lineage(columns=MappingProxyType({c: tuple(written_from) for c in column_ids}),
                          all_rows=MappingProxyType({self.inputs[a.source.step].id:
                                                     tuple(self.ids(a.source, self.inputs[a.source.step]))
                                                     for a in self.p.args if isinstance(a.source, Pick)}),
                          keys=MappingProxyType(dict(zip(ids, keys))))
        out = Table(self.table_id, frame, column_ids, MappingProxyType({}), None, next_row,
                    next_column, 0, lineage)
        if states:
            out = out.with_states({CellId(out.id, ids[i], column_ids[names.index(n)]): s
                                   for (i, n), s in states.items()})
        return out, ()

    def beside(self, src: Table | None) -> list[str]:
        if self.calls_kind == "each_group" and self.place == "new_row":
            return [self.e.of_class("calls")[0].arg("by").columns]
        return list(src.names) if (src is not None and self.keep_input) else []

    def pieces(self, o: _Outcome, raw: list[str]) -> list[dict]:
        """The output rows one call's outcome makes, each a column → (value,
        state) for the written columns (before rename)."""
        if o.state is not None and o.state.state != "known":
            if self.into == "columns" and not self.plan.schema.columns_known:
                return [{"__state__": o.state}]
            return [{n: (None, o.state) for n in raw}]
        v, state = o.value, o.state
        if self.into is None:
            return [{raw[0]: (v, state)}]
        if self.into == "rows":
            return self.items(v, raw, state)
        return [self.fields(v, raw, state)]

    def items(self, v: Any, raw: list[str], state: CellState | None) -> list[dict]:
        name = raw[-1]
        record = _record_items(v)
        if record is not None:
            v = record
        if v is None or (hasattr(v, "__len__") and not isinstance(v, (str, bytes)) and len(v) == 0):
            return [{n: (None, None) for n in raw}]                      # kept, absent (V4)
        if isinstance(v, Mapping):
            return [{KEY: (k, state), name: (x, state), "__item__": ("key", _key(k))}
                    for k, x in v.items()]
        if isinstance(v, (set, frozenset)):
            return [{n: (None, CellState("failed", "a set has no order to make rows in: sort it "
                                                   "first (V5)")) for n in raw}]
        if isinstance(v, (list, tuple)):
            return [{name: (x, state)} for x in v]
        return [{name: (v, state)}]                                      # a unit passes (V6)

    def fields(self, v: Any, raw: list[str], state: CellState | None) -> dict:
        record = _record_items(v)
        if record is not None:
            return {n: (record.get(n), state) for n in raw} if raw else {
                k: (x, state) for k, x in record.items()}
        if isinstance(v, Mapping):
            return {str(k): (x, state) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return {f"var{i}": (x, state) for i, x in enumerate(v)}
        return {"__state__": CellState("failed", f"{v!r} has no fields to make columns of (U4)")}

    # ── the output table ────────────────────────────────────────────────────
    def finish(self, src, rows, out_rows, row_of, group_of, beside, raw, beside_input, keys):
        schema = self.plan.schema
        if schema.columns_known:
            names = list(schema.names)
            final_written = names[len(beside):]
            written_map = dict(zip(raw, final_written))
        else:                                          # a dict's keys: known by running
            taken, written_map = set(beside), {}
            for k in [k for k in dict.fromkeys(
                    k for r in out_rows for k, v in r.items()
                    if isinstance(k, str) and not k.startswith("__") and not _is_kept(v))]:
                to = self.rename.get(k, k) if isinstance(self.rename, dict) else k
                name, n = to, 1
                while name in taken:
                    name, n = f"{to}_{n}", n + 1
                if name != to:
                    self.warnings.append(f"R26: the output {to!r} is named {name!r}")
                taken.add(name)
                written_map[k] = name
            names = list(beside) + list(written_map.values())
        n = len(out_rows)
        columns: dict[str, list] = {c: [None] * n for c in names}
        states: dict[CellId, CellState] = {}
        sources: dict[str, list] = {}                 # a kept column: its source rows
        for i, row in enumerate(out_rows):
            row_state = row.get("__state__")
            for k, v in row.items():
                if k == "__state__":
                    continue
                if isinstance(k, tuple) and k[0] == "__key__":
                    sources.setdefault(k[1], [None] * n)[i] = v
                    continue
                if _is_kept(v):
                    sources.setdefault(k, [None] * n)[i] = v[1]
                    continue
                name = written_map.get(k)
                if name is None:
                    continue
                value, st = v
                if value is GAP:                    # core's marker returned: an absent cell, never shown
                    value, st = None, st if st is not None else ABSENT
                columns[name][i] = value
                if st is not None:
                    states[(i, name)] = st
                elif value is None and not self.placeholder(row, raw):
                    states[(i, name)] = CellState("known")          # a None returned: known
            if row_state is not None:
                for name in names:
                    states[(i, name)] = row_state
        ids, next_row = self.row_ids(keys)
        column_ids, next_column = self.column_ids(names)
        shown = [r.get("__keyshown__", _NOTHING) for r in out_rows]
        data = pd.DataFrame(index=pd.RangeIndex(n))
        for name in names:
            if name in sources and src is not None:
                data[name] = _kept_series(src, name if name in src.names else
                                          self.e.of_class("calls")[0].arg("by").columns,
                                          sources[name])
            else:
                data[name] = _series(columns[name])
        if out_rows and all(x is not _NOTHING for x in shown) and beside:
            data[beside[0]] = _series(shown)                # the key as read (nest.md §A.1)
        data.index = pd.Index(ids, dtype="int64")
        lineage = self.lineage(src, rows, names, beside, written_map,
                               {ids[i]: r for i, r in row_of.items()},
                               {ids[i]: g for i, g in group_of.items()}, column_ids)
        lineage = replace_lineage(lineage, keys=MappingProxyType(dict(zip(ids, keys))))
        out = Table(self.table_id, data, column_ids, MappingProxyType({}), None,
                    next_row, next_column, 0, lineage)
        out = out.with_states({CellId(out.id, ids[i], column_ids[names.index(name)]): st
                               for (i, name), st in states.items()})
        differs = conforms(schema, out.frame())
        problems = tuple(Problem("PL1", f"the run differs from its plan: {d}") for d in differs)
        return out, problems

    def row_ids(self, keys: list[tuple]) -> tuple[list[int], int]:
        """Each output row's id: the previous output's for the same row key,
        else a new one; never two rows one id."""
        prev = self.previous
        known = ({k: r for r, k in prev.lineage.keys.items()}
                 if prev is not None and prev.lineage is not None else {})
        next_row = prev.next_row if prev is not None else 0
        ids, used = [], set()
        for k in keys:
            rid = known.get(k)
            if rid is None or rid in used:
                rid, next_row = next_row, next_row + 1
            used.add(rid)
            ids.append(rid)
        return ids, max([next_row, *[i + 1 for i in ids]])

    def column_ids(self, names: list[str]) -> tuple[tuple[int, ...], int]:
        prev = self.previous
        next_column = prev.next_column if prev is not None else 0
        out = []
        for name in names:
            if prev is not None and name in prev.names:
                out.append(prev.column_id(name))
            else:
                out.append(next_column)
                next_column += 1
        return tuple(out), next_column

    def placeholder(self, row: dict, raw: list[str]) -> bool:
        return self.into == "rows" and all(row.get(n, (1, 1)) == (None, None) for n in raw)

    def lineage(self, src, rows, names, beside, written_map, row_of, group_of,
                column_ids) -> Lineage:
        columns: dict[int, tuple] = {}
        all_rows: dict[str, tuple[int, ...]] = {}
        groups, group_rows = {}, {}
        if self.calls_kind == "each_group":
            groups["calls"] = MappingProxyType(dict(group_of))
            group_rows["calls"] = tuple(tuple(g) for g in self.groupings["calls"][1])
        written_from = []
        lookups = {}
        for a in self.p.args:
            if not isinstance(a.source, Pick):
                continue
            table = self.inputs[a.source.step]
            all_rows[table.id] = tuple(self.ids(a.source, table))
            over = a.nest.arg("over", "all") if a.nest is not None else None
            if a.param in self.lookups:
                found = self.found[a.param]
                lookups[a.param] = MappingProxyType({o: found.get(r, ()) for o, r in row_of.items()})
                scope = ("lookup", a.param)
            elif over is None and fixed_cell(a.source) and (self.p.source is None
                                                             or self.p.source[0] != a.source):
                there = (table.row_ids[a.source.rows],) if 0 <= a.source.rows < len(table.row_ids) else ()
                lookups[a.param] = MappingProxyType({o: there for o in row_of})   # one cell, every row
                scope = ("lookup", a.param)
            elif over is None and a.source.step in self.p.matched and src is not None:
                matching = self.matching(a.source.step, src)                  # the same row there
                lookups[a.param] = MappingProxyType({o: (matching[r],) if r in matching else ()
                                                     for o, r in row_of.items()})
                scope = ("lookup", a.param)
            elif over is None:
                scope = "row"
            elif over == "all":
                scope = "all"
            elif over == "group":
                scope = ("group", "calls")
            elif isinstance(over, Group):
                name = f"by:{over.by.columns}"
                of, gs = self.grouping(name, src, rows, over.by.columns)   # also with no rows
                groups[name] = MappingProxyType({o: of[r] for o, r in row_of.items()})
                group_rows[name] = tuple(tuple(g) for g in gs)
                scope = ("group", name)
            else:
                gname = None
                if over.by is not None:
                    gname = f"by:{over.by.columns}"
                    of, gs = self.grouping(gname, src, rows, over.by.columns)
                    groups[gname] = MappingProxyType({o: of[r] for o, r in row_of.items()})
                    group_rows[gname] = tuple(tuple(g) for g in gs)
                scope = ("window", over.n, gname)
            for c in _names(a.source, table):
                written_from.append((table.id, table.column_id(c), scope))
        for i, name in enumerate(names):
            if name in beside or (self.keep_if and src is not None and name in src.names):
                if src is None:
                    continue
                col = name if name in src.names else None
                if self.calls_kind == "each_group" and self.place == "new_row" and i == 0:
                    by = self.e.of_class("calls")[0].arg("by").columns
                    columns[column_ids[i]] = ((src.id, src.column_id(by), ("group", "calls")),)
                elif col is not None:
                    columns[column_ids[i]] = ((src.id, src.column_id(col), "row"),)
            else:
                columns[column_ids[i]] = tuple(written_from)
        return Lineage(MappingProxyType(columns), MappingProxyType(dict(row_of)),
                       MappingProxyType(groups), MappingProxyType(group_rows),
                       MappingProxyType(all_rows), rows_of=src.id if src is not None else None,
                       lookups=MappingProxyType(lookups))


# ── convert: convert.md's defaults ──────────────────────────────────────────

_TRUE, _FALSE = {"true", "yes", "1"}, {"false", "no", "0"}


def convert(value: Any, to: type) -> tuple[Any, str | None]:
    """*value* converted to *to* by convert.md's defaults (CV2–CV12), or why
    it can't be."""
    if type(value) is to:
        return value, None
    try:
        if to is float:
            if isinstance(value, bool):
                return float(value), None
            if isinstance(value, int):
                f = float(value)
                return (f, None) if int(f) == value else (None, f"{value} has no exact float (CV7)")
            if isinstance(value, str):
                return float(value.strip()), None
        if to is int:
            if isinstance(value, bool):
                return int(value), None                                   # CV11
            if isinstance(value, str):
                value = float(value.strip()) if not value.strip().lstrip("-").isdigit() \
                    else int(value.strip())
                if isinstance(value, int):
                    return value, None
            if isinstance(value, float):
                if math.isfinite(value) and value.is_integer():
                    return int(value), None
                return None, f"{value} isn't a whole number (CV5)"
        if to is bool:
            if isinstance(value, str) and value.strip().lower() in _TRUE | _FALSE:
                return value.strip().lower() in _TRUE, None
            if isinstance(value, int) and value in (0, 1):
                return bool(value), None                                  # CV10
            return None, f"{value!r} isn't yes or no (CV9, CV10)"
        if to is str:
            if isinstance(value, (list, dict, tuple)):
                return json.dumps(value), None                            # CV12: JSON
            return str(value), None
    except (ValueError, OverflowError) as e:
        return None, f"{value!r}: {e} (CV3)"
    return None, f"{type(value).__name__} doesn't convert to {to.__name__}"


# ── helpers ─────────────────────────────────────────────────────────────────

def _row_ids(pick: Pick, table: Table) -> list[int]:
    ids = list(table.row_ids)
    rows = pick.rows
    if rows is None:
        return ids
    if isinstance(rows, int):
        return [ids[rows]]
    if isinstance(rows, tuple):
        return [ids[r] for r in rows]
    return ids[rows]


def _names(pick: Pick, table: Table) -> tuple[str, ...]:
    if pick.columns is None:
        return table.names
    return (pick.columns,) if isinstance(pick.columns, str) else pick.columns


def tidy_frame(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """A table's names made tidy (tidy.md C1–C3): text; a number or nothing
    named var<n>; a leading # dropped; a duplicate suffixed; each said."""
    said, out, seen = [], [], set()
    for i, n in enumerate(frame.columns):
        name = str(n) if not isinstance(n, tuple) else "_".join(str(x) for x in n if str(x))
        if name.lstrip("-").replace(".", "", 1).isdigit() or not name.strip():
            name = f"var{i}"
        if name.startswith("#"):
            name = name.lstrip("#") or f"var{i}"
        base, k = name, 1
        while name in seen:
            name, k = f"{base}_{k}", k + 1
        if name != (n if isinstance(n, str) else None):
            said.append(f"C1: column {n!r} is named {name!r}")
        seen.add(name)
        out.append(name)
    frame = frame.copy()
    frame.columns = out
    return frame.reset_index(drop=True), said


def _match_key(values: list) -> tuple | None:
    """A key to match by (a join's, a lookup's): None when any part is a gap
    (JN10: a missing key matches nothing); a number matches a number of the
    same value."""
    if any(is_gap(v) for v in values):
        return None
    return tuple(("number", float(v)) if isinstance(v, (int, float)) and not isinstance(v, bool)
                 else _key(v) for v in values)


def read_key(v: Any, read: str | None) -> Any:
    """A key as read (nest.md §A.1): the value, the exact list, or its items
    in any order."""
    if read == "set" and isinstance(v, (list, tuple, set, dict)):
        return ("set", tuple(sorted((repr(strict(x)) for x in (v.items() if isinstance(v, dict) else v)))))
    if read in ("exact", "set") and isinstance(v, (list, tuple, dict)):
        return ("exact", repr(strict(list(v.items()) if isinstance(v, dict) else list(v))))
    return _key(v)


def read_shown(v: Any, read: str | None) -> Any:
    """A group's key as shown: under "set", its items in order."""
    if read == "set" and isinstance(v, (list, tuple, set)):
        return sorted(v, key=lambda x: repr(strict(x)))
    return v


def _key(v: Any) -> Any:
    if is_gap(v):
        return ("gap",)
    try:
        hash(v)
        return ("v", strict(v))
    except TypeError:
        return ("v", repr(v))


def _is_kept(v: Any) -> bool:
    # a value travels as (value, state): its value may be a DataFrame or an array,
    # which compares element by element, so check it's the marker string first (X18)
    return isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], str) and v[0] == "__kept__"


def _record_items(v: Any) -> dict | None:
    import dataclasses
    if isinstance(v, tuple) and hasattr(type(v), "_fields"):
        return dict(zip(type(v)._fields, v))
    if dataclasses.is_dataclass(v) and not isinstance(v, type):
        return {f.name: getattr(v, f.name) for f in dataclasses.fields(v)}
    return None


def _kept_series(src: Table, name: str, ids: list) -> pd.Series:
    """A kept column: the source's values on those rows, its dtype kept."""
    present = [i for i in ids if i is not None]
    if len(present) == len(ids):
        return src.data.loc[ids, name].reset_index(drop=True)
    values = [None if i is None else src.data.at[i, name] for i in ids]
    return _series(values)


def _series(values: list) -> pd.Series:
    """A written column, typed by what it holds: ints stay ints with a gap
    (Int64), bools stay bools (boolean); a gap is None."""
    present = [v for v in values if v is not None]
    gaps = len(present) < len(values)
    try:
        if present and all(type(v) is bool for v in present):
            return pd.Series(values, dtype="boolean" if gaps else bool)
        if present and all(isinstance(v, int) and not isinstance(v, bool) for v in present):
            return pd.Series(values, dtype="Int64" if gaps else "int64")
        if present and all(type(v) is float for v in present):
            return pd.Series([np.nan if v is None else v for v in values], dtype="float64")
    except (OverflowError, TypeError, ValueError):
        pass
    return pd.Series(values, dtype=object)
