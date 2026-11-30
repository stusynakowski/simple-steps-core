"""Core's other table tools as steps (canonical.md §6.1; owner, 2026-11-29):
rename, convert, nest, unnest, pivot, unpivot, fill. Each against its page:
tidy.md and names.md (rename), convert.md, nest.md, expand.md and widen.md
(unnest), pivot-fill-columns.md (pivot, unpivot, fill).

Every one is one call over its whole table (TK26), its settings checked
when declared (the expression conditions), its output's schema stated
before the run (foundation 4), each output cell's lineage naming the cells
it came from (hook 7), and each output row keyed by where it came from, so
a rerun keeps its ids (identity.md §2).
"""

from __future__ import annotations

import typing
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any


from .components import Expression, Literal, Pick
from .conditions import Problem
from .types import GAP, Column, Rows, Schema, is_gap, type_of, union

SETTINGS = {
    "rename": ("table", "to"),
    "convert": ("table", "to", "round", "strict", "lossy", "nonzero", "format"),
    "nest": ("table", "columns", "into", "by"),
    "unnest": ("table", "column", "into"),
    "pivot": ("table", "rows", "names_from", "values_from", "names", "prefix", "agg", "missing_name"),
    "unpivot": ("table", "keep", "names_to", "values_to"),
    "fill": ("table", "columns", "direction", "by", "limit", "only"),
}
TYPES = {"int": int, "float": float, "str": str, "bool": bool}
MANY_NAMES = 50                                   # PV7: past this, names are probably values


class StepFails(Exception):
    def __init__(self, problem: Problem) -> None:
        super().__init__(str(problem))
        self.problem = problem


@dataclass(frozen=True)
class Spec:
    kind: str
    pick: Pick
    settings: Mapping[str, Any] = field(default_factory=dict)


# ── the settings, checked ───────────────────────────────────────────────────

