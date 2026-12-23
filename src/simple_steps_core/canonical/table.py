"""A table: pandas data, every cell's identity, and the state table beside
it (identity.md, decided 2026-11-29; foundation 3 of the new core).

- A **cell id** is its **table id**, **row id** and **column id**. The
  table id is the table's, kept when its data is replaced, so a cell id is
  unique across a kernel and lineage needs no step names (a step renamed
  keeps it). Row ids are the data's index; column ids sit beside its column
  names, so a rename keeps them. None is ever shown, and no row or column id
  is reused within a table.
- **The state table** holds, for each cell that needs it, its **state**
  (model.md §2's cell states), its **reason**, and, for a cell a step made,
  **the input cells it came from**. It is sparse: a cell with a value is
  ``known`` and a gap ``absent`` with no entry.
- Every edit gives a **new** :class:`Table`; nothing changes in place, and
  the ids to give next are the table's own, so nothing at module level
  changes (CLAUDE.md).

``hold(pick, table)`` keeps a pick of particular rows (``wf["p"][3]``) by
their row ids, and its columns by their column ids; ``resolve(held,
table)`` finds them in the table as it is now (identity.md §3).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Any

import uuid

import pandas as pd

from .components import Pick
from .conditions import Problem
from .types import _python, is_gap

#: model.md §2's cell states.
CELL_STATES = ("absent", "known", "maybe", "pending", "blocked", "failed", "invalid")


@dataclass(frozen=True, order=True)
class CellId:
    """A cell's identity: its table id, row id and column id."""

    table: str
    row: int
    column: int


@dataclass(frozen=True)
class CellState:
    """One entry of the state table: a cell's state, why, and the cells it
    came from (their cell ids, in any table: its lineage)."""

    state: str
    reason: str | None = None
    came_from: tuple[CellId, ...] = ()

    def __post_init__(self) -> None:
        if self.state not in CELL_STATES:
            raise ValueError(f"a cell's state is {', '.join(CELL_STATES)}, not {self.state!r}")


KNOWN, ABSENT = CellState("known"), CellState("absent")


@dataclass(frozen=True)
class Lineage:
    """Where a step's cells came from, kept compactly and exactly (identity.md
    §1; hook 7). Each output column names the input columns it came from, each
    at a **scope**: ``"row"`` (the cell of the output row's input row),
    ``("group", g)`` (the rows of its group in grouping *g*), ``"all"``
    (every row read from that table) or ``("window", n)`` (its row and the n
    before). ``came_from`` turns these into cell ids, so no entry per cell is
    kept: a nest over everything would otherwise make rows × rows."""

    #: output column id → (table id, column id, scope) for each input column
    columns: Mapping[int, tuple[tuple[str, int, Any], ...]] = field(
        default_factory=lambda: MappingProxyType({}))
    #: output row id → its input row id
    rows: Mapping[int, int] = field(default_factory=lambda: MappingProxyType({}))
    #: grouping → (output row id → group number), and each group's input row ids
    groups: Mapping[str, Mapping[int, int]] = field(default_factory=lambda: MappingProxyType({}))
    group_rows: Mapping[str, tuple[tuple[int, ...], ...]] = field(
        default_factory=lambda: MappingProxyType({}))
    #: table id → the row ids read from it, in order (for "all" and windows)
    all_rows: Mapping[str, tuple[int, ...]] = field(default_factory=lambda: MappingProxyType({}))
    #: output row id → where it came from (its input row, group key or item),
    #: so a rerun gives a row from the same place the same id
    keys: Mapping[int, tuple] = field(default_factory=lambda: MappingProxyType({}))
    #: the table the ``rows`` map points into (so two steps' rows can be related)
    rows_of: str | None = None
    #: a combine's sides, each (table id, output row id → its row there); a
    #: column's scope ``("side", i)`` names side i's cell of the output row
    sides: tuple[tuple[str, Mapping[int, int]], ...] = ()
    #: a lookup's matches: name → (output row id → the rows it found)
    lookups: Mapping[str, Mapping[int, tuple[int, ...]]] = field(
        default_factory=lambda: MappingProxyType({}))

    def came_from(self, cell: "CellId") -> tuple["CellId", ...]:
        out: list[CellId] = []
        for table, column, scope in self.columns.get(cell.column, ()):
            if scope == "row":
                rows = (self.rows[cell.row],) if cell.row in self.rows else ()
            elif scope == "all":
                rows = self.all_rows.get(table, ())
            elif scope[0] == "side":
                found = self.sides[scope[1]][1].get(cell.row)
                rows = () if found is None else (found,)
            elif scope[0] == "lookup":
                rows = self.lookups.get(scope[1], {}).get(cell.row, ())
            elif scope[0] == "group":
                g = self.groups.get(scope[1], {}).get(cell.row)
                rows = () if g is None else self.group_rows[scope[1]][g]
            else:                                    # ("window", n, grouping), in the order read
                order = self.all_rows.get(table, ())
                if len(scope) > 2 and scope[2] is not None:
                    g = self.groups.get(scope[2], {}).get(cell.row)
                    order = () if g is None else self.group_rows[scope[2]][g]
                me = self.rows.get(cell.row)
                at = order.index(me) if me in order else None
                start = 0 if at is None or scope[1] is None else max(0, at - scope[1])
                rows = () if at is None else tuple(order[start:at + 1])
            out += [CellId(table, r, column) for r in rows]
        return tuple(out)


