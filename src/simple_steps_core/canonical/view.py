"""What a step's handle shows (step.md): ``w["f"].data``, what its
selection holds, and ``w["f"].state``, one view of what is known about it, read
off the workflow and its kernel each time it's asked, never kept.

Before a run, the state is the plan (columns and types from the tools, row
bounds, every cell ``pending`` when the rows are known in advance); after,
it is the output's cells; while stale, the last output's, and why. One
object whose knowledge sharpens (closure.md CL8), not a plan and a state."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from .table import CellId, Table
from .types import Column, Rows, schema_of


@dataclass(frozen=True)
class Call:
    """The call that made a cell: the tool, what it read (each input cell as
    ``step[row].column`` and its value), its outcome and why."""

    tool: str | None
    read: tuple[tuple[str, Any], ...]
    outcome: str
    why: str | None = None

    def __repr__(self) -> str:
        args = ", ".join(f"{c}={v!r}" for c, v in self.read)
        return f"{self.tool or '?'}({args}) → {self.outcome}" + (f": {self.why}" if self.why else "")


@dataclass(frozen=True)
class Cell:
    """One cell: its state, why, its sources (the input cells it was made
    from, each as ``step[row].column``); from ``f.data.cell``, its value (a
    marker when it has none to show), the call that made it, and its
    lineage: ``.came_from`` and ``.used_by``, by step (piece 8)."""

    state: str
    why: str | None
    sources: tuple[str, ...]
    value: Any = None
    call: Call | None = None
    _at: Any = field(default=None, compare=False, repr=False)     # (its data, row, column)

    @property
    def came_from(self) -> "Lineage":
        """The cells it was made from, in earlier steps: one ``Data`` per step."""
        data, row, column = self._lineage_at()
        return data._lineage(back=True, only=(row, column))

    @property
    def used_by(self) -> "Lineage":
        """The cells made from it, in later steps: one ``Data`` per step."""
        data, row, column = self._lineage_at()
        return data._lineage(back=False, only=(row, column))

    def _lineage_at(self) -> tuple:
        if self._at is None:
            raise ValueError("this cell's lineage is read from f.data.cell(row, column)")
        return self._at


class Lineage(dict):
    """``d.came_from`` / ``d.used_by``: for each step, the ``Data`` of the
    cells involved (its rows and columns that hold them), in workflow order;
    ``.cells``, the exact cells, each with the cells it maps to."""

    def __init__(self, parts: dict, cells: tuple, gone: int = 0) -> None:
        super().__init__(parts)
        self.cells, self.gone = cells, gone

    def __repr__(self) -> str:
        lines = [f"{s}: rows {list(d._step.rows)}, columns {list(d._step.columns)}"
                 for s, d in self.items()]
        if self.gone:
            lines.append(f"({self.gone} input cell{'s' if self.gone != 1 else ''} gone since)")
        return "\n".join(lines) or "none"


def selection(kernel: Any, pick: Any) -> tuple[Table | None, list[int], tuple[str, ...]]:
    """The cells a pick holds now in its step's table: the table (None before
    any output), its row ids in order, its column names."""
    from .rows import Condition, evaluate
    from .run import _names, _row_ids
    table = kernel._table(pick.step)
    if table is None:
        return None, [], ()
    if isinstance(pick.rows, Condition):
        inputs = {s: t for s in kernel._step_names if (t := kernel._table(s)) is not None}
        taken = evaluate(pick.rows, table, list(table.row_ids), pick.step, inputs)
        ids = list(taken.kept)
    else:
        ids = _row_ids(pick, table)
    return table, ids, tuple(_names(pick, table))


class Data:
    """``w["f"].data``: what a step made, for the handle's selection.
    ``.sheet`` what you see (values, a marker where a cell has none),
    ``.block`` the cells alone, ``.cell(row, column)`` one cell,
    ``.where(state=…)`` the rows holding cells in a state. Narrowed as the
    step narrows (``d[0:2]``, ``d["f"]``); read off the kernel each time."""

    def __init__(self, step: Any) -> None:
        self._step = step

    def _view(self) -> "State":
        return State(self._step.of._reader(), self._step)

    @property
    def sheet(self) -> pd.DataFrame:
        """Each cell its value, or its marker (markers.py): the output's (the
        last one, while stale); before any output, ``Pending`` cells when the
        rows are known in advance, else no rows. ``.attrs["columns"]``: each
        column's type and how sure."""
        from .markers import Pending, marker
        v = self._view()
        if v._has_output:
            t = v._table
            out = t.data.loc[v._ids, list(v._names)].reset_index(drop=True)
            for n in v._names:
                c = t.column_id(n)
                states = [t.state(CellId(t.id, r, c)) for r in v._ids]
                if any(st.state != "known" for st in states):
                    col = out[n].astype(object)
                    for i, st in enumerate(states):
                        if st.state != "known":
                            col.iloc[i] = marker(st.state, st.reason)
                    out[n] = col
        else:
            rows = v._planned_positions()
            names = [c.name for c in v.columns]
            out = pd.DataFrame({n: [Pending()] * len(rows or ()) for n in names}, dtype=object)
        out.attrs["columns"] = v.columns
        return out

    @property
    def came_from(self) -> "Lineage":
        """The cells these were made from, in earlier steps: one ``Data`` per
        step, narrowed to the rows and columns holding them (piece 8)."""
        return self._lineage(back=True)

    @property
    def used_by(self) -> "Lineage":
        """The cells made from these, in later steps: one ``Data`` per step."""
        return self._lineage(back=False)

    def _lineage(self, back: bool, only: tuple | None = None) -> "Lineage":
        """Read off what each cell recorded when it was made (its sources):
        backwards, the sources of these cells; forwards, the later cells
        whose sources include one of these. *only*: one cell (row, column)."""
        v = self._view()
        k = v._kernel
        if not v._has_output:
            return Lineage({}, ())
        t = v._table
        names = [only[1]] if only else list(v._names)
        ids = [v._ids[only[0]]] if only else list(v._ids)
        mine = {CellId(t.id, r, t.column_id(n)) for r in ids for n in names}
        order = list(k._step_names)
        here = order.index(self._step.step)
        by_table = {}
        for s in order:
            st = k._table(s)
            if st is not None:
                by_table.setdefault(st.id, s)
        found: dict[str, tuple[set, list]] = {}
        pairs, gone = [], 0

        def add(step: str, table: Any, cell: CellId) -> tuple:
            rows, cols = found.setdefault(step, (set(), []))
            number = table.row_number(cell.row)
            name = table.name_of(cell.column)
            rows.add(number)
            if name not in cols:
                cols.append(name)
            return step, number, name

        if back:
            for c in sorted(mine, key=lambda c: (c.row, c.column)):
                for src in t.came_from(c):
                    step = by_table.get(src.table)
                    table = k._table(step) if step is not None else None
                    if table is None or src.row not in table.data.index:
                        gone += 1
                        continue
                    pairs.append(((self._step.step, t.row_number(c.row), t.name_of(c.column)),
                                  add(step, table, src)))
        else:
            for s in order[here + 1:]:
                table = k._table(s)
                if table is None:
                    continue
                for r in table.row_ids:
                    for n in table.names:
                        cell = CellId(table.id, r, table.column_id(n))
                        for src in table.came_from(cell):
                            if src in mine:
                                pairs.append(((self._step.step, t.row_number(src.row),
                                               t.name_of(src.column)), add(s, table, cell)))
        handle = self._step.of
        parts = {s: Data(type(self._step)(s, tuple(sorted(rows)), tuple(cols), handle))
                 for s in order if s in found for rows, cols in [found[s]]}
        return Lineage(parts, tuple(pairs), gone)

    @property
    def ledger(self) -> "Ledger":
        """Everything about this data, as tables (view.Ledger)."""
        return Ledger(self)

    @property
    def block(self) -> Any:
        """The cells alone, as a 2-D array: no row labels, no column names;
        a cell with no value holds its marker."""
        return self.sheet.to_numpy(dtype=object)

    def cell(self, row: int, column: str) -> Cell:
        """One cell of the selection, *row* numbered within it."""
        v = self._view()
        sheet = self.sheet
        if column not in sheet.columns or not 0 <= row < len(sheet):
            raise KeyError(f"no cell ({row}, {column!r}) in {self._step.step!r}: it has "
                           f"{len(sheet)} rows and columns {list(sheet.columns)}")
        value = sheet[column].iloc[row]
        if not v._has_output:
            return Cell("pending", None, (), value, None)
        t = v._table
        cid = CellId(t.id, v._ids[row], t.column_id(column))
        st = t.state(cid)
        read = tuple(v._input(c) for c in t.came_from(cid))
        expression = v._kernel._expression(self._step.step)
        tool = getattr(getattr(expression, "tool", None), "name", None)
        call = Call(tool, read, st.state, st.reason)
        return Cell(st.state, st.reason, tuple(c for c, _ in read), value, call, (self, row, column))

    def where(self, state: str) -> "Data":
        """The rows of the selection holding a cell in *state*, as data."""
        v = self._view()
        grid = v.grid
        if grid is None:
            positions: list[int] = []
        else:
            hits = [i for i in range(len(grid)) if (grid.iloc[i] == state).any()]
            if v._has_output:
                positions = [v._table.row_number(v._ids[i]) for i in hits]
            else:
                rows = v._planned_positions() or []
                positions = [rows[i] for i in hits]
        p = self._step
        return Data(type(p)(p.step, tuple(positions), p.columns, p.of))

    def __getitem__(self, part: Any) -> "Data":
        return Data(self._step[part])

    def __repr__(self) -> str:
        return f"{self._step.step}\n{self.sheet.to_string()}"