def spec_of(e: Expression, schemas: Mapping[str, Schema], problems: list) -> Spec | None:
    kind = e.tool.name

    def refuse(condition: str, message: str, fix: str | None = None) -> None:
        problems.append(Problem(condition, message, fix))

    if [m.word for m in e.of_class("calls")] != ["once"]:
        refuse("TK26", f"core.{kind} works on its whole table: one call", "mod.calls.once()")
    if any(m.cls != "calls" for m in e.modifiers):
        refuse("TK26", f"core.{kind} takes no modifiers but its call: its settings say what it does")
    bound = {n: (s.value if isinstance(s, Literal) else s) for n, s in e.bindings}
    unknown = [n for n in bound if n not in SETTINGS[kind]]
    if unknown:
        refuse("RF3", f"core.{kind} has no setting {unknown[0]!r}",
               f"its settings: {', '.join(SETTINGS[kind])}")
    pick = bound.get("table")
    if not isinstance(pick, Pick):
        refuse("R7", f"core.{kind} needs its table=, a pick", 'table=wf["p"]')
        return None
    if pick.step not in schemas:
        refuse("C2", f"no step {pick.step!r} to read (the steps: {', '.join(sorted(schemas)) or 'none'})")
        return None
    if problems:
        return None
    schema = schemas[pick.step]
    names = _names(pick, schema)
    s = {k: v for k, v in bound.items() if k != "table"}

    def columns(setting: str, required: bool = False, one: bool = False) -> tuple[str, ...] | None:
        v = s.get(setting)
        if v is None:
            if required:
                refuse("R7", f"core.{kind} needs {setting}=")
            return None
        v = (v,) if isinstance(v, str) else tuple(v) if isinstance(v, (list, tuple)) else None
        if not v or not all(isinstance(x, str) and x for x in v) or (one and len(v) != 1):
            refuse("RF8", f"core.{kind}'s {setting}= is a column's name"
                          + ("" if one else " or a list of them"))
            return None
        missing = [x for x in v if x not in names]
        if missing and schema.columns_known:
            refuse("C2", f"core.{kind}'s {setting}= names {missing[0]!r}, which the table doesn't have",
                   f"its columns: {', '.join(names) or 'none'}")
            return None
        twice = sorted({x for x in v if v.count(x) > 1})
        if twice:
            refuse("TK24", f"core.{kind}'s {setting}= names {twice[0]!r} twice")
            return None
        return v

    out: dict[str, Any] = {}
    if kind == "rename":
        to = s.get("to")
        if not (isinstance(to, dict) and to and all(isinstance(k, str) and isinstance(v, str) and v
                                                    for k, v in to.items())):
            refuse("RF8", "core.rename's to= is a dict, old name: new name", 'to={"t": "temp"}')
            return None
        missing = [k for k in to if k not in names]
        if missing and schema.columns_known:          # not known until it runs: checked then
            refuse("RP5", f"core.rename names {missing[0]!r}, which the table doesn't have",
                   f"its columns: {', '.join(names)}")
            return None
        after = [to.get(n, n) for n in names]
        clash = sorted({n for n in after if after.count(n) > 1})
        if clash:
            refuse("RP5", f"core.rename gives two columns the name {clash[0]!r}", "rename one otherwise")
        if any(v.startswith("#") for v in to.values()):
            refuse("RF8", "a column's name never starts with '#' (tidy.md T1)")
        out["to"] = dict(to)
    elif kind == "convert":
        to = s.get("to")
        if not (isinstance(to, dict) and to):
            refuse("RF8", "core.convert's to= is a dict, column: type", 'to={"age": int}')
            return None
        missing = [k for k in to if k not in names]
        if missing and schema.columns_known:          # not known until it runs: checked then
            refuse("C2", f"core.convert names {missing[0]!r}, which the table doesn't have")
        bad = [v for v in to.values() if v not in TYPES.values()]
        if bad:
            refuse("CV15", f"core.convert converts to int, float, str or bool, not {bad[0]!r}")
        if s.get("round") not in (None, "nearest", "down", "up"):
            refuse("RF8", "convert's round= is \"nearest\", \"down\" or \"up\"")
        for flag in ("strict", "lossy", "nonzero"):
            if s.get(flag) not in (None, True, False):
                refuse("RF8", f"convert's {flag}= is True or False")
        if s.get("format") not in (None, "json"):
            refuse("RF8", "convert's format= is \"json\" (more formats later: convert.md §E)")
        out.update({k: s.get(k) for k in ("round", "strict", "lossy", "nonzero", "format")})
        out["to"] = dict(to)
    elif kind == "nest":
        cols = columns("columns", required=True)
        by = columns("by")
        into = s.get("into")
        if by is None and not (isinstance(into, str) and into):
            refuse("R7", "core.nest of a row's columns needs into=, the new column's name",
                   'into="info"')
        if by is not None and into is not None:
            refuse("RF8", "core.nest by= nests rows into lists, each column under its own name: "
                          "into= is for a row's columns")
        if cols and by and set(cols) & set(by):
            refuse("RF8", "a column is nested, or a key: not both")
        if cols and by:
            left = [n for n in names if n not in cols and n not in by]
            if left:                       # NS23: nothing assumed about a column with no one value
                refuse("NS23", f"{', '.join(map(repr, left))} {'is' if len(left) == 1 else 'are'} neither "
                               f"nested nor a key: one row per group has no one value for "
                               f"{'it' if len(left) == 1 else 'them'}",
                       f"nest {'it' if len(left) == 1 else 'them'} (columns={list(cols) + left}), make "
                       f"{'it' if len(left) == 1 else 'them'} a key, or pick only the columns wanted: "
                       f"table=wf[{pick.step!r}][{list(by) + list(cols)}]")
        out.update(columns=cols, by=by, into=into)
    elif kind == "unnest":
        col = columns("column", required=True, one=True)
        into = s.get("into", "rows")
        if into not in ("rows", "columns"):
            refuse("RF8", "core.unnest's into= is \"rows\" or \"columns\"")
        out.update(column=col[0] if col else None, into=into)
    elif kind == "pivot":
        rows = columns("rows", required=True)
        frm = columns("names_from", required=True, one=True)
        values = columns("values_from", required=True)
        declared = s.get("names")
        if declared is not None and not (isinstance(declared, (list, tuple)) and declared
                                         and all(isinstance(x, str) for x in declared)):
            refuse("RF8", "pivot's names= declares the names, a list of text")
        if s.get("agg") not in (None, "list", "first", "last"):
            refuse("RP0" if callable(s.get("agg")) else "RF8",
                   "pivot's agg= is \"list\", \"first\" or \"last\" (a tool: later)")
        if s.get("missing_name") not in (None, "drop", "keep"):
            refuse("RF8", "pivot's missing_name= is \"drop\" or \"keep\"")
        if s.get("prefix") is not None and not isinstance(s.get("prefix"), str):
            refuse("RF8", "pivot's prefix= is text")
        if rows and frm and values and (set(rows) & set(values) or frm[0] in set(rows) | set(values)):
            refuse("RF8", "pivot's rows=, names_from= and values_from= name different columns")
        out.update(rows=rows, names_from=frm[0] if frm else None, values_from=values,
                   names=tuple(declared) if declared else None, prefix=s.get("prefix") or "",
                   agg=s.get("agg"), missing_name=s.get("missing_name") or "drop")
    elif kind == "unpivot":
        keep = columns("keep") or ()
        names_to, values_to = s.get("names_to", "name"), s.get("values_to", "value")
        for setting, v in (("names_to", names_to), ("values_to", values_to)):
            if not (isinstance(v, str) and v):
                refuse("RF8", f"unpivot's {setting}= is a column's name")
        if names_to == values_to:
            refuse("RF8", "unpivot's names_to= and values_to= are two names")
        if not [n for n in names if n not in keep]:
            refuse("RF8", "unpivot has no column to unpivot: every column is kept")
        out.update(keep=keep, names_to=names_to, values_to=values_to)
    else:                                                     # fill
        cols = columns("columns") or tuple(names)
        by = columns("by") or ()
        direction = s.get("direction", "down")
        if direction not in ("down", "up"):
            refuse("RF8", "fill's direction= is \"down\" or \"up\"")
        limit = s.get("limit")
        if limit is not None and not (isinstance(limit, int) and not isinstance(limit, bool) and limit > 0):
            refuse("RF9", "fill's limit= is a whole number above 0")
        if s.get("only") not in (None, "absent"):
            refuse("RF8", "fill's only= is \"absent\" (a None then stays a value)")
        out.update(columns=cols, by=by, direction=direction, limit=limit, only=s.get("only"))
    return None if problems else Spec(kind, pick, MappingProxyType(out))


