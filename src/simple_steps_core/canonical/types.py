"""Core's own column types: what the plan reasons in (roadmap phase 3,
foundation 4; owner, 2026-11-29: "pandas underneath").

The data is pandas. The plan never reads a dtype: it reads a **schema**,
each column's name, its **type** (a Python type hint: ``int``, ``str``,
``list[float]``, ``int | str``, a record class), how **certain** that type
is, and whether the column **may have gaps**; and the **rows**, a count or
bounds on it. ``schema_of(frame)`` reads one off data; ``conforms(schema,
frame)`` checks data against one, naming each difference: a run's output is
checked against what its plan said (foundation 4).

pandas' quirks stay here and go no further: an ``int64`` value is an
``int``, a ``bool`` is never an ``int``, an ``object`` column's type is the
types its values have, and ``NaN``, ``None``, ``pd.NA`` and ``NaT`` are each
a gap (F1: a gap in data given is absent).
"""

from __future__ import annotations

import dataclasses
import datetime
import math
import sys
import types
import typing
from dataclasses import dataclass
from typing import Any


#: How sure the plan is of a column's type.
DECLARED = "declared"      # a tool's type hints say so
OBSERVED = "observed"      # seen in the data
UNKNOWN = "unknown"        # not known until it runs
CERTAINTIES = (DECLARED, OBSERVED, UNKNOWN)


@dataclass(frozen=True)
class Column:
    """One column of a schema. ``type`` is ``None`` when unknown; ``gaps``
    is True (it may have gaps), False (it has none), or None (not known)."""

    name: str
    type: Any = None
    certainty: str = UNKNOWN
    gaps: bool | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise TypeError(f"a column's name is text, not {self.name!r}")
        if self.certainty not in CERTAINTIES:
            raise ValueError(f"certainty is {', '.join(CERTAINTIES)}, not {self.certainty!r}")
        if (self.type is None) != (self.certainty == UNKNOWN):
            raise ValueError(f"column {self.name!r}: a type goes with a certainty, "
                             f"declared or observed, and no type with unknown")


@dataclass(frozen=True)
class Rows:
    """How many rows: exactly ``at_least`` when ``at_most`` equals it;
    ``at_most`` None is no upper bound."""

    at_least: int = 0
    at_most: int | None = None

    def __post_init__(self) -> None:
        if self.at_least < 0 or (self.at_most is not None and self.at_most < self.at_least):
            raise ValueError(f"rows between {self.at_least} and {self.at_most} can't be")

    @classmethod
    def exactly(cls, n: int) -> "Rows":
        return cls(n, n)

    @property
    def exact(self) -> int | None:
        return self.at_least if self.at_most == self.at_least else None

    def allows(self, n: int) -> bool:
        return self.at_least <= n and (self.at_most is None or n <= self.at_most)


@dataclass(frozen=True)
class Schema:
    """A table's columns, in order, and its rows. ``columns_known`` False:
    more columns may come, known only by running (a dict's keys)."""

    columns: tuple[Column, ...] = ()
    rows: Rows = Rows()
    columns_known: bool = True
    #: these rows are, one to one, the rows of this step, as core records them
    #: (made row by row from it, or from a step that was): None, their own.
    #: R17 reads such a step row by row beside it (owner, 2026-11-30).
    rows_of: str | None = None
    #: the steps each of these rows came from exactly one row of (a filter, an
    #: expand, a step made row by row, back through them): R17 reads such a
    #: step's rows, one to one with one of these, row by row (owner, 2026-11-30)
    rows_from: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        names = [c.name for c in self.columns]
        twice = sorted({n for n in names if names.count(n) > 1})
        if twice:
            raise ValueError(f"a schema's column names are unique: {', '.join(twice)} twice")

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(c.name for c in self.columns)

    def column(self, name: str) -> Column | None:
        return next((c for c in self.columns if c.name == name), None)


# ── reading a schema off data ───────────────────────────────────────────────

def schema_of(frame: pd.DataFrame) -> Schema:
    """The schema of *frame*: each column's type observed, its gaps seen,
    its rows exact. Names must be unique text (tidying them is its own
    piece: tidy.md C1–C3)."""
    import pandas as pd
    if not isinstance(frame, pd.DataFrame):
        raise TypeError(f"schema_of reads a DataFrame, not {type(frame).__name__}")
    names = list(frame.columns)
    bad = [n for n in names if not isinstance(n, str) or not n]
    if bad:
        raise TypeError(f"column names are text; tidy them first: {bad[0]!r}")
    columns = []
    for i, name in enumerate(names):
        values = values_of(frame.iloc[:, i])
        present = [v for v in values if not is_gap(v)]
        hint = _observed(frame.iloc[:, i], present)
        columns.append(Column(name, hint, OBSERVED if hint is not None else UNKNOWN,
                              gaps=len(present) < len(values)))
    return Schema(tuple(columns), Rows.exactly(len(frame)))