@dataclass(frozen=True, eq=False)
class Table:
    """Data, its ids, and its state table. Made with :meth:`of`; each edit
    gives a new table."""

    id: str
    data: pd.DataFrame
    column_ids: tuple[int, ...]
    states: Mapping[CellId, CellState] = field(default_factory=lambda: MappingProxyType({}))
    key: str | None = None
    next_row: int = 0
    next_column: int = 0
    #: how many times the table was replaced with no key to match its rows by
    replaced: int = 0
    #: where a step's cells came from (None for data given)
    lineage: Lineage | None = None

    # ── making one ──────────────────────────────────────────────────────────
    @classmethod
    def of(cls, frame: pd.DataFrame, key: str | None = None, id: str | None = None) -> "Table":
        """*frame* as a new table: a table id (*id*, given by the kernel that
        holds it; else a new one), each row a new row id, each column a new
        column id. With *key*, a later :meth:`replace` matches rows by it."""
        _check_names(frame)
        if key is not None:
            _check_key(frame, key)
        n, m = len(frame), len(frame.columns)
        data = frame.copy()
        data.index = pd.RangeIndex(n)
        return cls(id or uuid.uuid4().hex, data, tuple(range(m)), MappingProxyType({}), key, n, m)

    # ── reading ─────────────────────────────────────────────────────────────
    @property
    def names(self) -> tuple[str, ...]:
        return tuple(self.data.columns)

    @property
    def row_ids(self) -> tuple[int, ...]:
        return tuple(int(i) for i in self.data.index)

    def __len__(self) -> int:
        return len(self.data)

    def frame(self) -> pd.DataFrame:
        """The data as the user sees it: rows numbered 0…n-1, no ids."""
        return self.data.reset_index(drop=True)

    def row_id(self, number: int) -> int:
        if not 0 <= number < len(self):
            raise IndexError(f"row {number}: the table has {len(self)} rows")
        return int(self.data.index[number])

    def row_number(self, row_id: int) -> int | None:
        where = self.data.index.get_indexer([row_id])[0]
        return None if where < 0 else int(where)

    def column_id(self, name: str) -> int:
        try:
            return self.column_ids[self.names.index(name)]
        except ValueError:
            raise KeyError(f"no column {name!r}: the columns are "
                           f"{', '.join(self.names) or 'none'}") from None

    def name_of(self, column_id: int) -> str | None:
        return self.names[self.column_ids.index(column_id)] if column_id in self.column_ids else None

    def cell(self, number: int, name: str) -> CellId:
        """The id of the cell at row *number*, column *name*, as it is now."""
        return CellId(self.id, self.row_id(number), self.column_id(name))

    def value(self, cell: CellId) -> Any:
        """A cell's value, as a Python value (numpy's scalars made Python's)."""
        return _python(self.data.at[cell.row, self.name_of(cell.column)])

    def came_from(self, cell: CellId) -> tuple[CellId, ...]:
        """The input cells *cell* came from: its lineage, and any its state
        table entry names."""
        self.state(cell)
        found = self.lineage.came_from(cell) if self.lineage is not None else ()
        extra = self.states[cell].came_from if cell in self.states else ()
        return tuple(dict.fromkeys((*found, *extra)))

    def state(self, cell: CellId) -> CellState:
        """A cell's entry in the state table; with none, ``known`` for a
        value and ``absent`` for a gap."""
        if cell in self.states:
            return self.states[cell]
        if cell.table != self.id or self.row_number(cell.row) is None \
                or self.name_of(cell.column) is None:
            raise KeyError(f"no cell {cell} in this table")
        return ABSENT if is_gap(self.value(cell)) else KNOWN

    # ── states ──────────────────────────────────────────────────────────────
    def with_states(self, states: Mapping[CellId, CellState]) -> "Table":
        """This table, those cells' entries in the state table set."""
        for c in states:
            self.state(c)                                   # each must be a cell here
        return replace(self, states=MappingProxyType({**self.states, **states}))

    # ── edits: each keeps every identity it can ─────────────────────────────
    def set_value(self, number: int, name: str, value: Any) -> "Table":
        """A cell edited: its row and column keep their ids; its state is its
        new value's (any entry it had is cleared)."""
        cell = self.cell(number, name)
        if name == self.key:
            others = [v for i, v in zip(self.row_ids, self.data[name]) if i != cell.row]
            if is_gap(value) or value in others:
                raise ValueError(f"the key {name!r} is unique and never a gap: {value!r}")
        data = self.data.copy()
        try:
            data.at[cell.row, name] = value
        except (TypeError, ValueError):                  # a column with a hard type (owner, 2026-12-22)
            holds = _holds(data[name].dtype)
            raise TypeError(f"{name!r} holds {holds}, and {value!r} is {_a_value(value)}: type one "
                            f"of {holds}, or give the step its data again with {name!r} as text") from None
        return replace(self, data=data, states=_without(self.states, rows={cell.row},
                                                        cells={cell}, only_cells=True))

    def insert_rows(self, at: int, rows: pd.DataFrame) -> "Table":
        """Rows inserted before row *at*, each with a new row id; every other
        row keeps its id, whatever its number becomes."""
        if not 0 <= at <= len(self):
            raise IndexError(f"insert at {at}: the table has {len(self)} rows")
        if sorted(rows.columns) == sorted(self.names):    # the same columns, lined up by name
            rows = rows[list(self.names)]                # (owner, 2026-12-22)
        if list(rows.columns) != list(self.names):
            raise ValueError(f"inserted rows have the table's columns, {list(self.names)}, "
                             f"not {list(rows.columns)}")
        new = rows.copy()
        new.index = pd.RangeIndex(self.next_row, self.next_row + len(rows))
        data = pd.concat([self.data.iloc[:at], new, self.data.iloc[at:]])
        if self.key is not None:
            _check_key(data, self.key)
        return replace(self, data=data, next_row=self.next_row + len(rows))

    def delete_rows(self, numbers: Sequence[int]) -> "Table":
        """Rows deleted: their ids are gone, never reused; their cells leave
        the state table."""
        ids = {self.row_id(n) for n in numbers}
        return replace(self, data=self.data.drop(index=list(ids)),
                       states=_without(self.states, rows=ids))

    def reorder(self, numbers: Sequence[int]) -> "Table":
        """The rows in the order *numbers* gives (each row number once): every
        row keeps its id; only row numbers change."""
        if sorted(numbers) != list(range(len(self))):
            raise ValueError(f"a reorder names each of the {len(self)} rows once")
        return replace(self, data=self.data.iloc[list(numbers)])

    def rename_column(self, old: str, new: str) -> "Table":
        """A column renamed: it keeps its column id, so a pick or lineage
        naming it still finds it."""
        self.column_id(old)
        if new in self.names and new != old:
            raise ValueError(f"the table already has a column {new!r}")
        _check_names(pd.DataFrame(columns=[new]))
        return replace(self, data=self.data.rename(columns={old: new}),
                       key=new if self.key == old else self.key)

    def add_column(self, name: str, values: Sequence[Any], at: int | None = None) -> "Table":
        """A column added, with a new column id."""
        if name in self.names:
            raise ValueError(f"the table already has a column {name!r}")
        _check_names(pd.DataFrame(columns=[name]))
        if len(values) != len(self):
            raise ValueError(f"{len(values)} values for {len(self)} rows")
        at = len(self.names) if at is None else at
        data = self.data.copy()
        data.insert(at, name, list(values) if not isinstance(values, pd.Series) else values.to_numpy())
        ids = list(self.column_ids)
        ids.insert(at, self.next_column)
        return replace(self, data=data, column_ids=tuple(ids), next_column=self.next_column + 1)

    def drop_column(self, name: str) -> "Table":
        """A column dropped: its id is gone; its cells leave the state table."""
        cid = self.column_id(name)
        if name == self.key:
            raise ValueError(f"{name!r} is the table's key: replace the key first")
        i = self.column_ids.index(cid)
        return replace(self, data=self.data.drop(columns=[name]),
                       column_ids=self.column_ids[:i] + self.column_ids[i + 1:],
                       states=_without(self.states, columns={cid}))

    def replace(self, frame: pd.DataFrame) -> "Table":
        """The whole table replaced by *frame* (identity.md §2). Columns are
        matched by name. With a key, a row whose key was there keeps its row
        id, a new key gets a new one; with none, every row is new. The state
        table keeps only the entries of rows that are still there, unchanged."""
        _check_names(frame)
        next_column, column_ids = self.next_column, []
        for name in frame.columns:
            if name in self.names:
                column_ids.append(self.column_id(name))
            else:
                column_ids.append(next_column)
                next_column += 1
        data = frame.copy()
        if self.key is None:
            data.index = pd.RangeIndex(self.next_row, self.next_row + len(frame))
            return Table(self.id, data, tuple(column_ids), MappingProxyType({}), None,
                         self.next_row + len(frame), next_column, self.replaced + 1)
        _check_key(frame, self.key)
        old = dict(zip(self.data[self.key].tolist(), self.row_ids))
        next_row, ids = self.next_row, []
        for k in frame[self.key].tolist():
            if k in old:
                ids.append(old[k])
            else:
                ids.append(next_row)
                next_row += 1
        data.index = pd.Index(ids)
        kept = {}
        for c, s in self.states.items():
            name = self.name_of(c.column)
            if c.row in data.index and name in data.columns \
                    and _same(data.at[c.row, name], self.data.at[c.row, name]):
                kept[c] = s
        return Table(self.id, data, tuple(column_ids), MappingProxyType(kept), self.key, next_row,
                     next_column, self.replaced)


