"""A kernel on the new core: steps in a workflow, results in a store, and
every state read off the two (model.md §8.1, the session model SM;
roadmap phase 3, foundation 1).

**Two things are kept, and nothing else:** the workflow (each step's data,
or its expression and the picks in it, held by identity) and a **store** of
results, each filed under its **run key**: a hash of the step's **spec id**
and the **data versions** of the inputs it read. The store is a part that
can be swapped (hook 6): anything with ``get``, ``put`` and ``latest``.

**Every state is derived when asked**, never kept as a flag:

| A step is | When |
|---|---|
| ``invalid`` | its expression has problems now (its plan, or a pick whose row is gone) |
| ``completed`` | the store holds a result for its run key now |
| ``failed`` | as ``completed``, and that result has failed cells |
| ``stale`` | no result for its run key now, but an earlier one; with the reason, the difference between the two keys |
| ``staged`` | no result at all |

A data step is ``completed``: its data is its result. An **empty step** (no
expression yet) is a 1×1 table holding ``"empty"``, its column named after
the step, ``staged``, and nothing can read it.

The **spec id** hashes the expression's canonical text with each pick's rows
held by **row id**, never row number, so an input sorted leaves the step's
spec as it was; with the tool's code and the spec ids of what it reads. A
**data version** hashes a table's values, names, row and column ids and
states: lineage names ids, so they are part of what a result was made from.
"""

from __future__ import annotations

import hashlib
import inspect
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Protocol

import pandas as pd

from .components import Expression, Group, Literal, Modifier, Pick, Tool, mod
from .conditions import Problem
from .plan import Plan, plan
from .run import Cancel, Event, run
from .table import Held, Table, hold, resolve
from .text import to_text
from .types import Schema, schema_of


# ── the store (hook 6) ──────────────────────────────────────────────────────

@dataclass(frozen=True)
class Record:
    """One result in the store: the step's output for one run key, and what
    the key was made of (so a stale step can say why)."""

    run_key: str
    step: str
    spec_id: str
    tool: str                                  # the tool's code, hashed
    inputs: tuple[tuple[str, str], ...]        # (step, data version) of each read
    output: Table
    warnings: tuple[str, ...] = ()
    problems: tuple[Problem, ...] = ()
    cancelled: bool = False


class Store(Protocol):
    """Where results are kept: anything with these three."""

    def get(self, run_key: str) -> Record | None: ...
    def put(self, record: Record) -> None: ...
    def latest(self, step: str) -> Record | None: ...
    def all(self) -> Iterable[Record]: ...              # every result kept, in the order put


class MemoryStore:
    """Results kept in memory, every one of them (how many to keep is K22's)."""

    def __init__(self) -> None:
        self._by_key: dict[str, Record] = {}
        self._by_step: dict[str, list[Record]] = {}

    def get(self, run_key: str) -> Record | None:
        r = self._by_key.get(run_key)
        return None if r is None or r.cancelled else r

    def put(self, record: Record) -> None:
        if not record.cancelled:
            self._by_key[record.run_key] = record
        self._by_step.setdefault(record.step, []).append(record)

    def latest(self, step: str) -> Record | None:
        found = self._by_step.get(step)
        return found[-1] if found else None

    def all(self) -> list[Record]:
        return [r for records in self._by_step.values() for r in records]