def values_of(series: pd.Series) -> list:
    """A column's values as Python values: numpy's scalars made Python's."""
    import pandas as pd
    return [_python(v) for v in series.tolist()]


def _python(v: Any) -> Any:
    np = sys.modules.get("numpy")                    # a numpy scalar comes only once it's loaded
    if np is not None and isinstance(v, np.generic):
        return v.item()
    return v


class _Gap:
    """A gap inside a nested list (nest.md NS10): core's own marker, never shown
    as a value. A tool sees ``None`` in its place (owner, 2026-11-29); unnest
    turns it back into an absent cell, so nest and unnest undo each other."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "GAP"

    def __reduce__(self) -> str:
        return "GAP"


GAP = _Gap()


def for_tool(v: Any) -> Any:
    """*v* as a tool gets it: a nested gap is ``None`` (NS10)."""
    if v is GAP:
        return None
    if isinstance(v, list):
        return [for_tool(x) for x in v]
    if isinstance(v, tuple) and not hasattr(type(v), "_fields"):
        return tuple(for_tool(x) for x in v)
    if isinstance(v, dict):
        return {k: for_tool(x) for k, x in v.items()}
    return v


def is_gap(v: Any) -> bool:
    """``None``, ``NaN``, ``pd.NA``, ``NaT``, a nested gap: a gap."""
    if v is None or v is GAP:
        return True
    pd, np = sys.modules.get("pandas"), sys.modules.get("numpy")   # their gaps come only once loaded
    if pd is not None and (v is pd.NA or v is pd.NaT):
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    return np is not None and isinstance(v, np.datetime64) and bool(np.isnat(v))


def _observed(series: pd.Series, present: list) -> Any:
    import pandas as pd
    dtype = series.dtype
    if pd.api.types.is_bool_dtype(dtype):
        return bool
    if pd.api.types.is_integer_dtype(dtype):
        return int
    if pd.api.types.is_float_dtype(dtype):
        return float
    if pd.api.types.is_datetime64_any_dtype(dtype):
        return datetime.datetime
    if pd.api.types.is_timedelta64_dtype(dtype):
        return datetime.timedelta
    if pd.api.types.is_string_dtype(dtype) and not pd.api.types.is_object_dtype(dtype):
        return str
    return union({type_of(v) for v in present}) if present else None


def type_of(value: Any) -> Any:
    """One value's type, as a hint: a list's items' union inside, as
    ``list[int | str]``; a dict's keys and values likewise; a record its class;
    a big cell on disk (D74) the type of the value it stands for."""
    from .stored import Stored
    if isinstance(value, Stored):
        return value.value_type
    pd = sys.modules.get("pandas")                   # a Timestamp comes only once pandas is loaded
    if isinstance(value, list):
        inner = union({type_of(v) for v in value if v is not GAP})
        if inner is not None and any(v is GAP for v in value):
            inner = inner | None
        return list[inner] if inner is not None else list
    if isinstance(value, dict) and not _is_record_class(type(value)):
        keys = union({type_of(k) for k in value})
        vals = union({type_of(v) for v in value.values()})
        return dict[keys, vals] if keys is not None else dict
    if pd is not None and isinstance(value, pd.Timestamp):
        return datetime.datetime
    return type(value)


def union(hints: set) -> Any:
    """The union of *hints*, in a fixed order (by name): one type as itself,
    none as None."""
    hints = {h for h in hints if h is not None}
    if not hints:
        return None
    ordered = sorted(hints, key=_hint_name)
    out = ordered[0]
    for h in ordered[1:]:
        out = out | h
    return out


def _hint_name(h: Any) -> str:
    return getattr(h, "__name__", None) or repr(h)


def _is_record_class(cls: Any) -> bool:
    return isinstance(cls, type) and (
        (issubclass(cls, tuple) and hasattr(cls, "_fields"))
        or dataclasses.is_dataclass(cls)
        or (issubclass(cls, dict) and hasattr(cls, "__annotations__")
            and hasattr(cls, "__total__")))


# ── does a value fit a type ─────────────────────────────────────────────────

def fits(value: Any, hint: Any) -> bool:
    """Does *value* fit the type *hint*? A gap fits only a hint that allows
    None; a ``bool`` is never an ``int``; a list's items, and a dict's keys
    and values, each fit theirs."""
    if hint is None or hint is Any:
        return True
    if is_gap(value):
        return hint is type(None) or _allows_none(hint)
    origin = typing.get_origin(hint)
    if origin is typing.Union or origin is types.UnionType:
        return any(fits(value, a) for a in typing.get_args(hint))
    if origin is typing.Annotated:
        return fits(value, typing.get_args(hint)[0])
    if origin is list:
        (inner,) = typing.get_args(hint) or (Any,)
        return isinstance(value, list) and all(fits(v, inner) for v in value)
    if origin is tuple:
        args = typing.get_args(hint)
        if not isinstance(value, tuple):
            return False
        if len(args) == 2 and args[1] is Ellipsis:
            return all(fits(v, args[0]) for v in value)
        return len(args) == len(value) and all(fits(v, a) for v, a in zip(value, args))
    if origin is dict:
        k, v = typing.get_args(hint) or (Any, Any)
        return isinstance(value, dict) and all(fits(a, k) and fits(b, v) for a, b in value.items())
    if origin is not None:
        return isinstance(value, origin)
    if _is_record_class(hint) and not issubclass(hint, dict):
        if not isinstance(value, hint):
            return False
        hints = typing.get_type_hints(hint)          # each field fits its type
        fields = (hint._fields if issubclass(hint, tuple) else
                  [f.name for f in dataclasses.fields(hint)])
        return all(fits(getattr(value, f), hints.get(f)) for f in fields)
    if hint is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if hint is float:
        return isinstance(value, float)
    if isinstance(hint, type):
        return isinstance(value, hint)
    return True


def _allows_none(hint: Any) -> bool:
    origin = typing.get_origin(hint)
    if origin is typing.Union or origin is types.UnionType:
        return type(None) in typing.get_args(hint)
    return False


# ── checking data against a schema ──────────────────────────────────────────

def conforms(schema: Schema, frame: pd.DataFrame) -> tuple[str, ...]:
    """Every way *frame* differs from *schema*; empty when it conforms. The
    columns in order, each value of a column whose type is known fitting it,
    no gap where it said none, and the row count within its bounds."""
    import pandas as pd
    out: list[str] = []
    names = tuple(frame.columns)
    if schema.columns_known and names != schema.names:
        out.append(f"columns {list(names)}, where the plan said {list(schema.names)}")
    if not schema.rows.allows(len(frame)):
        bound = (f"exactly {schema.rows.exact}" if schema.rows.exact is not None else
                 f"at least {schema.rows.at_least}" + (
                     f" and at most {schema.rows.at_most}" if schema.rows.at_most is not None else ""))
        out.append(f"{len(frame)} rows, where the plan said {bound}")
    for c in schema.columns:
        if c.name not in names:
            continue
        values = values_of(frame[c.name])
        gaps = [i for i, v in enumerate(values) if is_gap(v)]
        if c.gaps is False and gaps:
            out.append(f"column {c.name!r} has a gap at row {gaps[0]}, where the plan said none")
        if c.type is None:
            continue
        bad = next(((i, v) for i, v in enumerate(values)
                    if not is_gap(v) and not fits(v, c.type)), None)
        if bad is not None:
            out.append(f"column {c.name!r} holds {bad[1]!r} at row {bad[0]}, which isn't "
                       f"{_hint_name(c.type)} as the plan said ({c.certainty})")
    return tuple(out)


# ── could a type fit another (the plan's question, R11) ─────────────────────

_NUMERIC_TOWER = {float: (int, float), complex: (int, float, complex)}


def may_fit(given: Any, hint: Any) -> bool:
    """Could a value of type *given* fit the parameter type *hint*? Unknown
    either side: yes (checked when it runs). A union fits if any part may;
    an ``int`` may go where a ``float`` is taken (PEP 484's numeric tower);
    a ``bool`` never where an ``int`` is."""
    if given is None or hint is None or given is Any or hint is Any:
        return True
    g_origin, h_origin = typing.get_origin(given), typing.get_origin(hint)
    if h_origin is typing.Annotated:
        return may_fit(given, typing.get_args(hint)[0])
    if g_origin is typing.Annotated:
        return may_fit(typing.get_args(given)[0], hint)
    if g_origin in (typing.Union, types.UnionType):
        return any(may_fit(g, hint) for g in typing.get_args(given))
    if h_origin in (typing.Union, types.UnionType):
        return any(may_fit(given, h) for h in typing.get_args(hint))
    if given is type(None):
        return hint is type(None)
    if hint in _NUMERIC_TOWER:
        return given in _NUMERIC_TOWER[hint]
    if hint is int:
        return given is int
    g_base = g_origin or given
    h_base = h_origin or hint
    if not (isinstance(g_base, type) and isinstance(h_base, type)):
        return True
    if not issubclass(g_base, h_base):
        return False
    g_args, h_args = typing.get_args(given), typing.get_args(hint)
    if h_base in (list, set, frozenset) and g_args and h_args:
        return may_fit(g_args[0], h_args[0])
    if h_base is dict and len(g_args) == 2 and len(h_args) == 2:
        return may_fit(g_args[0], h_args[0]) and may_fit(g_args[1], h_args[1])
    return True