def _names(pick: Pick, schema: Schema) -> tuple[str, ...]:
    if pick.columns is None:
        return schema.names
    return (pick.columns,) if isinstance(pick.columns, str) else pick.columns


# ── the plan ────────────────────────────────────────────────────────────────

def schema_of_step(spec: Spec, schemas: Mapping[str, Schema], warnings: list) -> Schema:
    from .plan import _rows_of
    schema = schemas[spec.pick.step]
    names = _names(spec.pick, schema)
    cols = {n: (schema.column(n) or Column(n)) for n in names}
    rows = _rows_of((spec.pick, schema))
    s = spec.settings
    if spec.kind == "rename":
        return Schema(tuple(_as(cols[n], s["to"].get(n, n)) for n in names), rows, schema.columns_known)
    if spec.kind == "convert":
        out = []
        for n in names:
            c = cols[n]
            out.append(Column(n, s["to"][n], "declared", None) if n in s["to"] else c)
        return Schema(tuple(out), rows, schema.columns_known)
    if spec.kind == "nest":
        if s["by"] is None:                                   # a row's columns into a dict
            kept = [cols[n] for n in names if n not in s["columns"]]
            into = _free(s["into"], [c.name for c in kept], warnings)
            return Schema(tuple(kept) + (Column(into, dict, "declared", False),), rows)
        keys = [cols[n] for n in s["by"]]
        nested = [Column(n, (list[cols[n].type | None] if cols[n].gaps is not False else list[cols[n].type])
                         if cols[n].type is not None else list, "declared", False)
                  for n in s["columns"]]
        return Schema(tuple(keys + nested), Rows(min(1, rows.at_least), rows.at_most))
    if spec.kind == "unnest":
        c = cols[s["column"]]
        kept = [cols[n] for n in names if n != s["column"]]
        hint = c.type
        origin = typing.get_origin(hint) or hint
        if s["into"] == "rows":
            item = None
            if origin is list and typing.get_args(hint):
                item = typing.get_args(hint)[0]
            mapping = isinstance(origin, type) and issubclass(origin, dict)
            out = kept + ([Column("key")] if mapping else []) + [Column(s["column"], item,
                                                                         "declared" if item else "unknown")]
            return Schema(tuple(_free_columns(out, warnings)), Rows(rows.at_least, None))
        from .plan import _record_fields
        fields = _record_fields(hint) if isinstance(hint, type) else None
        if fields:
            return Schema(tuple(kept) + tuple(Column(f, t, "declared") for f, t in fields.items()), rows)
        return Schema(tuple(kept), rows, columns_known=False)
    if spec.kind == "pivot":
        keys = [cols[n] for n in s["rows"]]
        value_cols = [cols[n] for n in s["values_from"]]
        out_rows = Rows(min(1, rows.at_least), rows.at_most)
        if s["names"] is None:
            return Schema(tuple(keys), out_rows, columns_known=False)       # PV8: by running
        out = list(keys)
        for name in s["names"]:
            for v in value_cols:
                label = s["prefix"] + name if len(value_cols) == 1 else f"{v.name}_{s['prefix']}{name}"
                hint = (list[v.type] if v.type is not None else list) if s["agg"] == "list" else v.type
                out.append(Column(label, hint, "declared" if hint is not None else "unknown"))
        return Schema(tuple(out), out_rows)
    if spec.kind == "unpivot":
        keep = [cols[n] for n in s["keep"]]
        melted = [cols[n] for n in names if n not in s["keep"]]
        hints = {c.type for c in melted}
        hint = union(hints) if None not in hints else None
        if len({h for h in hints if h is not None}) > 1:
            warnings.append(f"UP3: the values hold {' and '.join(sorted(getattr(h, '__name__', str(h)) for h in hints if h))}: mixed")
        taken = [c.name for c in keep]
        names_to = _free(s["names_to"], taken, warnings)
        values_to = _free(s["values_to"], taken + [names_to], warnings)
        k = len(melted)
        n_rows = Rows(rows.at_least * k, None if rows.at_most is None else rows.at_most * k)
        return Schema(tuple(keep) + (Column(names_to, str, "declared", False),
                                     Column(values_to, hint, "observed" if hint else "unknown")), n_rows)
    # fill
    return Schema(tuple(cols[n] if n not in s["columns"] else Column(n, cols[n].type, cols[n].certainty, None)
                        for n in names), rows, schema.columns_known)


