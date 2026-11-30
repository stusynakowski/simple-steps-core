"""Core's own table tools on the new core, each checked against its page.

**take** (take.md; owner, 2026-11-29, the words: "sounds good"):

    core.take[mod.calls.once()](
        table=wf["p"][cols["age"] > 60][["name", "age", "seen"]],
        sort=["seen", "name"], descending=["seen"],
        distinct=["name"],
        undecided="keep")

The pick chooses the rows and columns; then, in a fixed order, **sort**
(stable, TK14; gaps last, TK15; ``descending=`` names sorted columns),
then **distinct** (the first row of each value, TK18; ``None`` a value of
its own, TK19; ``True``: all columns). ``undecided=`` is take.md §C.1's:
``"drop"`` (the default: rows a condition can't decide are dropped, and
said) or ``"keep"`` (kept, their cells marked ``maybe``). No value changes:
each output cell is its input cell, with its state, and its lineage names it.

Expression conditions (take.md TK16, TK17, TK20, TK23, TK24, TK25; grammar.md
§6.3: a table tool makes one call): checked when declared, each a Problem.
"""

from __future__ import annotations

import typing
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType, UnionType
from typing import Any


from .components import Expression, Literal, Pick
from .conditions import Problem
from .rows import Condition, evaluate
from .types import DECLARED, Column, Rows, Schema, is_gap

TAKE_SETTINGS = ("table", "sort", "descending", "distinct", "undecided", "sample", "seed", "lineage")


@dataclass(frozen=True)
class TakeSpec:
    pick: Pick
    sort: tuple[str, ...]
    descending: frozenset[str]
    distinct: tuple[str, ...] | None          # None: no distinct; () never
    undecided: str
    sample: int | None = None                 # n rows drawn, seeded (take.md §G.2)
    seed: int | None = None
    reads: Mapping[str, str] = field(default_factory=dict)   # a column's key(…, read=…)
    #: lineage made data (copy): each step named adds <step>_row, the row's number there
    lineage: tuple[str, ...] = ()