class Ledger:
    """``w["f"].data.ledger``: everything about a step's data, as tables
    (reference.md §Ledger), each a DataFrame, narrowed as the data is. Read
    from where each thing is kept today: the workflow's log, the kernel's
    runs and the output's cells (direction.md piece 5; one object owning
    them is piece 9)."""

    def __init__(self, data: "Data") -> None:
        self._data = data

    # ── where it reads from ─────────────────────────────────────────────────
    @property
    def _name(self) -> str:
        return self._data._step.step

    @property
    def _kernel(self) -> Any:
        return self._data._step.of._reader()

    def _records(self) -> list:
        """This step's runs, by its identity, a rename's copy folded into the
        run it was filed from (D46), in the order they were made."""
        identity = self._data._step.of._step(self._name).identity
        return [r for r in self._kernel.store.all() if r.identity == identity and r.copy_of is None]

    def _shown(self) -> Any:
        """The run the step shows now, if any (a rename's copy is shown as
        the run it was filed from)."""
        current = self._kernel._current(self._name) \
            if self._kernel._steps[self._name].expression is not None else None
        return current

    def _is_current(self, r: Any, shown: Any) -> bool:
        return shown is not None and (r.run_key == shown.run_key or r.run_key == shown.copy_of)

    # ── the tables ──────────────────────────────────────────────────────────
    @property
    def runs(self) -> pd.DataFrame:
        """One row per run, and the staged plan when nothing current is shown:
        run, current, stale because, when, took, rows, known, failed, blocked."""
        import datetime
        k, name, shown = self._kernel, self._name, self._shown()
        records = self._records()
        rows = []
        for i, r in enumerate(records):
            states = Counter(s.state for s in r.output.states.values())
            cells = len(r.output) * len(r.output.names)
            current = self._is_current(r, shown)
            if current:
                because = None
            elif i == len(records) - 1:
                because = "the last run was cancelled" if r.cancelled else k._why_stale(name, r)
            else:
                because = "a later run replaced it"
            rows.append((r.run_key[:12], current, because,
                         None if r.at is None else datetime.datetime.fromtimestamp(r.at),
                         r.took, len(r.output),
                         cells - sum(n for s, n in states.items() if s != "known"),
                         states.get("failed", 0), states.get("blocked", 0)))
        if shown is None:
            status = Status.of(k, name)
            rows.append(("plan", False, status.why if status == "stale" else None,
                         None, None, None, None, None, None))
        out = pd.DataFrame(rows, columns=["run", "current", "stale because", "when", "took",
                                          "rows", "known", "failed", "blocked"])
        return out.astype({c: "Int64" for c in ("rows", "known", "failed", "blocked")})

    @property
    def read(self) -> pd.DataFrame:
        """One row per step a run read: run, step, version, changed since
        (whether that step's data is different now)."""
        k = self._kernel
        now = dict(k._input_versions(self._name) or ()) \
            if k._steps[self._name].expression is not None else {}
        rows = [(r.run_key[:12], s, v[:12], (now[s] != v) if s in now else None)
                for r in self._records() for s, v in r.inputs]
        return pd.DataFrame(rows, columns=["run", "step", "version", "changed since"])

    @property
    def columns(self) -> pd.DataFrame:
        """One row per column: column, type, certainty (declared, observed,
        unknown), why, made (by the step, or kept from an input), from (the
        input columns its cells came from)."""
        v = self._data._view()
        t = v._table if v._has_output else None
        rows = []
        for c in v.columns:
            sources: list[str] = []
            if t is not None and c.name in t.names:
                cid = t.column_id(c.name)
                seen = set()
                for r in v._ids:
                    for src in t.came_from(CellId(t.id, r, cid)):
                        label = v._input(src)[0]
                        step_col = label.split("[")[0] + "." + label.rsplit(".", 1)[-1]
                        if step_col not in seen:
                            seen.add(step_col)
                            sources.append(step_col)
            made = None if t is None else (
                "kept" if sources and all(s.rsplit(".", 1)[-1] == c.name for s in sources)
                and c.name != self._name else "made")
            rows.append((c.name, getattr(c.type, "__name__", None if c.type is None else str(c.type)),
                         c.certainty, "not known until it runs" if c.type is None else None,
                         made, tuple(sources)))
        return pd.DataFrame(rows, columns=["column", "type", "certainty", "why", "made", "from"])

    @property
    def rows(self) -> pd.DataFrame:
        """One row per row of the selection: row, exists (yes, maybe), from
        (the input rows its cells came from)."""
        v = self._data._view()
        if not v._has_output:
            planned = v._planned_positions() or []
            return pd.DataFrame([(i, "yes", ()) for i in range(len(planned))],
                                columns=["row", "exists", "from"])
        t, out = v._table, []
        for i, r in enumerate(v._ids):
            states, sources = [], []
            for n in v._names:
                cid = CellId(t.id, r, t.column_id(n))
                states.append(t.state(cid).state)
                for src in t.came_from(cid):
                    row = v._input(src)[0].rsplit(".", 1)[0]
                    if row not in sources:
                        sources.append(row)
            out.append((i, "maybe" if "maybe" in states else "yes", tuple(sources)))
        return pd.DataFrame(out, columns=["row", "exists", "from"])

    @property
    def calls(self) -> pd.DataFrame:
        """One row per call of the tool, in the selection: call, reads (the
        input cells), outcome, why. A step called once per row has a call
        per row; a step called once, one. Attempts and time per call aren't
        recorded yet (None)."""
        v = self._data._view()
        if not v._has_output:
            return pd.DataFrame([], columns=["call", "reads", "outcome", "why", "attempts", "took"])
        e = self._kernel._expression(self._name)
        once = e is None or any(m.cls == "calls" and m.word != "each_row" for m in e.modifiers)
        t, groups = v._table, []
        for i, r in enumerate(v._ids):
            cells = [CellId(t.id, r, t.column_id(n)) for n in v._names]
            groups.append((i, cells))
        if once:
            groups = [(0, [c for _, cs in groups for c in cs])]
        rank = {"failed": 4, "blocked": 3, "maybe": 2, "pending": 1, "known": 0, "absent": 0}
        out = []
        for i, cells in groups:
            states = [t.state(c) for c in cells]
            worst = max(states, key=lambda s: rank.get(s.state, 5), default=None)
            reads: list[str] = []
            for c in cells:
                for src in t.came_from(c):
                    label = v._input(src)[0]
                    if label not in reads:
                        reads.append(label)
            outcome = None if worst is None else ("ok" if worst.state in ("known", "absent")
                                                  else worst.state)
            out.append((i, tuple(reads), outcome, None if worst is None else worst.reason,
                        None, None))
        return pd.DataFrame(out, columns=["call", "reads", "outcome", "why", "attempts", "took"])

    @property
    def cells(self) -> pd.DataFrame:
        """One row per cell of the selection that isn't simply known: row,
        column, state, why."""
        grid = self._data._view().grid
        out = []
        if grid is not None:
            for c in grid.columns:
                for i, s in enumerate(grid[c].tolist()):
                    if s != "known":
                        out.append((i, c, s, self._data.cell(i, c).why))
        return pd.DataFrame(out, columns=["row", "column", "state", "why"])

    @property
    def history(self) -> pd.DataFrame:
        """What happened to the step, in order (``f.history`` as a table):
        kind, version, detail, run, current."""
        events = history(self._data._step.of, self._name)
        out = pd.DataFrame([(e.kind, e.version, e.detail, e.run_key, e.current) for e in events],
                           columns=["kind", "version", "detail", "run", "current"])
        return out.astype({"version": "Int64"})

    def __repr__(self) -> str:
        return (f"{self._name}'s ledger: runs, read, columns, rows, calls, cells, history "
                f"(each a DataFrame)")