def _as(c: Column, name: str) -> Column:
    return Column(name, c.type, c.certainty, c.gaps)


def _free(name: str, taken: list[str], warnings: list) -> str:
    """R26: a name a kept column has is suffixed, and said."""
    out, n = name, 1
    while out in taken:
        out, n = f"{name}_{n}", n + 1
    if out != name:
        warnings.append(f"R26: {name!r} is named {out!r}, since a kept column has that name")
    return out


def _free_columns(cols: list[Column], warnings: list) -> list[Column]:
    seen: list[str] = []
    out = []
    for c in cols:
        name = _free(c.name, seen, warnings)
        seen.append(name)
        out.append(_as(c, name))
    return out


# ── running ─────────────────────────────────────────────────────────────────

@dataclass
class _Out:
    """An output being made: per output row, its key and its input row(s);
    per column, its values, states and where its cells came from."""

    names: list[str] = field(default_factory=list)
    values: dict[str, list] = field(default_factory=dict)
    states: dict[tuple[int, str], CellState] = field(default_factory=dict)
    keys: list[tuple] = field(default_factory=list)
    rows: list[int | None] = field(default_factory=list)          # the input row, scope "row"
    lineage: dict[str, list] = field(default_factory=dict)        # column → [(column id, scope)]
    groups: list[tuple[int, ...]] = field(default_factory=list)   # per output row, scope "group"
    per_cell: dict[str, dict[int, tuple[int, ...]]] = field(default_factory=dict)
    #: a column that only copies an input column's cells: (its name there, the
    #: input row each output row's value is), so its dtype is kept exactly
    copies: dict[str, tuple[str, list]] = field(default_factory=dict)

    def column(self, name: str, came_from: list) -> None:
        self.names.append(name)
        self.values[name] = []
        self.lineage[name] = came_from


def run_step(spec: Spec, inputs: Mapping[str, Table], schema: Schema, table_id: str,
             previous: Table | None, warnings: list) -> Table:
    from .combines import _taken
    t = inputs[spec.pick.step]
    rows = _taken(spec.pick, t, warnings, inputs)
    names = list(t.names if spec.pick.columns is None else _names(spec.pick, _schema_names(t)))
    run = {"rename": _rename, "convert": _convert, "nest": _nest, "unnest": _unnest,
           "pivot": _pivot, "unpivot": _unpivot, "fill": _fill}[spec.kind]
    out = run(spec, t, rows, names, schema, warnings)
    return _make(out, t, table_id, previous)


def _schema_names(t: Table) -> Schema:
    return Schema(tuple(Column(n) for n in t.names))