def take_spec(e: Expression, schema: Schema | None, problems: list,
              steps: Any = None) -> TakeSpec | None:
    """The settings of a ``core.take``, each checked; None when one is wrong."""
    def refuse(condition: str, message: str, fix: str | None = None) -> None:
        problems.append(Problem(condition, message, fix))

    calls = [m.word for m in e.of_class("calls")]
    if calls != ["once"]:
        refuse("TK26", "core.take works on its whole table: one call",
               "mod.calls.once() (grammar.md §6.3)")
    other = [m for m in e.modifiers if m.cls != "calls"]
    if other:
        refuse("TK26", f"core.take takes no mod.{other[0].cls}.{other[0].word}: its settings say "
                       f"what it does")
    bound = dict(e.bindings)
    unknown = [n for n in bound if n not in TAKE_SETTINGS]
    if unknown:
        refuse("RF3", f"core.take has no setting {unknown[0]!r}", f"its settings: {', '.join(TAKE_SETTINGS)}")
    pick = bound.get("table")
    if not isinstance(pick, Pick):
        refuse("R7", "core.take needs its table=, a pick: table=wf[\"p\"]")
        return None
    setting = {n: (s.value if isinstance(s, Literal) else s) for n, s in bound.items() if n != "table"}

    def names(name: str, allow_true: bool = False) -> tuple[str, ...] | None:
        v = setting.get(name)
        if v is None:
            return None
        if allow_true and v is True:
            return ()
        from .components import Key
        if isinstance(v, (str, Key)):
            v = [v]
        if isinstance(v, (list, tuple)):
            for x in v:                                      # key("tags", read=…): nest.md §A.1
                if isinstance(x, Key):
                    if not isinstance(x.of, str):
                        refuse("RF8", f"core.take's {name}= reads a column by name: key(\"tags\", read=…)")
                    elif x.read == "each":
                        refuse({"sort": "TK17", "distinct": "TK20"}.get(name, "RF8"),
                               f"read=\"each\" puts a row in several places, which a {name} can't: "
                               f"read=\"exact\" or \"set\"")
                    else:
                        reads[x.of] = x.read
            v = [x.of if isinstance(x, Key) else x for x in v]
        if not (isinstance(v, (list, tuple)) and v and all(isinstance(x, str) and x for x in v)):
            refuse("RF8", f"core.take's {name}= is a column's name or a list of them"
                          + (", or True" if allow_true else "") + f", not {v!r}")
            return None
        twice = sorted({x for x in v if list(v).count(x) > 1})
        if twice:
            refuse("TK24", f"core.take's {name}= names {twice[0]!r} twice")
            return None
        return tuple(v)

    reads: dict[str, str] = {}
    sort = names("sort") or ()
    desc = setting.get("descending")
    descending: frozenset[str] = frozenset()
    if desc is True:
        descending = frozenset(sort)
    elif desc not in (None, False):
        d = names("descending")
        if d is not None:
            bad = [x for x in d if x not in sort]
            if bad:
                refuse("TK13", f"descending= names {bad[0]!r}, which sort= doesn't",
                       f"sort={list(sort) + bad}")
            descending = frozenset(d)
    distinct = names("distinct", allow_true=True)
    undecided = setting.get("undecided", "drop")
    if undecided not in ("drop", "keep"):
        refuse("RF8", f"core.take's undecided= is \"drop\" or \"keep\", not {undecided!r}")
    sample, seed = setting.get("sample"), setting.get("seed")
    whole = lambda v: isinstance(v, int) and not isinstance(v, bool)  # noqa: E731
    if sample is not None:
        if not (whole(sample) and sample > 0):
            refuse("RF9", f"core.take's sample= is a whole number above 0, not {sample!r}")
        if seed is None:
            refuse("TK27", "core.take's sample= draws at random, so it needs seed=: the same inputs "
                           "then give the same rows (owner, 2026-11-30)", "seed=1")
        elif not whole(seed):
            refuse("RF9", f"core.take's seed= is a whole number, not {seed!r}")
        if schema is not None:
            from .plan import _rows_of
            exact = _rows_of((pick, schema)).exact
            if exact is not None and whole(sample) and sample > exact:
                refuse("TK27", f"core.take draws sample={sample} rows, and the table has {exact}")
    elif seed is not None:
        refuse("RF8", "core.take's seed= goes with sample=")
    lineage = setting.get("lineage") or ()
    if isinstance(lineage, str):
        lineage = (lineage,)
    if not (isinstance(lineage, (list, tuple)) and all(isinstance(s, str) and s for s in lineage)):
        refuse("RF8", f"core.take's lineage= is a step's name or a list of them, not {lineage!r}")
        lineage = ()
    lineage = tuple(lineage)
    if steps is not None:
        for s in lineage:
            if s not in steps:
                refuse("TK28", f"core.take's lineage= names {s!r}, which isn't an earlier step",
                       f"the steps: {', '.join(steps) or 'none'}")
    if schema is not None:
        out_names = _picked_names(pick, schema)
        for s in lineage:
            if f"{s}_row" in out_names:
                refuse("TK29", f"lineage={s!r} adds the column {s + '_row'!r}, which the table has",
                       "rename it first, or drop it")
        for kind, cols in (("sort", sort), ("distinct", distinct or ())):
            for c in cols:
                col = schema.column(c)
                if c not in out_names and schema.columns_known:    # unknown until it runs: checked then
                    refuse("TK23", f"core.take's {kind}= names {c!r}, which the table "
                                   f"{'picked ' if pick.columns is not None else ''}doesn't have",
                           f"its columns: {', '.join(out_names) or 'none'}")
                elif col is not None and col.type is not None and c not in reads:
                    why = _comparable(col.type, kind)
                    if why:
                        refuse({"sort": "TK16", "distinct": "TK20"}[kind] if "list" not in why
                               else {"sort": "TK17", "distinct": "TK20"}[kind], f"{c!r} {why}")
    if problems:
        return None
    return TakeSpec(pick, sort, descending, distinct, undecided, sample, seed, MappingProxyType(reads),
                    lineage)


def _picked_names(pick: Pick, schema: Schema) -> tuple[str, ...]:
    if pick.columns is None:
        return schema.names
    return (pick.columns,) if isinstance(pick.columns, str) else pick.columns


