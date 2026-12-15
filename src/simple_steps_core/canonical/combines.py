"""The combines on the new core: tables made one (joins.md; owner,
2026-11-29, the canonical forms: "that's fine").

    core.append[mod.calls.once()](tables=[wf["a"], wf["b"]], columns="all")
    core.align[mod.calls.once()](left=wf["a"], right=wf["b"])
    core.join[mod.calls.once()](left=wf["a"], right=wf["b"], on="id",
                                how="inner", expect="one_to_one")
    core.cross[mod.calls.once()](left=wf["a"], right=wf["b"])

(``lookup``, the fifth, is an input modifier: run.py.)

**Each output row names its row on each side** (``Lineage.sides``), so a
table read twice (a self-join) is two sides, and each cell's lineage names
the cell it came from. A side with no match is **absent** (JN2, JN8).

**How two tables' rows relate** is answered by one function, :func:`relate`
(foundation 2): the same table; one made from the other, row by row; two
made from one origin; or, written, ids vouched for (``match_ids=True``).
Never by position (JN5).
"""

from __future__ import annotations

import typing
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType, UnionType
from typing import Any


from .components import Expression, Literal, Pick
from .conditions import Problem
from .rows import Condition, evaluate
from .types import Column, Rows, Schema, is_gap, union

SETTINGS = {
    "append": ("tables", "columns"),
    "align": ("left", "right", "match_ids"),
    "join": ("left", "right", "on", "how", "expect"),
    "cross": ("left", "right"),
}
HOW = ("inner", "left", "right", "outer")
EXPECT = ("one_to_one", "one_to_many", "many_to_one", "many_to_many")
CROSS_SAID = 1_000_000                       # JN17: a product past this is said


class CombineFails(Exception):
    def __init__(self, problem: Problem) -> None:
        super().__init__(str(problem))
        self.problem = problem


@dataclass(frozen=True)
class Spec:
    kind: str
    picks: tuple[Pick, ...]
    on: tuple[str, ...] = ()
    reads: tuple = ()                           # each key's reading, or None (nest.md §A.1)
    how: str = "inner"
    expect: str = "one_to_one"
    columns: str = "all"
    match_ids: bool = False


# ── the settings, checked (the expression conditions) ───────────────────────