def _value(t: Table, r: int, name: str) -> Any:
    from .table import CellId
    return t.value(CellId(t.id, r, t.column_id(name)))


def _state(t: Table, r: int, name: str) -> CellState | None:
    from .table import CellId
    return t.states.get(CellId(t.id, r, t.column_id(name)))


def _copy_row(out: _Out, t: Table, r: int, names: list[str], as_names: list[str] | None = None) -> None:
    i = len(out.keys) - 1
    for n, a in zip(names, as_names or names):
        src, copied = out.copies.setdefault(a, (n, []))
        copied.append(r if src == n else None)
        v = _value(t, r, n)
        out.values[a].append(None if is_gap(v) else v)
        st = _state(t, r, n)
        if st is not None:
            out.states[(i, a)] = st


def _rename(spec, t, rows, names, schema, warnings) -> _Out:
    out = _Out()
    to = spec.settings["to"]
    for n in names:
        out.column(to.get(n, n), [(t.column_id(n), "row")])
    for r in rows:
        out.keys.append(("row", r))
        out.rows.append(r)
        _copy_row(out, t, r, names, [to.get(n, n) for n in names])
    return out


def _convert(spec, t, rows, names, schema, warnings) -> _Out:
    from .table import CellId, CellState
    from .run import convert
    s = spec.settings
    out = _Out()
    for n in names:
        out.column(n, [(t.column_id(n), "row")])
    for r in rows:
        out.keys.append(("row", r))
        out.rows.append(r)
        i = len(out.keys) - 1
        for n in names:
            v = _value(t, r, n)
            st = _state(t, r, n)
            if n not in s["to"] or is_gap(v) or (st is not None and st.state != "known"):
                out.values[n].append(None if is_gap(v) else v)      # CV13: missing stays missing
                if st is not None:
                    out.states[(i, n)] = st
                continue
            to = s["to"][n]
            converted, error = convert_with(v, to, s)
            if error is not None:
                out.values[n].append(None)
                out.states[(i, n)] = CellState("failed", f"convert {n} to {to.__name__}: {error} (CV14)",
                                               (CellId(t.id, r, t.column_id(n)),))
            else:
                out.values[n].append(converted)
    return out


def convert_with(v: Any, to: type, s: Mapping[str, Any]) -> tuple[Any, str | None]:
    """convert.md's rules, with the settings written: round= (CV5), strict=
    (CV6, CV9), lossy= (CV7), nonzero= (CV10), format= (CV12)."""
    import json
    import math
    from .run import convert
    if to is int and isinstance(v, float) and s.get("round") and math.isfinite(v):
        return int({"nearest": round, "down": math.floor, "up": math.ceil}[s["round"]](v)), None
    if to is int and isinstance(v, str) and s.get("strict"):
        text = v.strip()
        if not text.lstrip("-").isdigit():
            return None, f"{v!r} isn't an integer, as strict=True asks (CV6)"
        return int(text), None
    if to is float and isinstance(v, int) and not isinstance(v, bool) and s.get("lossy"):
        return float(v), None
    if to is bool and isinstance(v, int) and not isinstance(v, bool) and s.get("nonzero"):
        return v != 0, None
    if to is bool and isinstance(v, str) and s.get("strict"):
        if v.strip().lower() not in ("true", "false"):
            return None, f"{v!r} isn't true or false, as strict=True asks (CV9)"
        return v.strip().lower() == "true", None
    if to is str and isinstance(v, (list, dict, tuple)):
        return json.dumps(v), None
    return convert(v, to)


def _nest(spec, t, rows, names, schema, warnings) -> _Out:
    s = spec.settings
    out = _Out()
    if s["by"] is None:                                       # a row's columns into one dict
        kept = [n for n in names if n not in s["columns"]]
        into = schema.names[-1]
        for n in kept:
            out.column(n, [(t.column_id(n), "row")])
        out.column(into, [(t.column_id(n), "row") for n in s["columns"]])
        for r in rows:
            out.keys.append(("row", r))
            out.rows.append(r)
            _copy_row(out, t, r, kept)
            # NS9: a gap is a missing key; a None a tool returned stays a key holding None
            d = {}
            for n in s["columns"]:
                v = _value(t, r, n)
                st = _state(t, r, n)
                if is_gap(v) and (st is None or st.state == "absent"):
                    continue
                d[n] = None if is_gap(v) else v
            out.values[into].append(d)
        return out
    from .run import _key
    groups: dict[tuple, list[int]] = {}
    for r in rows:
        groups.setdefault(tuple(_key(_value(t, r, k)) for k in s["by"]), []).append(r)
    for k in s["by"]:
        out.column(k, [(t.column_id(k), "group")])
    for n in s["columns"]:
        out.column(n, [(t.column_id(n), "group")])
    for key, members in groups.items():
        out.keys.append(("group", key))
        out.rows.append(None)
        out.groups.append(tuple(members))
        for k in s["by"]:
            v = _value(t, members[0], k)
            out.values[k].append(None if is_gap(v) else v)
        for n in s["columns"]:
            out.values[n].append([GAP if is_gap(_value(t, r, n)) else _value(t, r, n) for r in members])
    return out