# ── picks held by identity ──────────────────────────────────────────────────

@dataclass(frozen=True)
class Held:
    """A pick, its particular rows held by their row ids (None: its rows are
    a rule, or all of them) and its columns by their column ids. ``numbers``
    are the row numbers it had when held; ``replaced`` the table's count of
    replacements then."""

    pick: Pick
    table: str
    row_ids: tuple[int, ...] | None
    numbers: tuple[int, ...] | None
    column_ids: tuple[int, ...] | None
    replaced: int
    #: a condition's columns, by name as written and their column ids
    condition_columns: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class Resolved:
    """A held pick found in the table as it is now: the pick with its row
    numbers and column names now (None when it can't be), the pick held
    again, and what is said."""

    pick: Pick | None
    held: Held | None
    problems: tuple[Problem, ...] = ()
    warnings: tuple[str, ...] = ()


def hold(pick: Pick, table: Table) -> Held:
    """*pick* held in *table* by identity. A row number or a column name the
    table doesn't have is refused."""
    rows = pick.rows
    if isinstance(rows, int) or isinstance(rows, tuple):
        numbers = (rows,) if isinstance(rows, int) else rows
        bad = [n for n in numbers if not 0 <= n < len(table)]
        if bad:
            raise IndexError(f"row {bad[0]} of {pick.step!r}: it has {len(table)} rows")
        row_ids = tuple(table.row_id(n) for n in numbers)
    else:
        numbers = row_ids = None                       # a range, or every row: a rule
    names = (None if pick.columns is None else
             (pick.columns,) if isinstance(pick.columns, str) else pick.columns)
    column_ids = None if names is None else tuple(table.column_id(n) for n in names)
    from .rows import Condition, columns_of
    in_condition = (tuple((n, table.column_id(n)) for n in columns_of(pick.rows))
                    if isinstance(pick.rows, Condition) else ())
    return Held(pick, table.id, row_ids, numbers, column_ids, table.replaced, in_condition)