def spec_of(e: Expression, schemas: Mapping[str, Schema], problems: list) -> Spec | None:
    kind = e.tool.name

    def refuse(condition: str, message: str, fix: str | None = None) -> None:
        problems.append(Problem(condition, message, fix))

    if [m.word for m in e.of_class("calls")] != ["once"]:
        refuse("TK26", f"core.{kind} works on its whole tables: one call", "mod.calls.once()")
    if any(m.cls != "calls" for m in e.modifiers):
        refuse("TK26", f"core.{kind} takes no modifiers but its call: its settings say what it does")
    bound = {n: (s.value if isinstance(s, Literal) else s) for n, s in e.bindings}
    unknown = [n for n in bound if n not in SETTINGS[kind]]
    if unknown:
        refuse("RF3", f"core.{kind} has no setting {unknown[0]!r}",
               f"its settings: {', '.join(SETTINGS[kind])}")
    if kind == "append":
        tables = bound.get("tables")
        if not (isinstance(tables, (list, tuple)) and tables and all(isinstance(t, Pick) for t in tables)):
            refuse("R7", "core.append needs tables=, a list of picks: tables=[wf[\"a\"], wf[\"b\"]]")
            return None
        picks = tuple(tables)
    else:
        missing = [n for n in ("left", "right") if not isinstance(bound.get(n), Pick)]
        if missing:
            refuse("R7", f"core.{kind} needs {missing[0]}=, a pick", f'{missing[0]}=wf["…"]')
            return None
        picks = (bound["left"], bound["right"])
    for p in picks:
        if p.step not in schemas:
            refuse("C2", f"no step {p.step!r} to read (the steps: {', '.join(sorted(schemas)) or 'none'})")
    if problems:
        return None
    sides = [_side_columns(p, schemas[p.step]) for p in picks]
    for p, cols in zip(picks, sides):
        missing = [n for n in _named(p) if n not in {c.name for c in cols}]
        if missing:
            refuse("C2", f"{p.step!r} has no column {missing[0]!r}")
    if problems:
        return None

    if kind == "append":
        columns = bound.get("columns", "all")
        if columns not in ("all", "shared"):
            refuse("RF8", f"core.append's columns= is \"all\" or \"shared\", not {columns!r}")
            return None
        return Spec(kind, picks, columns=columns)
    if kind == "align":
        match_ids = bound.get("match_ids", False)
        if match_ids not in (True, False):
            refuse("RF8", f"core.align's match_ids= is True or False, not {match_ids!r}")
        shared = sorted({c.name for c in sides[0]} & {c.name for c in sides[1]})
        if shared:
            refuse("JN6", f"both sides have a column {shared[0]!r}", "rename one first")
        return None if problems else Spec(kind, picks, match_ids=bool(match_ids))
    if kind == "cross":
        return Spec(kind, picks)

    # join
    on = bound.get("on")
    from .components import Key
    reads: dict[str, str] = {}
    if isinstance(on, (Key, list, tuple)):
        items = [on] if isinstance(on, Key) else list(on)
        for x in items:
            if isinstance(x, Key):
                if not isinstance(x.of, str) or x.read == "each":
                    refuse("JN14", "a join key reads a column by name, \"exact\" or \"set\" "
                                   "(\"each\" would match a row many ways: unnest first)")
                    return None
                reads[x.of] = x.read
        on = [x.of if isinstance(x, Key) else x for x in items]
    if on is None:
        refuse("JN7", "core.join's on= is written: no join on every shared column", 'on="id"')
        return None
    on = (on,) if isinstance(on, str) else tuple(on) if isinstance(on, (list, tuple)) else None
    if not on or not all(isinstance(k, str) and k for k in on):
        refuse("RF8", "core.join's on= is a column's name or a list of them")
        return None
    how, expect = bound.get("how", "inner"), bound.get("expect", "one_to_one")
    if how not in HOW:
        refuse("RF8", f"core.join's how= is {', '.join(map(repr, HOW))}, not {how!r}")
    if expect not in EXPECT:
        refuse("RF8", f"core.join's expect= is {', '.join(map(repr, EXPECT))}, not {expect!r}")
    for k in on:
        cols = [{c.name: c for c in side}.get(k) for side in sides]
        for p, c in zip(picks, cols):
            if c is None:
                refuse("C2", f"the key {k!r} isn't a column of {p.step!r}")
        if problems:
            continue
        types_ = [c.type for c in cols]
        if k in reads:
            continue                                   # read as written: lists are fine
        if any(_holds_lists(t) for t in types_):
            refuse("JN14", f"the key {k!r} holds lists, matched by key(…, read=…), which comes later")
        elif all(t is not None for t in types_) and not _keys_agree(*types_):
            refuse("JN11", f"the key {k!r} is {_name(types_[0])} on the left and "
                           f"{_name(types_[1])} on the right",
                   f"convert one: mod.input.convert, or a convert step")
    return None if problems else Spec(kind, picks, on=on, how=how, expect=expect,
                                      reads=tuple(reads.get(k) for k in on))


def _named(p: Pick) -> tuple[str, ...]:
    return () if p.columns is None else (p.columns,) if isinstance(p.columns, str) else p.columns


def _side_columns(p: Pick, schema: Schema) -> tuple[Column, ...]:
    if p.columns is None:
        return schema.columns
    return tuple(schema.column(n) or Column(n) for n in _named(p))


def _holds_lists(t: Any) -> bool:
    parts = typing.get_args(t) if typing.get_origin(t) in (typing.Union, UnionType) else (t,)
    return any((typing.get_origin(x) or x) in (list, dict, tuple, set) for x in parts)


def _keys_agree(a: Any, b: Any) -> bool:
    def kinds(t):
        parts = typing.get_args(t) if typing.get_origin(t) in (typing.Union, UnionType) else (t,)
        return {("number" if x in (int, float) else x) for x in parts if x is not type(None)}
    ka, kb = kinds(a), kinds(b)
    return not ka or not kb or bool(ka & kb)


def _name(t: Any) -> str:
    return getattr(t, "__name__", None) or str(t)


# ── the plan (JN22) ─────────────────────────────────────────────────────────