# ── steps ───────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class StepState:
    """What is true of a step now: its state, why (for stale), and what is
    said."""

    step: str
    state: str
    reason: str | None = None
    problems: tuple[Problem, ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass
class _Step:
    name: str
    table_id: str
    data: Table | None = None                  # a data step (or the empty step)
    expression: Expression | None = None       # with its picks as last resolved
    held: dict[tuple, Held] = field(default_factory=dict)
    empty: bool = False
    said: tuple[str, ...] = ()                 # what the resolver chose, opening a shorthand
    provisional: Any = None                    # the shorthand as written, opened before its
                                               # input's columns were known: opened again then
    waits_for: str | None = None               # not opened until this step has run (D17)
    source: str | None = None                  # a data step's values: "inline" (its text), a
                                               # file it was saved to, or None (only in memory: D16)


def _sha(*parts: Any) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(repr(p).encode())
        h.update(b"\x00")
    return h.hexdigest()


def data_version(table: Table) -> str:
    """A hash of a table's values, names, ids and states."""
    columns = [(name, [repr(v) for v in table.data[name].tolist()]) for name in table.names]
    states = sorted((c.row, c.column, s.state, s.reason) for c, s in table.states.items())
    return _sha(table.id, table.names, table.column_ids, table.row_ids, columns, states)


def tool_code(tool: Tool) -> str:
    """A hash of a tool's code: its source, or its bytecode when there is none."""
    fn = tool.fn
    if fn is None:
        return _sha("core", tool.name)
    try:
        return _sha(_without_decorators(inspect.getsource(fn)))     # its declaring isn't its code
    except (OSError, TypeError):
        code = getattr(fn, "__code__", None)
        return _sha(code.co_code, code.co_consts) if code is not None else _sha(repr(fn))


class Kernel:
    """One live workflow: its catalog of tools, its resources, its steps in
    order, and the store of their results."""

    def __init__(self, tools: Iterable[Tool | Callable] = (), resources: Mapping[str, Any] | None = None,
                 store: Store | None = None) -> None:
        self.tools: dict[str, Tool] = {}
        for t in tools:
            tool = t if isinstance(t, Tool) else Tool.of(t)
            self.tools[tool.name] = tool
        self.resources = dict(resources or {})
        self.store: Store = store if store is not None else MemoryStore()
        self._steps: dict[str, _Step] = {}
        self._next_table = 0
        self._plans: dict[str, Plan] = {}          # each step's plan, kept until the workflow changes
        self._hashes: dict[tuple, str] = {}        # a file's contents' hash, by (path, size, change time)

    # ── the workflow ────────────────────────────────────────────────────────
    @property
    def steps(self) -> tuple[str, ...]:
        return tuple(self._steps)

    def __setitem__(self, name: str, value: Any) -> None:
        """A step given: data (a DataFrame, a Table, one value), None (the
        empty step), an expression, or its canonical text. Data given to a
        data step that exists replaces its table, keeping its identity
        (identity.md §2). Runs nothing."""
        if not isinstance(name, str) or not name.isidentifier():
            raise ValueError(f"a step's name is a Python name, not {name!r}")
        self._changed(name)
        try:
            self._set(name, value)
        finally:
            self._changed(name)

    def _set(self, name: str, value: Any) -> None:
        from .surface import Computed, Packed, TableWritten, Written, open_, read
        if isinstance(value, str):                         # text: read as Python builds it (shorthand
            value = read(value, self.tools)                # or longhand: app-surface.md §8)
            from .components import reads_workflow
            if getattr(getattr(value, "tool", None), "run_at_declaration", False) \
                    and not reads_workflow(value):
                value = value.run()                        # D27: what Python does with the line
        if isinstance(value, Packed):
            raise ValueError(f"{value.written} packs an argument's cells: it goes in a tool's call, "
                             f"f[mod.map()](xs={value.written}), not as a step")
        if isinstance(value, (Written, TableWritten, Computed)):     # a shorthand: opened, its choices said
            schemas = {s: sc for s, sc in self._schemas_before(name).items()}
            opened = open_(value, schemas, name)
            if opened.expression is None and opened.waits_for is not None:
                step = self._steps.get(name) or _Step(name, self._table_id())
                step.data, step.empty, step.expression, step.held = None, False, None, {}
                step.provisional, step.waits_for, step.said = value, opened.waits_for, opened.said
                self._steps[name] = step
                return
            if opened.expression is None:
                raise ValueError("; ".join(str(p) for p in opened.problems))
            for helper, expression in opened.steps:      # a method as an argument: its own step,
                there = self._steps.get(helper)           # just before the step that reads it
                if there is not None and (there.expression is None or not there.expression.tool.core):
                    raise ValueError(f"a method given as an argument makes the step {helper!r}, and "
                                     f"{helper!r} is a step of yours: rename it, or write the method "
                                     f"as a step of its own")
                self[helper] = expression
                self._before(helper, name)
            provisional = value if opened.provisional else None      # opened again once known
            value = opened.expression
            said = opened.said
        else:
            said, provisional = (), None
        step = self._steps.get(name) or _Step(name, self._table_id())
        step.said = tuple(said)
        step.provisional, step.waits_for = provisional, None
        inline = _inline_data(value)
        if inline is not None:                           # load_table(data=…): a data step's own form
            value = inline
        if isinstance(value, Expression):
            step.data, step.empty, step.expression = None, False, value
            step.held = {}
            self._steps[name] = step
            self._hold(step)
            return
        step.expression, step.held = None, {}
        if value is None:
            step.data, step.empty = Table.of(pd.DataFrame({name: ["empty"]}), id=step.table_id), True
        elif isinstance(value, Table):
            step.data, step.empty, step.table_id = value, False, value.id
        else:
            frame = value if isinstance(value, pd.DataFrame) else pd.DataFrame({name: [value]})
            if step.data is not None and not step.empty:
                step.data = step.data.replace(frame)
            else:
                step.data = Table.of(frame, id=step.table_id)
            step.empty = False
        step.source = "inline" if step.data is not None and not step.empty and \
            inline_json(step.data.frame()) is not None else None
        self._steps[name] = step

    def edit(self, name: str, change: Callable[[Table], Table]) -> None:
        """A data step's table edited in place, by *change* (a Table's own
        edits keep every id they can: identity.md §2)."""
        step = self._data_step(name)
        out = change(step.data)
        if not isinstance(out, Table) or out.id != step.table_id:
            raise ValueError("an edit gives the step's table, edited (Table.insert_rows, "
                             "set_value, …)")
        step.data = out
        step.source = "inline" if inline_json(out.frame()) is not None else None   # edited: in step
        self._changed(name)

    def table(self, name: str) -> Table | None:
        """A step's table now: its data, or its current output (else its
        latest, stale; else None)."""
        step = self._step(name)
        if step.data is not None:
            return step.data
        record = self._current(name) or self.store.latest(name)
        return record.output if record is not None else None

    def expression(self, name: str) -> Expression | None:
        """A step's expression, its picks at their rows' numbers now."""
        step = self._step(name)
        if step.expression is None:
            return None
        resolved, _ = self._resolved(step)
        return resolved or step.expression

    def text(self, name: str) -> str | None:
        """The step's canonical text; a step waiting for its input (D17), what
        was written."""
        step = self._step(name)
        if step.waits_for is not None:
            from .surface import surface_text
            return surface_text(step.provisional)
        if step.data is not None and not step.empty:     # a data step: loading it (D0, D14)
            if step.source == "inline":
                return to_text(_load(data=inline_json(step.data.frame())))
            return None if step.source is None else to_text(_load(path=step.source))
        e = self.expression(name)
        return None if e is None else to_text(e)

    # ── states ──────────────────────────────────────────────────────────────
    def plan(self, name: str) -> Plan:
        """The step's plan. Planning a step plans the earlier ones it may read,
        so plans are kept until the workflow or its results change (else it
        grows exponentially with steps declared and not yet run)."""
        if name not in self._plans:
            self._plans[name] = self._plan(name)
        return self._plans[name]

    def _changed(self, step: str | None = None) -> None:
        """The workflow or its results changed at *step*: its plan and every
        later step's are worked out again (a plan reads only earlier steps);
        with no step, every plan."""
        if step is None or step not in self._steps:
            if step is None:
                self._plans = {}
            return
        names = list(self._steps)
        after = set(names[names.index(step):])
        self._plans = {n: p for n, p in self._plans.items() if n not in after}

    def _plan(self, name: str) -> Plan:
        step = self._step(name)
        if step.waits_for is not None:                   # opened once its input has run (D17)
            problems = self._reopen(step)
            if problems:
                return Plan(None, problems)
            if step.waits_for is not None:
                return Plan(None, (), (f"waits for {step.waits_for!r} to run: its columns aren't "
                                       f"known yet",))
        if step.expression is None:
            return Plan(schema_of(step.data.frame()))
        if step.provisional is not None:                 # bound before its input's columns were
            problems = self._reopen(step)                # known: opened again, now they may be
            if problems:
                return Plan(None, problems)
        e, problems = self._resolved(step)
        if problems:
            return Plan(None, problems)
        return plan(e, self._schemas(name), name)

    def state(self, name: str) -> StepState:
        step = self._step(name)
        if step.empty:
            return StepState(name, "staged", "an empty step: give it an expression")
        if step.data is not None:
            if step.source is None:                      # D16: only literals or resources start a workflow
                return StepState(name, "invalid", problems=(_in_memory(name),))
            return StepState(name, "completed")
        pl = self.plan(name)
        if step.waits_for is not None and not pl.problems:      # D17: staged until its input runs
            return StepState(name, "staged", pl.warnings[0] if pl.warnings else None)
        if not pl.valid:
            return StepState(name, "invalid", problems=pl.problems, warnings=pl.warnings)
        memory = [r for r in self._reads(step) if self._steps[r].data is not None
                  and not self._steps[r].empty and self._steps[r].source is None]
        if memory:
            return StepState(name, "invalid", problems=(Problem(
                "RW1", f"reads {memory[0]!r}, which holds a table only in memory: a workflow starts "
                       f"only from literals or resources", "save the session: k.save(folder) writes it "
                                                           "to a file the step then reads"),),
                warnings=pl.warnings)
        key = self._run_key(name)
        current = self.store.get(key) if key is not None else None
        if current is not None:
            failed = [s for s in current.output.states.values() if s.state == "failed"]
            reason = None
            if failed:                                  # the cells' errors, summarised (the app's M12)
                from collections import Counter
                why, _ = Counter(s.reason for s in failed).most_common(1)[0]
                cells = len(current.output) * len(current.output.names)
                reason = f"{len(failed)} of {cells} cell{'s' if cells != 1 else ''} failed: {why}"
            return StepState(name, "failed" if failed else "completed", reason,
                             warnings=current.warnings, problems=current.problems)
        latest = self.store.latest(name)
        if latest is None:
            return StepState(name, "staged", warnings=pl.warnings)
        return StepState(name, "stale", self._why_stale(name, latest), warnings=pl.warnings)

    # ── running ─────────────────────────────────────────────────────────────
    def run(self, name: str, *, on_event: Callable[[Event], None] | None = None,
            cancel: Cancel | None = None) -> StepState:
        """Make *name* current: first whatever it reads that isn't, then it,
        unless the store already holds its result (model.md §8.1)."""
        step = self._step(name)
        if step.data is not None:
            return self.state(name)
        for upstream in self._reads(step):
            if self.state(upstream).state in ("stale", "staged"):
                up = self.run(upstream)
                if up.state not in ("completed", "failed"):
                    return StepState(name, "stale", f"its input {upstream!r} is {up.state}")
        st = self.state(name)
        if st.state != "stale" and st.state != "staged":
            return st
        e, _ = self._resolved(step)
        inputs = {s: self.table(s) for s in self._reads(step)}
        # every earlier table, so a row condition can trace lineage through steps it
        # doesn't read (not in the run key: what it reads is)
        context = {s: self.table(s) for s in self._earlier(name)
                   if s not in inputs and not self._steps[s].empty and self.table(s) is not None}
        inputs = {**context, **inputs}
        previous = self.store.latest(name)
        result = run(e, inputs, name, resources=self.resources, on_event=on_event,
                     cancel=cancel, table_id=step.table_id,
                     previous=previous.output if previous is not None else None)
        if result.output is None:
            return StepState(name, "invalid", problems=result.problems, warnings=result.warnings)
        self.store.put(Record(self._run_key(name), name, self._spec_id(name),
                              tool_code(e.tool), self._input_versions(name), result.output,
                              result.warnings, result.problems, result.cancelled))
        self._changed(name)
        if result.cancelled:
            return StepState(name, "stale", "the last run was cancelled", warnings=result.warnings)
        return self.state(name)

    # ── saving ──────────────────────────────────────────────────────────────
    def save(self, path: Any) -> list[dict]:
        """This kernel into a folder (saving.py); the report of what couldn't
        be kept exactly. Runs nothing."""
        from .saving import save
        return save(self, path)

    @classmethod
    def load(cls, path: Any, tools: Iterable[Tool | Callable] = (),
             resources: Mapping[str, Any] | None = None) -> "Kernel":
        """The kernel saved in *path*, its tools from the catalog given; runs
        nothing, imports nothing, unpickles nothing."""
        from .saving import load
        return load(path, tools, resources)

    # ── inside ──────────────────────────────────────────────────────────────
    def _table_id(self) -> str:
        self._next_table += 1
        return f"t{self._next_table}"

    def _step(self, name: str) -> _Step:
        if name not in self._steps:
            raise KeyError(f"no step {name!r}: the steps are {', '.join(self._steps) or 'none'}")
        return self._steps[name]

    def _data_step(self, name: str) -> _Step:
        step = self._step(name)
        if step.data is None or step.empty:
            raise ValueError(f"{name!r} isn't a data step")
        return step

    def _reopen(self, step: _Step) -> tuple[Problem, ...]:
        """A step bound by name before its input had run (owner, 2026-12-01):
        its shorthand opened again on the schemas there are now; once its
        inputs' columns are known it is exact, and a missing column (R5) or a
        clash (R6) is a problem on the step."""
        from .surface import open_
        opened = open_(step.provisional, self._schemas(step.name), step.name)
        if opened.expression is None:
            return () if opened.waits_for is not None else opened.problems
        step.waits_for = None
        if not opened.provisional:
            step.provisional = None
        if opened.expression != step.expression:
            step.expression, step.held = opened.expression, {}
            self._hold(step)
        step.said = opened.said
        return ()

    def _before(self, first: str, then: str) -> None:
        """*first* moved just before *then*, when *then* is a step already."""
        names = list(self._steps)
        if then not in names or names.index(first) < names.index(then):
            return
        names.remove(first)
        names.insert(names.index(then), first)
        self._steps = {n: self._steps[n] for n in names}
        self._changed(first)

    def _earlier(self, name: str) -> list[str]:
        names = list(self._steps)
        return names[:names.index(name)]

    def _reads(self, step: _Step) -> list[str]:
        """The steps an expression reads, in workflow order: its picks', and
        those its row conditions trace rows to (``row["s"]``)."""
        from .rows import Condition, steps_of
        if step.expression is None and step.provisional is not None:     # waiting: what it was written on
            from .surface import _written_picks
            found = set(_written_picks(step.provisional))
            return [s for s in self._earlier(step.name) if s in found]
        found = {p.step for p in _picks(step.expression)}
        for p in _picks(step.expression):
            if isinstance(p.rows, Condition):
                found |= set(steps_of(p.rows))
        e = step.expression
        if e is not None and e.tool.core and e.tool.name == "take":     # copy: lineage made data
            lineage = e.binding("lineage")
            value = lineage.value if isinstance(lineage, Literal) else None
            found |= {value} if isinstance(value, str) else set(value or ())
        return [s for s in self._earlier(step.name) if s in found]

    def _schemas_before(self, name: str) -> dict[str, Schema]:
        """The schemas of the steps a new step *name* may read: every step
        before it (all of them, for a step not there yet)."""
        if name in self._steps:
            return self._schemas(name)
        return self._schemas_of(list(self._steps))

    def _schemas(self, name: str) -> dict[str, Schema]:
        """The schema of each earlier step that can be read: its data's, its
        current output's, or, not run yet, its plan's (model.md §8.1: an input
        is checked as what its expression will produce)."""
        return self._schemas_of(self._earlier(name))

    def _schemas_of(self, names: Iterable[str]) -> dict[str, Schema]:
        """Each step's schema: a table's (its data, or its current output),
        with the rows its lineage says it shares (R17, a); else its plan's."""
        from .run import schemas_of
        tables, planned_ = {}, {}
        for s in names:
            st = self._steps[s]
            if st.empty:
                continue                                   # nothing reads an empty step
            if st.data is not None:
                tables[s] = st.data
                continue
            current = self._current(s)
            if current is not None:
                tables[s] = current.output
            else:
                pl = self.plan(s)
                if pl.schema is not None:
                    planned_[s] = pl.schema
        from_tables = schemas_of(tables)
        return {s: from_tables[s] if s in from_tables else planned_[s]
                for s in names if s in from_tables or s in planned_}

    def _hold(self, step: _Step) -> None:
        """The expression's picks held by identity, in the tables there are now."""
        for where, pick in _pick_places(step.expression):
            table = self._table_of(pick.step, step.name)
            if table is not None:
                try:
                    step.held[where] = hold(pick, table)
                except (IndexError, KeyError):
                    pass                                    # refused when planned (C2)

    def _table_of(self, name: str, reader: str) -> Table | None:
        if name not in self._steps or name not in self._earlier(reader) or self._steps[name].empty:
            return None
        return self.table(name)

    def _resolved(self, step: _Step) -> tuple[Expression | None, tuple[Problem, ...]]:
        """The expression, each held pick found in its table as it is now."""
        e, problems, found = step.expression, [], {}
        for where, held in step.held.items():
            table = self._table_of(held.pick.step, step.name)
            if table is None:
                continue
            r = resolve(held, table)
            if r.problems:
                problems += r.problems
            else:
                found[where] = (r.pick, r.held)
        if problems:
            return None, tuple(problems)
        for where, (_, again) in found.items():
            step.held[where] = again
        # a pick not held yet (its step had no table when it was written): hold it now
        for where, pick in _pick_places(e):
            if where not in step.held:
                table = self._table_of(pick.step, step.name)
                if table is not None:
                    try:
                        step.held[where] = hold(pick, table)
                    except (IndexError, KeyError):
                        pass
        return _with_picks(e, {w: p for w, (p, _) in found.items()}), ()

    def _spec_id(self, name: str) -> str:
        step = self._step(name)
        if step.data is not None:
            # a data step's spec is its identity; its data is in the run key, as a
            # data version, so an edit says "input p's data changed"
            return _sha("data", step.table_id)
        held = sorted((w, h.row_ids, h.column_ids) for w, h in step.held.items())
        # the text with each held pick's rows by id, not number: a sort upstream
        # leaves the step's spec as it was
        spec_e = _with_picks(step.expression, {w: replace(h.pick, rows=None)
                                               for w, h in step.held.items()
                                               if h.row_ids is not None})
        upstream = [self._spec_id(s) for s in self._reads(step)]
        # the name too: a step's output column is named after it (two steps never share a result)
        return _sha("expression", name, to_text(spec_e), held, tool_code(step.expression.tool),
                    sorted((k, type(v).__qualname__) for k, v in self.resources.items()), upstream)

    def _input_versions(self, name: str) -> tuple[tuple[str, str], ...] | None:
        step = self._step(name)
        # a file read: its contents' hash, an input like a step's data (owner, 2026-12-01, D22)
        out = ([(f"file:{f}", h) for f, h in _files_read(step.expression, self._hashes)]
               if step.expression else [])
        for s in self._reads(step):
            st = self._steps[s]
            if st.data is not None:
                out.append((s, data_version(st.data)))
                continue
            current = self._current(s)
            if current is None:
                return None                                 # an input isn't current
            out.append((s, data_version(current.output)))
        return tuple(out)

    def _run_key(self, name: str) -> str | None:
        versions = self._input_versions(name)
        return None if versions is None else _sha(self._spec_id(name), versions)

    def _current(self, name: str) -> Record | None:
        step = self._steps[name]
        if step.expression is None:
            return None
        key = self._run_key(name)
        return self.store.get(key) if key is not None else None

    def _why_stale(self, name: str, latest: Record) -> str:
        step = self._step(name)
        if latest.cancelled:
            return "the last run was cancelled"
        if tool_code(step.expression.tool) != latest.tool:
            return "its tool changed"
        if self._spec_id(name) != latest.spec_id:
            reads = self._reads(step)
            changed = [s for s in reads if self._steps[s].expression is not None
                       and self.state(s).state != "completed"]
            return "the step changed" if not changed else f"input {changed[0]!r} changed"
        now = dict(self._input_versions(name) or ())
        was = dict(latest.inputs)
        for key in now:
            if key.startswith("file:") and now[key] != was.get(key):
                return f"the file {key[5:]!r} changed"
        for s in self._reads(step):
            if s not in now:
                return f"input {s!r} isn't current"
            if now.get(s) != was.get(s):
                return f"input {s!r}'s data changed"
        return "its inputs changed"


# ── picks inside an expression ──────────────────────────────────────────────

def _pick_places(e: Expression | None) -> list[tuple[tuple, Pick]]:
    """Each pick in *e*, with where it is: a binding, or a modifier's argument
    (or a scope's ``by``)."""
    if e is None:
        return []
    out = [(("binding", n), s) for n, s in e.bindings if isinstance(s, Pick)]
    for n, s in e.bindings:                     # a list of picks: append's tables=[…]
        if isinstance(s, Literal) and isinstance(s.value, (list, tuple)):
            out += [(("binding", n, i), v) for i, v in enumerate(s.value) if isinstance(v, Pick)]
    for i, m in enumerate(e.modifiers):
        for k, v in m.args:
            if isinstance(v, Pick):
                out.append((("modifier", i, k), v))
            elif isinstance(v, Group):
                out.append((("modifier", i, k, "by"), v.by))
    return out


def _picks(e: Expression | None) -> list[Pick]:
    return [p for _, p in _pick_places(e)]


def _with_picks(e: Expression, picks: Mapping[tuple, Pick]) -> Expression:
    """*e* with the picks at those places replaced."""
    if not picks:
        return e
    def rebound(n: str, s: Any) -> Any:
        if isinstance(s, Literal) and isinstance(s.value, (list, tuple)):
            items = [picks.get(("binding", n, i), v) for i, v in enumerate(s.value)]
            return Literal(type(s.value)(items))
        return picks.get(("binding", n), s)
    bindings = tuple((n, rebound(n, s)) for n, s in e.bindings)
    modifiers = []
    for i, m in enumerate(e.modifiers):
        args = []
        for k, v in m.args:
            if ("modifier", i, k) in picks:
                v = picks[("modifier", i, k)]
            elif ("modifier", i, k, "by") in picks:
                v = Group(picks[("modifier", i, k, "by")])
            args.append((k, v))
        modifiers.append(Modifier(m.cls, m.word, tuple(args)))
    return Expression(e.tool, tuple(modifiers), bindings)


def _files_read(e: Expression, hashes: dict | None = None) -> tuple:
    """The files ``core.load_table`` reads, each with its contents' hash: an
    input version in the run key, so a file whose contents change makes its
    step stale, and the spec stays as written (owner, 2026-12-01, D22)."""
    import glob
    if not (e.tool.core and e.tool.name == "load_table"):
        return ()
    path = e.binding("path")
    path = path.value if isinstance(path, Literal) else None
    if not isinstance(path, str):
        return ()
    import os
    out = []
    for f in sorted(glob.glob(path)) or [path]:
        try:
            st = os.stat(f)
        except OSError:
            out.append((f, "missing"))
            continue
        seen = (f, st.st_size, st.st_mtime_ns)            # hashed again only when touched
        if hashes is None or seen not in hashes:
            h = hashlib.sha256()
            with open(f, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            if hashes is None:
                out.append((f, h.hexdigest()))
                continue
            hashes[seen] = h.hexdigest()
        out.append((f, hashes[seen]))
    return tuple(out)


# ── data steps: loading a value, in the canonical form (owner, 2026-12-01) ──
INLINE_CELLS = 1000                     # D15: up to about 1,000 cells in the text


def inline_json(frame: pd.DataFrame) -> str | None:
    """*frame* as JSON text (``{"column": [values]}``) when it fits inline
    and JSON keeps it exactly (its columns, dtypes and values read back the
    same); else None."""
    import json
    import math
    if frame.size > INLINE_CELLS or not all(isinstance(c, str) for c in frame.columns):
        return None

    def plain(v: Any) -> Any:
        if hasattr(v, "item") and not isinstance(v, (list, dict, str)):
            v = v.item()
        if v is None or v is pd.NA or (isinstance(v, float) and math.isnan(v)):
            return None
        return v
    try:
        text = json.dumps({c: [plain(v) for v in frame[c].tolist()] for c in frame.columns},
                          allow_nan=False)
        back = pd.DataFrame(json.loads(text))
    except (TypeError, ValueError):
        return None
    mine = frame.reset_index(drop=True)
    if list(back.columns) != list(mine.columns) or not back.dtypes.equals(mine.dtypes) \
            or not back.equals(mine):
        return None
    return text


def _load(**binding: Any) -> Expression:
    from .components import core
    return core.load_table[mod.calls.once(), mod.output.unnest(into="table")](**binding)


def _inline_data(value: Any) -> pd.DataFrame | None:
    """``core.load_table[…](data='…')``: the value it writes, as a frame."""
    if not (isinstance(value, Expression) and value.tool.core and value.tool.name == "load_table"):
        return None
    data, path = value.binding("data"), value.binding("path")
    if path is not None or not isinstance(data, Literal) or not isinstance(data.value, str):
        return None
    import json
    return pd.DataFrame(json.loads(data.value))


def _in_memory(name: str) -> Problem:
    return Problem("RW1", f"{name!r} holds a table only in memory: a workflow starts only from "
                          f"literals or resources",
                   "save the session: k.save(folder) writes it to a file the step then reads")


def _without_decorators(source: str) -> str:
    """A function's source without its decorators: changing ``ui=`` or a
    panel (extras, never hashed) doesn't make its steps stale."""
    import ast
    import textwrap
    try:
        tree = ast.parse(textwrap.dedent(source))
    except SyntaxError:
        return source
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            node.decorator_list = []
    return ast.unparse(tree)