def resolve(held: Held, table: Table) -> Resolved:
    """*held* in *table* as it is now (identity.md §3): its rows followed by
    their ids, its columns through renames; a row that is gone is refused,
    saying so; after a replacement with no key, its row numbers re-applied,
    and said."""
    pick, problems, warnings = held.pick, [], []
    if held.table != table.id:
        return Resolved(None, None, (Problem("ID3", f"the pick of {pick.step!r} was held in "
                                                    f"another table"),))
    columns: Any = pick.columns
    if held.column_ids is not None:
        names = [table.name_of(c) for c in held.column_ids]
        gone = [old for old, now in zip(_names(pick), names) if now is None]
        if gone:
            problems.append(Problem("ID2", f"the column {gone[0]!r} of {pick.step!r} is gone",
                                    f"its columns: {', '.join(table.names) or 'none'}"))
        else:
            columns = names[0] if isinstance(pick.columns, str) else tuple(names)
    rows: Any = pick.rows
    if held.condition_columns:                       # a condition follows a rename, by id
        from .rows import renamed
        now = {old: table.name_of(cid) for old, cid in held.condition_columns}
        gone = [old for old, new in now.items() if new is None]
        if gone:
            problems.append(Problem("ID2", f"the column {gone[0]!r} that the condition on "
                                           f"{pick.step!r} reads is gone"))
        else:
            rows = renamed(rows, {o: n for o, n in now.items() if o != n})
    row_ids = held.row_ids
    if held.row_ids is not None:
        replaced = table.replaced != held.replaced
        numbers, row_ids = [], []
        for rid, was in zip(held.row_ids, held.numbers):
            now = table.row_number(rid)
            if now is None and replaced:
                if was < len(table):
                    warnings.append(f"the table {pick.step!r} was replaced, so row {was} is the "
                                    f"new table's row {was}")
                    now = was
                else:
                    problems.append(Problem("ID1", f"row {was} of {pick.step!r}: the table was "
                                                   f"replaced, and the new one has {len(table)} rows"))
                    continue
            elif now is None:
                problems.append(Problem("ID1", f"the row {pick.step!r} had at row {was} is gone",
                                        "pick another row"))
                continue
            numbers.append(now)
            row_ids.append(table.row_id(now))
        rows = numbers[0] if isinstance(pick.rows, int) and numbers else tuple(numbers)
        row_ids = tuple(row_ids)
    if problems:
        return Resolved(None, None, tuple(problems), tuple(warnings))
    now = Pick(pick.step, rows, columns)
    from .rows import columns_of as _cols_of, Condition as _Condition
    again = Held(now, table.id, row_ids,
                 None if held.row_ids is None else ((rows,) if isinstance(rows, int) else rows),
                 held.column_ids, table.replaced,
                 tuple((n, table.column_id(n)) for n in _cols_of(rows))
                 if isinstance(rows, _Condition) else ())
    return Resolved(now, again, (), tuple(warnings))