class Expression:
    """``w["f"].expression``: what a step does. ``.written`` what you wrote,
    ``.text`` the canonical form (what printing it shows), ``.said`` how one
    became the other, ``.tool``, ``.modifiers``, ``.arguments`` (each
    parameter and what it is given) and ``.reads`` (the steps it reads).
    Assign it to copy it: ``w["g"] = w["f"].expression``."""

    def __init__(self, step: str, canonical: Any, text: str | None, written: str | None,
                 said: tuple[str, ...], reads: tuple[str, ...]) -> None:
        self.step, self._canonical = step, canonical
        self.text, self.written, self.said, self.reads = text, written, tuple(said), tuple(reads)

    @property
    def tool(self) -> Any:
        return getattr(self._canonical, "tool", None)

    @property
    def modifiers(self) -> tuple:
        return tuple(getattr(self._canonical, "modifiers", ()))

    @property
    def arguments(self) -> dict:
        return dict(getattr(self._canonical, "bindings", ()))

    def __str__(self) -> str:
        return self.text or ""

    def __repr__(self) -> str:
        return self.text if self.text is not None else f"{self.step}: no expression (an empty step)"


class Status(str):
    """``w["f"].status``: how a step is, one word (staged, completed, failed,
    stale, invalid) that compares equal to itself, with ``.why``,
    ``.problems`` (why it can't run) and ``.warnings`` (what to look at)."""

    step: str
    why: str | None
    problems: tuple
    warnings: tuple

    def __new__(cls, step: str, word: str, why: str | None = None,
                problems: tuple = (), warnings: tuple = ()) -> "Status":
        s = super().__new__(cls, word)
        s.step, s.why, s.problems, s.warnings = step, why, tuple(problems), tuple(warnings)
        return s

    @classmethod
    def of(cls, kernel: Any, step: str) -> "Status":
        st = kernel._state(step)
        return cls(step, st.state, st.reason, st.problems, st.warnings)

    def __repr__(self) -> str:
        head = f"{self.step}: {str(self)}" + (f" — {self.why}" if self.why else "")
        return head + "".join(f"\n  {p}" for p in self.problems)