def schema_of_combine(spec: Spec, schemas: Mapping[str, Schema], warnings: list) -> Schema:
    """What a combine will hold. Its columns are known only when every
    side's are: a side not run yet (a source's columns come when it runs)
    leaves the combined columns unknown, never just the other side's."""
    out = _schema_of_combine(spec, schemas, warnings)
    if any(not schemas[p.step].columns_known for p in spec.picks if p.step in schemas):
        from dataclasses import replace
        out = replace(out, columns_known=False)
    return out


def _schema_of_combine(spec: Spec, schemas: Mapping[str, Schema], warnings: list) -> Schema:
    from .plan import _rows_of
    sides = [_side_columns(p, schemas[p.step]) for p in spec.picks]
    rows = [_rows_of((p, schemas[p.step])) for p in spec.picks]
    if spec.kind == "append":
        names = _append_names(spec, [[c.name for c in s] for s in sides])
        cols = []
        for n in names:
            found = [{c.name: c for c in s}.get(n) for s in sides]
            hints = {c.type for c in found if c is not None}
            lacking = any(c is None for c in found)
            known = all(c is not None and c.type is not None for c in found if c is not None)
            hint = union(hints) if known else None
            if known and len({h for h in hints if h is not None}) > 1:
                warnings.append(f"JN4: {n!r} holds {' and '.join(sorted(_name(h) for h in hints))} "
                                f"across the tables: mixed")
            cols.append(Column(n, hint, "observed" if hint is not None else "unknown",
                               None if lacking else _gaps(found)))
        total = Rows(sum(r.at_least for r in rows),
                     None if any(r.at_most is None for r in rows) else sum(r.at_most for r in rows))
        return Schema(tuple(cols), total)
    left, right = sides
    if spec.kind == "align":
        cols = [_loose(c) for c in left] + [_loose(c) for c in right]
        return Schema(tuple(cols), rows[0])
    if spec.kind == "cross":
        names = _suffixed([c.name for c in left], [c.name for c in right], ())
        cols = [_renamed(c, n) for c, n in zip(list(left) + list(right), names)]
        n = (rows[0].exact * rows[1].exact if rows[0].exact is not None and rows[1].exact is not None
             else None)
        if n is not None and n > CROSS_SAID:
            warnings.append(f"JN17: the cross product has {n:,} rows")
        at_most = (None if rows[0].at_most is None or rows[1].at_most is None
                   else rows[0].at_most * rows[1].at_most)
        return Schema(tuple(cols), Rows(rows[0].at_least * rows[1].at_least, at_most))
    # join
    keys = [next(c for c in left if c.name == k) for k in spec.on]
    rkeys = {k: next(c for c in right if c.name == k) for k in spec.on}
    key_cols = [Column(k.name, union({k.type, rkeys[k.name].type}) if k.type and rkeys[k.name].type
                       else None, "observed" if k.type and rkeys[k.name].type else "unknown")
                for k in keys]
    lo = [c for c in left if c.name not in spec.on]
    ro = [c for c in right if c.name not in spec.on]
    names = _suffixed([c.name for c in lo], [c.name for c in ro], spec.on)
    cols = key_cols + [_loose(_renamed(c, n)) for c, n in zip(lo + ro, names)]
    nl, nr = rows
    prod = None if nl.at_most is None or nr.at_most is None else nl.at_most * nr.at_most
    one = spec.expect == "one_to_one"
    if prod is None:
        hi = None
    elif one:                                          # each key at most once a side
        hi = {"inner": min(nl.at_most, nr.at_most), "left": nl.at_most, "right": nr.at_most,
              "outer": nl.at_most + nr.at_most}[spec.how]
    else:                                              # every match, and the unmatched kept
        hi = {"inner": prod, "left": prod + nl.at_most, "right": prod + nr.at_most,
              "outer": prod + nl.at_most + nr.at_most}[spec.how]
    lo = {"inner": 0, "left": nl.at_least, "right": nr.at_least,
          "outer": max(nl.at_least, nr.at_least)}[spec.how]
    bound = Rows(lo, hi)
    return Schema(tuple(cols), bound)


def _append_names(spec: Spec, sides: list[list[str]]) -> list[str]:
    if spec.columns == "shared":
        return [n for n in sides[0] if all(n in s for s in sides[1:])]
    out: list[str] = []
    for s in sides:
        out += [n for n in s if n not in out]
    return out