def _unnest(spec, t, rows, names, schema, warnings) -> _Out:
    from .table import CellId, CellState
    from .run import _record_items
    s = spec.settings
    col = s["column"]
    kept = [n for n in names if n != col]
    out = _Out()
    cid = t.column_id(col)
    if s["into"] == "rows":
        mapping = any(isinstance(_value(t, r, col), Mapping) or _record_items(_value(t, r, col))
                      for r in rows)
        out_names = list(schema.names)
        key_name = out_names[len(kept)] if mapping else None
        value_name = out_names[-1]
        for n, o in zip(kept, out_names):
            out.column(o, [(t.column_id(n), "row")])
        if mapping:
            out.column(key_name, [(cid, "row")])
        out.column(value_name, [(cid, "row")])
        for r in rows:
            v = _value(t, r, col)
            st = _state(t, r, col)
            record = _record_items(v)
            if record is not None:
                v = record
            if st is not None and st.state in ("failed", "blocked", "pending", "invalid"):
                items: list = [(None, None, CellState("blocked", f"{col} is {st.state}",
                                                     (CellId(t.id, r, cid),)))]
            elif is_gap(v) or (hasattr(v, "__len__") and not isinstance(v, (str, bytes)) and len(v) == 0):
                items = [(None, GAP, None)]                       # V4: the row kept, its item absent
            elif isinstance(v, Mapping):
                items = [(k, x, None) for k, x in v.items()]
            elif isinstance(v, (set, frozenset)):
                items = [(None, None, CellState("failed", "a set has no order to make rows in: sort it "
                                                         "first (V5)", (CellId(t.id, r, cid),)))]
            elif isinstance(v, (list, tuple)):
                items = [(None, x, None) for x in v]
            else:
                items = [(None, v, None)]                         # V6: a unit passes through
            for j, (k, x, bad) in enumerate(items):
                out.keys.append(("row", r, ("key", k) if mapping else j))
                out.rows.append(r)
                i = len(out.keys) - 1
                _copy_row(out, t, r, kept, out_names[:len(kept)])
                if mapping:
                    out.values[key_name].append(k)
                out.values[value_name].append(None if is_gap(x) else x)
                if bad is not None:
                    out.states[(i, value_name)] = bad
                elif x is None:
                    out.states[(i, value_name)] = CellState("known")    # a None value; GAP is absent
        return out
    # into columns (widen): records by field, mappings by key, sequences by place
    fields: list[str] = list(schema.names[len(kept):]) if schema.columns_known else []
    opened: list[dict] = []
    for r in rows:
        v = _value(t, r, col)
        record = _record_items(v)
        if record is not None:
            d = record
        elif isinstance(v, Mapping):
            d = {str(k): x for k, x in v.items()}
        elif isinstance(v, (list, tuple)):
            d = {f"var{j}": x for j, x in enumerate(v)}               # U3, U11: by place
        elif is_gap(v):
            d = {}
        else:
            d = None                                                  # U4: a unit fails its row
        opened.append(d)
        if d:
            fields += [f for f in d if f not in fields]
    for n in kept:
        out.column(n, [(t.column_id(n), "row")])
    taken = list(kept)
    as_names = []
    for f in fields:
        name = _free(f, taken, warnings)
        taken.append(name)
        as_names.append(name)
        out.column(name, [(cid, "row")])
    for r, d in zip(rows, opened):
        out.keys.append(("row", r))
        out.rows.append(r)
        i = len(out.keys) - 1
        _copy_row(out, t, r, kept)
        for f, name in zip(fields, as_names):
            x = d.get(f) if d else None
            out.values[name].append(None if x is GAP or is_gap(x) else x)
            if d is None:
                out.states[(i, name)] = CellState("failed", f"{_value(t, r, col)!r} has no fields to make "
                                                            f"columns of (U4)", (CellId(t.id, r, cid),))
            elif d and f in d and x is None:
                out.states[(i, name)] = CellState("known")
    if not fields and any(d is None for d in opened):
        warnings.append(f"U4: {sum(d is None for d in opened)} rows held a single value, with no fields")
    return out