class State:
    """``w["f"].state``: the step (``.step``, ``.why``, ``.problems``,
    ``.warnings``), its shape (``.columns``, ``.rows``), and its cells
    (``.grid``, ``.counts``, ``.where(state)``, ``[row, column]``), for the
    handle's selection."""

    def __init__(self, kernel: Any, pick: Any) -> None:
        self._kernel, self._pick = kernel, pick
        st = kernel._state(pick.step)
        self.step: str = st.state
        self.why: str | None = st.reason
        self.problems: tuple = tuple(st.problems)
        self.warnings: tuple = tuple(st.warnings)
        self._table, self._ids, self._names = (None, [], ()) if self.step == "invalid" \
            else selection(kernel, pick)
        self._has_output = self._table is not None

    # ── the shape ───────────────────────────────────────────────────────────
    @property
    def columns(self) -> tuple[Column, ...]:
        """Each column with its type and how sure: observed in the output when
        there is a current one, else as planned from the tools."""
        if self._has_output and self.step in ("completed", "failed"):
            frame = self._table.data.loc[self._ids, list(self._names)]
            return tuple(schema_of(frame).columns)
        schema = self._plan_schema()
        if schema is None:
            return ()
        wanted = self._wanted(tuple(c.name for c in schema.columns))
        return tuple(c for c in schema.columns if c.name in wanted)

    @property
    def rows(self) -> Rows | None:
        """How many rows: exactly, from the output; else the plan's bounds."""
        if self._has_output and self.step in ("completed", "failed"):
            return Rows.exactly(len(self._ids))
        schema = self._plan_schema()
        return None if schema is None else schema.rows

    # ── the cells ───────────────────────────────────────────────────────────
    @property
    def grid(self) -> pd.DataFrame | None:
        """The selection's cells, each its state's word: the output's (the
        last one, while stale); before any output, ``pending`` when the rows
        are known in advance; else None."""
        if self.step == "invalid":
            return None
        if self._has_output:
            t = self._table
            ids = {n: t.column_id(n) for n in self._names}
            return pd.DataFrame({n: [t.state(CellId(t.id, r, c)).state for r in self._ids]
                                 for n, c in ids.items()})
        rows = self._planned_positions()
        if rows is None:
            return None
        return pd.DataFrame({c.name: ["pending"] * len(rows) for c in self.columns})

    def _planned_positions(self) -> list[int] | None:
        """Before any output, the row numbers the selection will hold, when
        the rows are known in advance; else None."""
        if self.step == "invalid":
            return None
        n = self._planned_rows()
        if n is None:
            return None
        rows = list(range(n))
        taken = self._pick.rows
        if isinstance(taken, int):
            return [rows[taken]]
        if isinstance(taken, tuple):
            return [rows[i] for i in taken]
        if isinstance(taken, slice):
            return rows[taken]
        return None if taken is not None else rows   # a condition: decided by the data

    @property
    def counts(self) -> dict[str, dict[str, int]]:
        """How many cells of each state, per column."""
        grid = self.grid
        if grid is None:
            return {}
        return {c: dict(Counter(grid[c].tolist())) for c in grid.columns}

    def where(self, state: str) -> pd.DataFrame:
        """The cells in *state*: row (in the selection), column, why, came from."""
        out = []
        grid = self.grid
        if grid is not None:
            for c in grid.columns:
                for i, s in enumerate(grid[c].tolist()):
                    if s == state:
                        cell = self[i, c]
                        out.append((i, c, cell.why, cell.sources))
        return pd.DataFrame(out, columns=["row", "column", "why", "came_from"])

    def __getitem__(self, at: tuple[int, str]) -> Cell:
        row, column = at
        if not self._has_output:
            grid = self.grid
            if grid is None or column not in grid.columns:
                raise KeyError(f"no cell ({row}, {column!r}): {self._pick.step!r} has no output yet")
            return Cell(grid[column].iloc[row], None, ())
        t = self._table
        cell = CellId(t.id, self._ids[row], t.column_id(column))
        st = t.state(cell)
        return Cell(st.state, st.reason, tuple(self._shown(c) for c in t.came_from(cell)),
                    _at=(Data(self._pick), row, column))

    def __repr__(self) -> str:
        head = f"{self._pick.step}: {self.step}" + (f" — {self.why}" if self.why else "")
        if self.problems:
            head += "".join(f"\n  {p}" for p in self.problems)
        grid = self.grid
        return head if grid is None else f"{head}\n{grid.head(10).to_string()}"

    # ── helpers ─────────────────────────────────────────────────────────────
    def _plan_schema(self) -> Any:
        plan = self._kernel._planned(self._pick.step)
        return plan.schema

    def _wanted(self, names: tuple[str, ...]) -> tuple[str, ...]:
        c = self._pick.columns
        return names if c is None else ((c,) if isinstance(c, str) else c)

    def _planned_rows(self) -> int | None:
        schema = self._plan_schema()
        if schema is None or schema.rows.at_least != schema.rows.at_most:
            return None
        return schema.rows.at_least

    def _shown(self, cell: CellId) -> str:
        """An input cell as ``step[row].column``, its row as numbered now."""
        return self._input(cell)[0]

    def _input(self, cell: CellId) -> tuple[str, Any]:
        """An input cell as ``step[row].column``, and its value now."""
        k = self._kernel
        for name in k._step_names:
            t = k._table(name)
            if t is not None and t.id == cell.table:
                column = t.name_of(cell.column)
                if cell.row not in t.data.index:          # a stale output's input row, gone since
                    return f"{name}[gone].{column}", None
                number = t.row_number(cell.row)
                value = t.data.at[cell.row, column]
                if hasattr(value, "item") and getattr(value, "ndim", None) == 0:
                    value = value.item()                 # a numpy scalar, as Python's
                return f"{name}[{number}].{column}", value
        return f"{cell.table}[?]", None