def _suffixed(left: list[str], right: list[str], keys: tuple[str, ...]) -> list[str]:
    """JN12: a name on both sides gets ``_left`` and ``_right``."""
    shared = set(left) & set(right)
    return ([f"{n}_left" if n in shared else n for n in left]
            + [f"{n}_right" if n in shared else n for n in right])


def _renamed(c: Column, name: str) -> Column:
    return Column(name, c.type, c.certainty, c.gaps)


def _loose(c: Column) -> Column:
    """A side's column, which may be absent where the side has no match."""
    return Column(c.name, c.type, c.certainty, None)


def _gaps(found: list) -> bool | None:
    gs = [c.gaps for c in found if c is not None]
    return None if None in gs else any(gs)


# ── how two tables' rows relate (foundation 2) ──────────────────────────────

def relate(a: Table, b: Table, match_ids: bool = False,
           tables: Mapping[str, Table] | None = None) -> dict[int, int] | None:
    """For each row of *a*, the row of *b* that is the same row, as core
    recorded it: the same table; *b* made from *a* row by row (or *a* from
    *b*); both made from one origin; or, written, the same ids. None when
    nothing says how they relate."""
    from .table import Table
    if a.id == b.id:
        return {r: r for r in a.row_ids}

    def back(t: Table) -> dict[int, int] | None:
        if t.lineage is None or t.lineage.rows_of is None:
            return None
        return dict(t.lineage.rows)

    rb, ra = back(b), back(a)
    if rb is not None and b.lineage.rows_of == a.id:            # b made from a
        return _one_to_one({x: y for y, x in rb.items()}, set(b.row_ids))
    if ra is not None and a.lineage.rows_of == b.id:            # a made from b
        return {x: y for x, y in ra.items() if b.row_number(y) is not None}
    if ra is not None and rb is not None and a.lineage.rows_of == b.lineage.rows_of:
        origin_b = _one_to_one({o: r for r, o in rb.items()}, set(b.row_ids))
        return {r: origin_b[o] for r, o in ra.items() if o in origin_b}
    if tables is not None:                                       # back through any chain, sides too
        found = _through_ancestry(a, b, {t.id: t for t in tables.values() if t is not None})
        if found is not None:
            return found
    if match_ids:
        return {r: r for r in a.row_ids if b.row_number(r) is not None}
    return None


def _ancestry(t: Table, by_id: Mapping[str, Table]) -> dict[str, dict[int, int]]:
    """Each table *t*'s rows came from, nearest first, with each of t's rows'
    row there: through each input row (``rows_of``) and each side of a
    combine, as lineage records them."""
    out = {t.id: {r: r for r in t.row_ids}}
    queue = [t]
    while queue:
        here = queue.pop(0)
        if here.lineage is None:
            continue
        mine = out[here.id]
        steps = []
        if here.lineage.rows_of is not None:
            steps.append((here.lineage.rows_of, dict(here.lineage.rows)))
        steps += [(tid, dict(m)) for tid, m in here.lineage.sides]
        for tid, back in steps:
            if tid in out or tid not in by_id:
                continue
            out[tid] = {r: back[x] for r, x in mine.items() if x in back}
            queue.append(by_id[tid])
    return out


def _through_ancestry(a: Table, b: Table, by_id: Mapping[str, Table]) -> dict[int, int] | None:
    """a's rows paired with b's where both came from the same row of a table
    both came from, one to one; None when they share none."""
    by_id = {**by_id, a.id: a, b.id: b}
    up_a, up_b = _ancestry(a, by_id), _ancestry(b, by_id)
    for tid, ma in up_a.items():
        if tid not in up_b:
            continue
        from collections import Counter
        mb = up_b[tid]
        times_a, times_b = Counter(ma.values()), Counter(mb.values())
        once_a = {x for x, n in times_a.items() if n == 1}
        once_b = {x: r for r, x in mb.items() if times_b[x] == 1}
        pairs = {r: once_b[x] for r, x in ma.items() if x in once_a and x in once_b}
        if pairs:
            return pairs
    return None


def _one_to_one(m: dict[int, int], present: set[int]) -> dict[int, int]:
    """Keep only pairs that are one to one (an expanded row has several:
    those aren't the same row)."""
    counts: dict[int, int] = {}
    for y in m.values():
        counts[y] = counts.get(y, 0) + 1
    return {x: y for x, y in m.items() if y in present}


# ── running ─────────────────────────────────────────────────────────────────

