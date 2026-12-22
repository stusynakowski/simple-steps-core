"""What a step made (direction.md §2, the tree's ``data`` box):
``w["f"].data``, what its selection holds, and the view it is read from,
read off the workflow and its kernel each time it's asked, never kept.

Before a run, the view is the plan (columns and types from the tools, row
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
    marker when it has none to show), the call that made it, its lineage:
    ``.came_from`` and ``.used_by``, by step (piece 8); and what it holds,
    said: ``.cell_type`` and ``.summary`` (M11; None for a plain value)."""

    state: str
    why: str | None
    sources: tuple[str, ...]
    value: Any = None
    call: Call | None = None
    _at: Any = field(default=None, compare=False, repr=False)     # (its data, row, column)
    cell_type: str | None = None               # what it holds, said (M11): None for a plain value
    summary: str | None = None                 # its short line ("64×64 RGB image"); None when plain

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
    def ledger(self) -> Any:
        """Everything about this data, as tables (ledger.Ledger)."""
        from .ledger import Ledger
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
        kind, summary = None, None                       # a marker isn't what it holds: said only when known
        if st.state == "known":
            from .cell_types import BUILT_IN, summary_of
            from .stored import loaded
            kind, summary = summary_of(value, getattr(v._kernel, "cell_types", BUILT_IN))
            value = loaded(value)                        # a big cell on disk (D74): read now
        return Cell(st.state, st.reason, tuple(c for c, _ in read), value, call, (self, row, column),
                    kind, summary)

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



class State:
    """What is known of a selection now, read by ``Data`` and its ledger
    (no longer a step's member: D62): the step's word (``.step``), ``.why``,
    ``.problems``, ``.warnings``, its shape (``.columns``, ``.rows``), and
    its cells (``.grid``, ``.counts``, ``.where(state)``, ``[row, column]``)."""

    def __init__(self, kernel: Any, pick: Any) -> None:
        self._kernel, self._pick = kernel, pick
        st = kernel._state(pick.step)
        self.step: str = str(st)
        self.why: str | None = st.why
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