@dataclass(frozen=True)
class Event:
    """One thing that happened to a step: an edit (``kind`` set, edit,
    rename, …, from the log) or an output kept (``kind`` "output", from
    the store: its run key, what it read, whether it is the current one)."""

    kind: str
    version: int | None
    detail: str
    run_key: str | None = None
    current: bool = False


#: changes shown as the call that made them, not the step's text then
_ACTIONS = ("rename", "remove", "move", "notes", "undo", "redo", "clear", "refresh")


def history(workflow: Any, name: str) -> tuple[Event, ...]:
    """What happened to a step, in order: each change to it and each output
    its kernel keeps for it, by its identity, so under every name it had
    (D44, D46). An output comes after the change it was made at."""
    identity = workflow._step(name).identity
    events = [((e.version, 0), Event(e.kind, e.version,
                                     e.written if e.kind in _ACTIONS else (e.canonical or e.written or "")))
              for e in workflow._log if e.identity == identity]
    own = workflow._own
    if own is not None:
        key = own._run_key(name) if own._steps[name].expression is not None else None
        records = [r for r in own.store.all() if r.identity == identity]
        # a rename's copy is the run it was filed from, under its new name: one output
        shows = {r.copy_of for r in records if r.copy_of is not None and r.run_key == key}
        for i, r in enumerate(records):
            if r.copy_of is None:
                read = ", ".join(f"{s}@{v[:8]}" for s, v in r.inputs)
                events.append(((r.version, 1, i), Event(
                    "output", None, f"{len(r.output)} rows; read {read or 'nothing'}"
                    + (" (cancelled)" if r.cancelled else ""), r.run_key[:12],
                    r.run_key == key or r.run_key in shows)))
        reused = own._current(name) if key is not None else None
        if reused is not None and reused.identity != identity:   # the same work, done by another step
            read = ", ".join(f"{s}@{v[:8]}" for s, v in reused.inputs)
            events.append(((workflow.version, 2), Event(
                "output", None, f"{len(reused.output)} rows; read {read or 'nothing'} "
                f"(reused: made by {reused.identity}, the same expression and inputs)",
                reused.run_key[:12], True)))
    out = [e for _, e in sorted(events, key=lambda kv: kv[0])]
    return tuple(out)