def run_combine(spec: Spec, inputs: Mapping[str, Table], schema: Schema, table_id: str,
                previous: Table | None, warnings: list) -> Table:
    tables = [inputs[p.step] for p in spec.picks]
    rows = [_taken(p, t, warnings, inputs) for p, t in zip(spec.picks, tables)]
    names = [list(t.names) if p.columns is None else list(_named(p)) for p, t in zip(spec.picks, tables)]
    out_rows: list[list[int | None]] = []         # per output row: its row on each side
    keys: list[tuple] = []
    if spec.kind == "append":
        for i, rs in enumerate(rows):
            for r in rs:
                out_rows.append([r if j == i else None for j in range(len(tables))])
                keys.append(("append", i, r))
        sources = {n: [(i, n) for i, ns in enumerate(names) if n in ns] for n in schema.names}
    elif spec.kind == "align":
        m = relate(tables[0], tables[1], spec.match_ids, inputs)
        if m is None:
            raise CombineFails(Problem(
                "JN5", f"nothing says how {spec.picks[0].step!r}'s and {spec.picks[1].step!r}'s rows "
                       f"go together: they don't come from one origin",
                "join them by a key, or write match_ids=True if their ids are the same rows"))
        right = set(rows[1])
        for r in rows[0]:
            partner = m.get(r)
            out_rows.append([r, partner if partner in right else None])
            keys.append(("align", r))
        sources = {**{n: [(0, n)] for n in names[0]}, **{n: [(1, n)] for n in names[1]}}
    elif spec.kind == "cross":
        for l in rows[0]:
            for r in rows[1]:
                out_rows.append([l, r])
                keys.append(("cross", l, r))
        out = _suffixed(names[0], names[1], ())
        sources = {o: [(0 if i < len(names[0]) else 1, n)]
                   for i, (o, n) in enumerate(zip(out, names[0] + names[1]))}
    else:
        out_rows, keys = _join_rows(spec, tables, rows, warnings)
        lo = [n for n in names[0] if n not in spec.on]
        ro = [n for n in names[1] if n not in spec.on]
        out = _suffixed(lo, ro, spec.on)
        sources = {**{k: [(0, k), (1, k)] for k in spec.on},
                   **{o: [(0 if i < len(lo) else 1, n)] for i, (o, n) in enumerate(zip(out, lo + ro))}}
    return _build(table_id, previous, schema.names, sources, tables, out_rows, keys)


def _taken(p: Pick, t: Table, warnings: list, inputs: Mapping[str, Table] | None = None) -> list[int]:
    from .run import _row_ids
    if not isinstance(p.rows, Condition):
        return _row_ids(p, t)
    taken = evaluate(p.rows, t, list(t.row_ids), p.step, inputs)
    if taken.failed:
        r, why = taken.failed[0]
        raise CombineFails(Problem("TK8", f"{p.step!r} row {t.row_number(r)}: {why}"))
    if taken.undecided:
        n = len(taken.undecided)
        warnings.append(f"TK9: {n} row{'s' if n != 1 else ''} of {p.step!r} couldn't be decided "
                        f"(a gap) and {'were' if n != 1 else 'was'} dropped")
    return list(taken.kept)