def _pivot(spec, t, rows, names, schema, warnings) -> _Out:
    from .run import _key
    s = spec.settings
    frm, values, keys = s["names_from"], list(s["values_from"]), list(s["rows"])
    groups: dict[tuple, list[int]] = {}
    seen_names: list[str] = []
    missing = 0
    cells: dict[tuple[tuple, str], list[int]] = {}
    for r in rows:
        n = _value(t, r, frm)
        if is_gap(n):
            missing += 1
            if s["missing_name"] == "drop":
                continue
            label = "missing"
        else:
            label = str(n)                                             # PV2: its value's text
        k = tuple(_key(_value(t, r, c)) for c in keys)
        groups.setdefault(k, []).append(r)
        if label not in seen_names:
            seen_names.append(label)
        cells.setdefault((k, label), []).append(r)
    if missing:
        warnings.append(f"PV6: {missing} row{'s' if missing != 1 else ''} had no name in {frm!r}: "
                        f"{'dropped' if s['missing_name'] == 'drop' else 'kept, under missing'}")
    labels = list(s["names"]) if s["names"] is not None else seen_names
    if s["names"] is not None:
        extra = [x for x in seen_names if x not in labels]
        if extra:
            raise StepFails(Problem("PV8", f"{frm!r} holds {extra[0]!r}, which names= doesn't declare",
                                    f"names={labels + extra}"))
    if len(labels) > MANY_NAMES:
        warnings.append(f"PV7: {len(labels)} names: probably values, not names")
    if s["agg"] is None:
        twice = next(((k, lab, rs) for (k, lab), rs in cells.items() if len(rs) > 1), None)
        if twice:
            k, lab, rs = twice
            shown = tuple(_value(t, rs[0], c) for c in keys)
            raise StepFails(Problem("PV5", f"{shown[0] if len(shown) == 1 else shown!r} has {len(rs)} rows "
                                           f"for {lab!r}",
                                    'combine them: agg="list", "first" or "last"'))
    out = _Out()
    for c in keys:
        out.column(c, [(t.column_id(c), "group")])
    out_cols = []
    for lab in labels:
        for v in values:
            name = s["prefix"] + lab if len(values) == 1 else f"{v}_{s['prefix']}{lab}"
            out.column(name, [(t.column_id(v), ("cells", name))])
            out.per_cell[name] = {}
            out_cols.append((name, lab, v))
    for k, members in groups.items():
        out.keys.append(("group", k))
        out.rows.append(None)
        out.groups.append(tuple(members))
        i = len(out.keys) - 1
        for c in keys:
            x = _value(t, members[0], c)
            out.values[c].append(None if is_gap(x) else x)
        for name, lab, v in out_cols:
            rs = cells.get((k, lab), [])
            out.per_cell[name][i] = tuple(rs)
            vals = [_value(t, r, v) for r in rs]
            if not rs:
                x = None                                               # PV4: absent
            elif s["agg"] == "list":
                x = [GAP if is_gap(y) else y for y in vals]
            elif s["agg"] == "last":
                x = vals[-1]
            else:
                x = vals[0]
            out.values[name].append(None if (not isinstance(x, list) and is_gap(x)) else x)
    return out


def _unpivot(spec, t, rows, names, schema, warnings) -> _Out:
    s = spec.settings
    keep = list(s["keep"])
    melted = [n for n in names if n not in keep]
    names_to, values_to = schema.names[len(keep)], schema.names[len(keep) + 1]
    out = _Out()
    for n in keep:
        out.column(n, [(t.column_id(n), "row")])
    out.column(names_to, [])
    out.column(values_to, [(t.column_id(n), ("cells", f"of {n}")) for n in melted])
    for n in melted:
        out.per_cell[f"of {n}"] = {}
    for r in rows:                                                    # UP1: rows, then columns
        for n in melted:
            out.keys.append(("row", r, n))
            out.rows.append(r)
            i = len(out.keys) - 1
            _copy_row(out, t, r, keep)
            out.values[names_to].append(n)
            v = _value(t, r, n)
            out.values[values_to].append(None if is_gap(v) else v)   # UP4: a gap kept, absent
            st = _state(t, r, n)
            if st is not None:
                out.states[(i, values_to)] = st
            out.per_cell[f"of {n}"][i] = (r,)
    return out