def workflow_history(workflow: Any) -> pd.DataFrame:
    """``w.history``: every change and every run, in order, as a table."""
    import datetime
    named = {s.identity: n for n, s in workflow._steps.items()}
    rows = []
    for e in workflow._log:
        detail = e.written if e.kind in _ACTIONS else (e.canonical or e.written or "")
        rows.append(((e.version, 0), (e.version, e.kind, named.get(e.identity, e.step) or None,
                                      detail, e.written, e.said, e.by,
                                      datetime.datetime.fromtimestamp(e.at), None, None)))
    own = workflow._own
    if own is not None:
        shown = {}
        for n, st in workflow._steps.items():
            cur = own._current(n) if st.expression is not None else None
            if cur is not None:
                shown[st.identity] = {cur.run_key, cur.copy_of}
        for i, r in enumerate(own.store.all()):
            if r.copy_of is not None:
                continue
            read = ", ".join(f"{s}@{v[:8]}" for s, v in r.inputs)
            rows.append(((r.version, 1, i), (
                None, "output", named.get(r.identity, r.identity),
                f"{len(r.output)} rows; read {read or 'nothing'}"
                + (" (cancelled)" if r.cancelled else ""), None, (), None,
                None if r.at is None else datetime.datetime.fromtimestamp(r.at),
                r.run_key[:12], r.run_key in shown.get(r.identity, ()))))
    out = pd.DataFrame([row for _, row in sorted(rows, key=lambda kv: kv[0])],
                       columns=["version", "kind", "step", "detail", "written", "said", "by",
                                "when", "run", "current"])
    return out.astype({"version": "Int64"})