def _join_rows(spec: Spec, tables: list[Table], rows: list[list[int]], warnings: list):
    from .table import CellId, Table
    from .run import _key
    left, right = tables

    shown: dict[tuple, Any] = {}

    def key_of(t: Table, r: int) -> tuple | None:
        from .table import CellId
        vals = [t.value(CellId(t.id, r, t.column_id(k))) for k in spec.on]
        if any(is_gap(v) for v in vals):
            return None                                   # JN10: a missing key matches nothing
        # a number matches a number of the same value (2 and 2.0: JN11's one kind)
        from .run import read_key
        k = tuple(read_key(v, read) if read else
                  ("number", float(v)) if isinstance(v, (int, float)) and not isinstance(v, bool)
                  else _key(v) for v, read in zip(vals, spec.reads or [None] * len(vals)))
        shown.setdefault(k, vals[0] if len(vals) == 1 else tuple(vals))
        return k

    lk = {r: key_of(left, r) for r in rows[0]}
    rk = {r: key_of(right, r) for r in rows[1]}
    by_key: dict[tuple, list[int]] = {}
    for r, k in rk.items():
        if k is not None:
            by_key.setdefault(k, []).append(r)
    left_count: dict[tuple, int] = {}
    for k in lk.values():
        if k is not None:
            left_count[k] = left_count.get(k, 0) + 1
    # JN9: one key at most once on a side unless the relationship is written
    many_left = spec.expect in ("many_to_one", "many_to_many")
    many_right = spec.expect in ("one_to_many", "many_to_many")
    for side, counts, allowed in (("left", left_count, many_left),
                                  ("right", {k: len(v) for k, v in by_key.items()}, many_right)):
        repeated = [(k, n) for k, n in counts.items() if n > 1]
        if repeated and not allowed:
            k, n = repeated[0]
            raise CombineFails(Problem(
                "JN9", f"the key {shown[k]!r} is on the {side} {n} times, and core.join expects each "
                       f"key at most once ({spec.expect})",
                'write the relationship: expect="one_to_many", "many_to_one" or "many_to_many"'))
    missing = sum(1 for k in list(lk.values()) + list(rk.values()) if k is None)
    if missing:                                  # JN10: matched nothing, and said
        warnings.append(f"JN10: {missing} row{'s' if missing != 1 else ''} had a missing key, "
                        f"which matches nothing: {'kept, unmatched' if spec.how != 'inner' else 'dropped'}"
                        f" by how={spec.how!r}")
    out, keys, matched_right = [], [], set()
    for l in rows[0]:
        k = lk[l]
        partners = by_key.get(k, []) if k is not None else []
        if partners:
            for r in partners:
                out.append([l, r])
                keys.append(("join", l, r))
                matched_right.add(r)
        elif spec.how in ("left", "outer"):
            out.append([l, None])
            keys.append(("join", l, None))
    if spec.how in ("right", "outer"):
        for r in rows[1]:
            if r not in matched_right:
                out.append([None, r])
                keys.append(("join", None, r))
    if spec.how == "right":                          # the right's order, matched rows in place
        order = {r: i for i, r in enumerate(rows[1])}
        pairs = sorted(zip(out, keys), key=lambda p: order[p[0][1]])
        out, keys = [p[0] for p in pairs], [p[1] for p in pairs]
    return out, keys


def _build(table_id: str, previous: Table | None, names: tuple[str, ...],
           sources: dict[str, list[tuple[int, str]]], tables: list[Table],
           out_rows: list[list[int | None]], keys: list[tuple]) -> Table:
    from .table import CellId, CellState, Lineage, Table
    import pandas as pd
    from .core_tools import assign_column_ids, assign_row_ids
    from .run import _series
    ids, next_row = assign_row_ids(keys, previous)
    column_ids, next_column = assign_column_ids(list(names), previous)
    data = pd.DataFrame(index=pd.RangeIndex(len(out_rows)))
    states: dict[CellId, CellState] = {}
    for name, cid in zip(names, column_ids):
        values = []
        for i, sides in enumerate(out_rows):
            v = None
            for side, src in sources[name]:
                r = sides[side]
                if r is not None:
                    t = tables[side]
                    cell = CellId(t.id, r, t.column_id(src))
                    v = t.value(cell)
                    if cell in t.states:
                        states[CellId(table_id, ids[i], cid)] = t.states[cell]
                    break
            values.append(None if is_gap(v) else v)
        whole = [sides[sources[name][0][0]] for sides in out_rows] if len(sources[name]) == 1 else None
        if whole and None not in whole:                    # one side's cells, every row: its dtype
            side, src = sources[name][0]
            data[name] = tables[side].data.loc[whole, src].reset_index(drop=True)
        else:
            data[name] = _series(values)
    data.index = pd.Index(ids, dtype="int64")
    sides = tuple((t.id, MappingProxyType({ids[i]: rs[j] for i, rs in enumerate(out_rows)
                                           if rs[j] is not None}))
                  for j, t in enumerate(tables))
    lineage = Lineage(
        columns=MappingProxyType({cid: tuple((tables[side].id, tables[side].column_id(src), ("side", side))
                                             for side, src in sources[name])
                                  for name, cid in zip(names, column_ids)}),
        keys=MappingProxyType(dict(zip(ids, keys))), sides=sides)
    out = Table(table_id, data, tuple(column_ids), MappingProxyType({}), None,
                next_row, next_column, 0, lineage)
    return out.with_states(states) if states else out