def _comparable(hint: Any, kind: str) -> str | None:
    parts = typing.get_args(hint) if typing.get_origin(hint) in (typing.Union, UnionType) else (hint,)
    parts = tuple(p for p in parts if p is not type(None))
    if any((typing.get_origin(p) or p) in (list, dict, tuple, set) for p in parts):
        return "holds lists or dicts, compared by key(…, read=…), which comes later"
    if kind == "sort" and len(parts) > 1 and not all(p in (int, float) for p in parts):
        return (f"holds {' and '.join(getattr(p, '__name__', str(p)) for p in parts)}, "
                f"which can't be sorted together")
    return None


def take_schema(spec: TakeSpec, schema: Schema) -> Schema:
    """TK25: the columns exactly; the rows exact for a position pick and a
    sort, at most the input's for a condition or a distinct."""
    from .plan import _rows_of
    names = _picked_names(spec.pick, schema)
    columns = tuple(schema.column(n) or Column(n) for n in names)
    rows = _rows_of((spec.pick, schema))
    if spec.sample is not None:
        rows = Rows.exactly(spec.sample) if rows.exact is not None else Rows(spec.sample, spec.sample)
    if spec.distinct is not None:
        rows = Rows(min(1, rows.at_least), rows.at_most)
    columns += tuple(Column(f"{s}_row", int, DECLARED) for s in spec.lineage)
    return Schema(columns, rows, schema.columns_known)


def assign_row_ids(keys: list[tuple], previous: Table | None) -> tuple[list[int], int]:
    """Each output row's id: the previous output's for the same row key (where
    it came from), else a new one; never two rows one id (identity.md §2)."""
    known = ({k: r for r, k in previous.lineage.keys.items()}
             if previous is not None and previous.lineage is not None else {})
    next_row = previous.next_row if previous is not None else 0
    ids, used = [], set()
    for k in keys:
        rid = known.get(k)
        if rid is None or rid in used:
            rid, next_row = next_row, next_row + 1
        used.add(rid)
        ids.append(rid)
    return ids, max([next_row, *[i + 1 for i in ids]])


def assign_column_ids(names: list[str], previous: Table | None) -> tuple[tuple[int, ...], int]:
    """Each output column's id: the previous output's for the same name, else new."""
    next_column = previous.next_column if previous is not None else 0
    out = []
    for name in names:
        if previous is not None and name in previous.names:
            out.append(previous.column_id(name))
        else:
            out.append(next_column)
            next_column += 1
    return tuple(out), next_column


class TakeFails(Exception):
    def __init__(self, problem: Problem) -> None:
        super().__init__(str(problem))
        self.problem = problem