class Ran:
    """What ``w.run()`` came to: each step's status, in order; a summary,
    and why for each that didn't complete (D50)."""

    def __init__(self, statuses: tuple) -> None:
        self.statuses = statuses

    def __getitem__(self, name: str) -> "Status":
        for s in self.statuses:
            if s.step == name:
                return s
        raise KeyError(f"no step {name!r} ran: the steps are {', '.join(s.step for s in self.statuses)}")

    @property
    def not_completed(self) -> tuple:
        return tuple(s for s in self.statuses if s != "completed")

    def __repr__(self) -> str:
        counts = Counter(str(s) for s in self.statuses)
        head = " · ".join(f"{n} {word}" for word, n in counts.items())
        return head + "".join(f"\n  {s.step}: {s}" + (f" — {s.why}" if s.why else "")
                              for s in self.not_completed)


@dataclass(frozen=True)
class Check:
    """``w.check(expression)``: what assigning it would give, nothing
    assigned: its expression, status and staged sheet."""

    expression: Any
    status: Any
    sheet: pd.DataFrame

    def __repr__(self) -> str:
        return f"{self.expression!r}\n{self.status!r}"


class SectionStatus(Status):
    """A section read as one big step: its worst step's status (invalid,
    failed, stale, staged, completed), ``.needs_run`` (the steps that
    aren't completed), ``.ends_with`` (its last step, whose sheet is the
    section's)."""

    needs_run: tuple
    ends_with: str