def _fill(spec, t, rows, names, schema, warnings) -> _Out:
    from .table import CellId, CellState
    from .run import _key
    s = spec.settings
    out = _Out()
    for n in names:
        out.column(n, [(t.column_id(n), "row")])
    for r in rows:
        out.keys.append(("row", r))
        out.rows.append(r)
        _copy_row(out, t, r, names)
    groups: dict[tuple, list[int]] = {}
    for i, r in enumerate(rows):
        groups.setdefault(tuple(_key(_value(t, r, b)) for b in s["by"]), []).append(i)
    unfilled = 0
    for n in s["columns"]:
        for members in groups.values():
            order = members if s["direction"] == "down" else list(reversed(members))
            source, run = None, 0
            for i in order:
                r = rows[i]
                v, st = _value(t, r, n), _state(t, r, n)
                if st is not None and st.state in ("failed", "blocked", "pending", "invalid"):
                    source, run = None, 0                              # FL6: a failure isn't a gap
                    continue
                gap = is_gap(v) and (s["only"] is None or st is None or st.state == "absent")
                if not gap:
                    source, run = i, 0
                    continue
                if source is None or (s["limit"] is not None and run >= s["limit"]):
                    unfilled += source is None
                    continue
                run += 1
                src_r = rows[source]
                out.values[n][i] = out.values[n][source]
                out.copies[n][1][i] = src_r                          # a copy of that row's cell
                out.states[(i, n)] = CellState("known", f"filled from row {t.row_number(src_r)} (FL7)",
                                               (CellId(t.id, src_r, t.column_id(n)),))
    if unfilled:
        warnings.append(f"FL4: {unfilled} gap{'s' if unfilled != 1 else ''} with nothing "
                        f"{'above' if s['direction'] == 'down' else 'below'}: left as gaps")
    return out


# ── the output table ────────────────────────────────────────────────────────

def _make(out: _Out, t: Table, table_id: str, previous: Table | None) -> Table:
    from .table import CellId, Lineage, Table
    import pandas as pd
    from .core_tools import assign_column_ids, assign_row_ids
    from .run import _series
    ids, next_row = assign_row_ids(out.keys, previous)
    column_ids, next_column = assign_column_ids(out.names, previous)
    data = pd.DataFrame(index=pd.RangeIndex(len(ids)))
    for name in out.names:
        src, copied = out.copies.get(name, (None, []))
        if src is not None and len(copied) == len(ids) and None not in copied:
            data[name] = t.data.loc[copied, src].reset_index(drop=True)   # its dtype kept
        else:
            data[name] = _series(out.values[name])
    data.index = pd.Index(ids, dtype="int64")
    groups = {"step": MappingProxyType({ids[i]: i for i in range(len(out.groups))})} if out.groups else {}
    group_rows = {"step": tuple(out.groups)} if out.groups else {}
    lookups = {name: MappingProxyType({ids[i]: rs for i, rs in m.items()})
               for name, m in out.per_cell.items()}
    columns = {}
    for name, cid in zip(out.names, column_ids):
        columns[cid] = tuple((t.id, src, ("group", "step") if scope == "group" else
                              ("lookup", scope[1]) if isinstance(scope, tuple) and scope[0] == "cells"
                              else scope) for src, scope in out.lineage[name])
    lineage = Lineage(
        columns=MappingProxyType(columns),
        rows=MappingProxyType({ids[i]: r for i, r in enumerate(out.rows) if r is not None}),
        groups=MappingProxyType(groups), group_rows=MappingProxyType(group_rows),
        keys=MappingProxyType(dict(zip(ids, out.keys))),
        rows_of=t.id if any(r is not None for r in out.rows) else None,
        lookups=MappingProxyType(lookups))
    table = Table(table_id, data, tuple(column_ids), MappingProxyType({}), None,
                  next_row, next_column, 0, lineage)
    states = {CellId(table_id, ids[i], column_ids[out.names.index(name)]): st
              for (i, name), st in out.states.items()}
    return table.with_states(states) if states else table