def run_take(spec: TakeSpec, table: Table, table_id: str, previous: Table | None,
             warnings: list, inputs: Mapping[str, Table] | None = None) -> Table:
    """The rows and columns taken, sorted, made distinct: each cell its input
    cell, its state with it."""
    from .table import CellId, CellState, Lineage, Table
    import pandas as pd
    from .run import _key, _row_ids
    pick = spec.pick
    maybe: set[int] = set()
    if isinstance(pick.rows, Condition):
        taken = evaluate(pick.rows, table, list(table.row_ids), pick.step, inputs)
        if taken.failed:
            r, why = taken.failed[0]
            raise TakeFails(Problem("TK8", f"{pick.step!r} row {table.row_number(r)}: {why}"))
        if taken.undecided:
            first = ", ".join(str(table.row_number(r)) for r in taken.undecided[:5])
            n = len(taken.undecided)
            if spec.undecided == "keep":
                maybe = set(taken.undecided)
                keep = set(taken.kept) | maybe
                rows = [r for r in table.row_ids if r in keep]
                warnings.append(f"TK9: {n} row{'s' if n != 1 else ''} couldn't be decided (a gap) "
                                f"and {'were' if n != 1 else 'was'} kept, marked maybe: rows {first}")
            else:
                rows = list(taken.kept)
                warnings.append(f"TK9: {n} row{'s' if n != 1 else ''} of {pick.step!r} couldn't be "
                                f"decided (a gap) and {'were' if n != 1 else 'was'} dropped: rows {first}")
        else:
            rows = list(taken.kept)
    else:
        rows = _row_ids(pick, table)
    names = list(table.names if pick.columns is None else
                 ((pick.columns,) if isinstance(pick.columns, str) else pick.columns))

    def value(r: int, c: str) -> Any:
        from .table import CellId
        v = table.value(CellId(table.id, r, table.column_id(c)))
        read = spec.reads.get(c)
        if read is not None and isinstance(v, (list, tuple, set, dict)):   # the key as read
            items = list(v.items()) if isinstance(v, dict) else list(v)
            return tuple(sorted(items, key=repr) if read == "set" else items)
        return v

    if spec.sample is not None:                      # drawn after the pick, seeded (§G.2)
        import random
        if spec.sample > len(rows):
            raise TakeFails(Problem("TK27", f"core.take draws sample={spec.sample} rows, and the "
                                            f"table has {len(rows)}"))
        chosen = set(random.Random(spec.seed).sample(range(len(rows)), spec.sample))
        rows = [r for i, r in enumerate(rows) if i in chosen]          # in the table's order

    for c in reversed(spec.sort):                    # stable, so the last key first (TK14)
        present = [r for r in rows if not is_gap(value(r, c))]
        gaps = [r for r in rows if is_gap(value(r, c))]
        try:
            present.sort(key=lambda r: value(r, c), reverse=c in spec.descending)
        except TypeError:
            kinds = sorted({type(value(r, c)).__name__ for r in present})
            raise TakeFails(Problem("TK16", f"{c!r} holds {' and '.join(kinds)}, which can't be "
                                            f"sorted together (TF1)")) from None
        rows = present + gaps                        # gaps last, either way (TK15)
    if spec.distinct is not None:
        by = list(spec.distinct) or names
        seen, kept = set(), []
        for r in rows:
            k = tuple(_key(value(r, c)) for c in by)
            if k not in seen:
                seen.add(k)
                kept.append(r)
        rows = kept

    # ids: a row taken keeps its place's id across reruns (its row key: the input row)
    keys = [("row", r) for r in rows]
    ids, next_row = assign_row_ids(keys, previous)
    made = [f"{s}_row" for s in spec.lineage]
    column_ids, next_column = assign_column_ids(names + made, previous)
    data = table.data.loc[rows, names].copy() if rows else table.data.iloc[0:0][names].copy()
    data.index = pd.Index(ids, dtype="int64")
    if spec.lineage:                                 # lineage made data (copy)
        from .rows import traced
        given = dict(inputs or {})
        by_id = {t.id: t for t in given.values() if t is not None}
        for s, name in zip(spec.lineage, made):
            there = given.get(s)
            if there is None:
                raise TakeFails(Problem("TK28", f"core.take's lineage= names {s!r}, which isn't given"))
            numbers, unclear = [], 0
            for r in rows:
                found = traced(table, r, there.id, by_id)
                numbers.append(there.row_number(next(iter(found))) if len(found) == 1 else None)
                unclear += len(found) != 1
            data[name] = pd.array(numbers, dtype="Int64")
            if unclear:
                warnings.append(f"{name}: {unclear} row{'s' if unclear != 1 else ''} trace to no row "
                                f"of {s!r}, or several: a gap")
    states: dict[CellId, CellState] = {}
    for out_r, in_r in zip(ids, rows):
        for c, cid in zip(names, column_ids):
            src = CellId(table.id, in_r, table.column_id(c))
            if src in table.states:
                states[CellId(table_id, out_r, cid)] = table.states[src]
            if in_r in maybe:
                states[CellId(table_id, out_r, cid)] = CellState(
                    "maybe", "the condition couldn't be decided (a gap) (TK9)", (src,))
    lineage = Lineage(
        columns=MappingProxyType({**{cid: ((table.id, table.column_id(c), "row"),)
                                     for c, cid in zip(names, column_ids)},
                                  **{cid: () for cid in column_ids[len(names):]}}),
        rows=MappingProxyType(dict(zip(ids, rows))),
        all_rows=MappingProxyType({table.id: tuple(rows)}),
        keys=MappingProxyType(dict(zip(ids, keys))), rows_of=table.id)
    out = Table(table_id, data, tuple(column_ids), MappingProxyType({}), None,
                next_row, next_column, 0, lineage)
    return out.with_states(states) if states else out