class Section:
    """``w.sections["s"]``: consecutive steps run and shown as one (the
    app's M6): ``.steps``, ``.status``, ``.run()``."""

    _WORST = ("invalid", "failed", "stale", "staged", "completed")

    def __init__(self, workflow: Any, name: str) -> None:
        self._workflow, self.name = workflow, name

    @property
    def steps(self) -> tuple[str, ...]:
        sections = self._workflow._ordered_sections()
        if self.name not in sections:
            raise KeyError(f"no section {self.name!r}: the sections are "
                           f"{', '.join(sections) or 'none'}")
        return tuple(sections[self.name])

    @property
    def status(self) -> SectionStatus:
        reader = self._workflow._reader()
        members = self.steps
        each = {m: Status.of(reader, m) for m in members}
        word = next(s for s in self._WORST if s in {str(x) for x in each.values()})
        needs = tuple(m for m, s in each.items() if s != "completed")
        why = None if not needs else "; ".join(
            f"{m}: {each[m]}" + (f" — {each[m].why}" if each[m].why else "") for m in needs)
        out = SectionStatus(self.name, word, why)
        out.needs_run, out.ends_with = needs, members[-1]
        return out

    def run(self) -> "Ran":
        """Its steps, in order, and only them: an input outside it is read as
        it is, a stale one said; one that never ran stops its reader (D7).
        Carries on past a failure, as ``w.run()`` does (D50)."""
        states = self._workflow.kernel._run_section(self.name)      # what each run said
        return Ran(tuple(Status(m, st.state, st.reason, st.problems, st.warnings)
                         for m, st in states.items()))

    def __repr__(self) -> str:
        return f"section {self.name!r}: {', '.join(self.steps)}"