# ── helpers ─────────────────────────────────────────────────────────────────

def _names(pick: Pick) -> tuple[str, ...]:
    return (pick.columns,) if isinstance(pick.columns, str) else tuple(pick.columns or ())


def _check_names(frame: pd.DataFrame) -> None:
    names = list(frame.columns)
    bad = [n for n in names if not isinstance(n, str) or not n or n.startswith("#")]
    if bad:
        raise ValueError(f"column names are text, not starting with '#'; tidy them first: {bad[0]!r}")
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        raise ValueError(f"column names are unique; tidy them first: {', '.join(twice)} twice")


def _check_key(frame: pd.DataFrame, key: str) -> None:
    if key not in frame.columns:
        raise ValueError(f"the key {key!r} isn't a column: the columns are {list(frame.columns)}")
    values = frame[key].tolist()
    if any(is_gap(v) for v in values) or len(set(values)) != len(values):
        raise ValueError(f"the key {key!r} is unique and never a gap")


def _without(states: Mapping[CellId, CellState], rows: set | None = None,
             columns: set | None = None, cells: set | None = None,
             only_cells: bool = False) -> Mapping[CellId, CellState]:
    if only_cells:
        return MappingProxyType({c: s for c, s in states.items() if c not in (cells or set())})
    return MappingProxyType({c: s for c, s in states.items()
                             if c.row not in (rows or set()) and c.column not in (columns or set())})


def _same(a: Any, b: Any) -> bool:
    if is_gap(a) and is_gap(b):
        return True
    try:
        return bool(a == b)
    except Exception:
        return a is b


def _holds(dtype: Any) -> str:
    """What a column with a hard type holds, said plainly."""
    kind = getattr(dtype, "kind", "")
    return {"f": "numbers", "i": "whole numbers", "u": "whole numbers", "b": "true or false",
            "M": "dates", "m": "durations"}.get(kind, "text" if "str" in str(dtype) else str(dtype))


def _a_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true or false"
    if isinstance(value, int):
        return "a whole number"
    if isinstance(value, float):
        return "a number"
    if isinstance(value, str):
        return "text"
    return f"a {type(value).__name__}"
