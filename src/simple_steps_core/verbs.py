"""The shape verbs and reshapes, on DataFrames, and how a tool is called per row.

Moved from grid.py unchanged (phase 2 of docs/design/cleanup-plan.md).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from typing import Callable
from typing import Iterable
from typing import Sequence
import inspect
import itertools
import numpy as np
import pandas as pd

from .handles import MediaHandle, values_of
import time
import traceback

from .system_tools import identity
from .output import VALUE_COLUMN

#: Where a dict's keys go when it unpacks into rows (J-D4, B2).
KEY_COLUMN = "key"


# ─────────────────────────────────────────────────────────────────────────
# Input coercion — "what is a row?"
# ─────────────────────────────────────────────────────────────────────────
def _rows_frame(value: Any) -> pd.DataFrame:
    """Coerce a step input into a frame of rows.

    **Only a DataFrame carries its own row/column structure.** A ``Series``
    becomes a one-column frame. **Everything else — a list, a dict, a tuple, a
    scalar, a string — is one cell**, holding the value whole. Reshaping a
    collection into rows or columns is an explicit verb (``expand`` makes it
    longer, ``widen`` makes it wider), never something a source silently coerces:
    a tool that returns ``[1, 2, 3]`` for a default should stay one value until a
    verb says what its elements mean (docs/shape-algebra.md §2.1).

    An ``Output`` yields its payload grid (what an upstream step hands a verb).
    """
    if isinstance(value, Output):
        return value.data
    if isinstance(value, pd.DataFrame):
        return value
    if isinstance(value, pd.Series):
        return value.to_frame(name=VALUE_COLUMN)
    # One cell. `[value]` wraps the whole value — a list lands in a single cell,
    # not one row per element — so `rows([1, 2, 3])` is a 1x1 grid holding the
    # list. `expand` is how you turn that cell into rows.
    return pd.DataFrame({VALUE_COLUMN: [value]})


def _row_key(key: Callable) -> Callable:
    """A tool given as a setting, applied to one row by column binding (008 C2)."""
    apply = _d_apply(key)
    return lambda row: apply(row)


def _key_column(frame: pd.DataFrame, key: Callable) -> list:
    """The key a tool setting gives each row, in row order."""
    apply = _row_key(key)
    return [apply(row) for _index, row in _units(frame)]


def _child_id(parent: Any, k: int) -> str:
    """Row id of the *k*-th row derived from row *parent*: ``1`` → ``"1.0"``."""
    return f"{parent}.{k}"


def _placeholder_id(parent: Any) -> str:
    """Row id of the row kept for *parent* when it had **no item** (I2): ``1``
    → ``"1.-"``. No item is never an item: its place is absent, and nesting
    gives nothing for it (owner, 2026-11-25)."""
    return f"{parent}.-"


def is_placeholder_id(row_id: Any) -> bool:
    """Is *row_id* a row kept for a parent with no item (:func:`_placeholder_id`)?"""
    return isinstance(row_id, str) and row_id.endswith(".-")


def _units(frame: pd.DataFrame, absent: Any = ()):
    """``(index, row dict)`` per row, each value as the tool should get it.

    Not ``iterrows``: that builds one Series per row with a single common dtype,
    so a nullable ``Int64`` row arrives as floats (``1.0``). ``to_dict`` keeps
    each column's own type; a missing value becomes ``None`` (008 C14).
    """
    for index, record in zip(frame.index, frame.to_dict("records")):
        # A tool gets variables only, never a `#` column (reshaping.md §5.1);
        # an absent cell arrives as ABSENT (§9.1); a value kept on disk
        # arrives as itself, loaded now (P7d).
        yield index, {k: (ABSENT if (index, k) in absent else None if _is_missing(v)
                          else v.load() if isinstance(v, MediaHandle) else v)
                      for k, v in record.items() if not is_id_column(k)}


def _absent_of(source: Any) -> set:
    return source.absent_cells() if isinstance(source, Output) else set()


def _as_arg(row: pd.Series) -> dict:
    """What a tool receives for one row: a plain dict, never a Series.

    A missing value arrives as ``None`` (008 C14) — never ``NaN`` or ``pd.NA``,
    so a tool written for ``int | None`` gets what it was written for.
    """
    return {k: (None if _is_missing(v) else v) for k, v in row.to_dict().items()}


@dataclass(frozen=True)
class _Caught:
    """What ``mod.try_except(default=…)`` returns for a unit whose tool raised."""
    value: Any
    error: str


class _Stopped(Exception):
    """A unit ``mod.breaker`` didn't run: the step stopped after a run of failures."""


class _Tolerated(Exception):
    """A failure ``mod.try_except()`` caught with no default: the row fails,
    and the run keeps going."""


def _unwrap(value: Any) -> tuple[Any, str | None]:
    """(value, caught error) — a fallback carries the error it replaced."""
    if isinstance(value, _Caught):
        return value.value, value.error
    return value, None


def _call(fn: Callable, arg: dict) -> tuple[Any, dict]:
    """Run *fn* for one unit, returning (value, ledger record).

    A ``mod.try_except`` failure is recorded with ``caught: True``: completed
    with its fallback value (the error kept), or failed without stopping the run.
    Retrying is ``mod.retry``'s, which says how many attempts it made.
    """
    started = time.perf_counter()
    try:
        value, caught = _unwrap(fn(arg))
        if caught is not None:
            return value, {"status": "completed",
                           "error": f"caught {caught}; used the default",
                           "attempts": 1, "caught": True,
                           "seconds": round(time.perf_counter() - started, 6)}
        return value, {"status": "completed", "error": None, "attempts": 1,
                       "seconds": round(time.perf_counter() - started, 6)}
    except _Tolerated as exc:
        cause = exc.__cause__
        return None, {"status": "failed", "error": str(exc),
                      "attempts": getattr(cause, "attempts", 1), "caught": True,
                      "where": getattr(cause, "where", "tool"),
                      "seconds": round(time.perf_counter() - started, 6)}
    except _Stopped as exc:
        # The breaker tripped earlier in this step: not run, nothing spent.
        return None, {"status": "failed", "error": str(exc), "attempts": 0,
                      "where": "breaker", "seconds": 0.0}
    except Exception as exc:
        # Where it failed (G7): the tool, or the layer that gave up on it.
        return None, {"status": "failed",
                      "error": f"{type(exc).__name__}: {exc}",
                      "attempts": getattr(exc, "attempts", 1),
                      "where": getattr(exc, "where", "tool"),
                      "seconds": round(time.perf_counter() - started, 6),
                      "traceback": traceback.format_exc()}


# ─────────────────────────────────────────────────────────────────────────
# The verbs
# ─────────────────────────────────────────────────────────────────────────
def map_(source: Any, fn: Callable, *, name: str = VALUE_COLUMN) -> Output:
    """``map`` — n rows in, n rows out: **only** *fn*'s result, one column.

    The input columns are **not** carried (owner decision, 2026-10-20): a map
    step is its results. Each row keeps its input row's id, so the results stay
    aligned with the input — put them side by side with ``zip_(wf["in"],
    wf["out"])`` or ``join``.

    """
    frame = rows(source)
    blocked = _upstream_failures(source)
    values, records, placeholders = [], [], []
    for index, row in _units(frame, _absent_of(source)):
        if index in blocked:
            value, record = None, _blocked(*blocked[index])
        elif is_placeholder_id(index):
            # no item (I2) is never an item: no call; its output absent, the
            # row still a placeholder (owner, 2026-11-25)
            value, record = None, {"status": "completed", "error": None, "attempts": 0,
                                   "seconds": 0.0}
            placeholders.append(index)
        else:
            value, record = _call(fn, row)
        values.append(value)
        records.append(record)

    data = pd.DataFrame(index=frame.index)
    data[name] = _typed(values, frame.index)
    out = Output(data=data, records=records, index=frame.index,
                 meta={"verb": "map", "form": "column", "value_column": name,
                       "n_in": len(frame)})
    out.mark_absent({name: placeholders} if placeholders else {})
    return out


def filter_(source: Any, fn: Callable, *, undecided: str | None = None) -> Output:
    """``filter`` — keep the rows where *fn* is truthy. Columns unchanged.

    Nothing is hidden: a row whose predicate **raised** stays, marked
    ``failed`` (and a row blocked upstream stays ``blocked``), so the failure is
    visible downstream. Rows the predicate rejected are listed by id in
    ``meta["excluded"]``.
    """
    frame = rows(source)
    names_ = variables(frame.columns)
    if is_identity(fn) and VALUE_COLUMN not in names_ and len(names_) > 1 \
            and "column" not in _literals(fn):
        # C5: with no tool, identity would hand over the whole row, which is
        # always true: every row would stay. Say which column is the test.
        raise ValueError(_filter_which(names_, (source.meta.get("name") if isinstance(
            source, Output) else None) or "the input"))
    blocked = _upstream_failures(source)
    if undecided not in (None, "drop", "keep"):
        raise ValueError(f"filter's undecided= is 'drop' or 'keep', got {undecided!r}")
    # TK12 (owner, 2026-11-25): a test that gives neither True nor False is
    # undecided. A tool declared -> bool broke its promise: the row is kept,
    # failed; -> Optional[bool], or no tool (a gap), "can't tell": dropped and
    # said. undecided= written chooses either (take.md §C.1).
    hint = _return_hint(_base(fn))
    optional = hint is not None and _optional_parts(hint)[0]
    default = "drop" if (optional or is_identity(fn) or hint is None) else "keep"
    how = undecided or default
    dropped_undecided: list = []
    keep, records = [], []
    for index, row in _units(frame, _absent_of(source)):
        if index in blocked:
            # 008 C10: a failed row is carried through, still failed, so the
            # failure stays visible downstream instead of being filtered away.
            record = _blocked(*blocked[index])
            keep.append(True)
            records.append(record)
            continue
        value, record = _call(fn, row)
        if record["status"] == "completed" and not isinstance(value, (bool, np.bool_)):
            if how == "keep":
                record = {**record, "status": "failed",
                          "error": f"the test returned {value!r}, not yes or no"}
            else:
                dropped_undecided.append(int(frame.index.get_loc(index)))
                keep.append(False)
                records.append(record)
                continue
        passed = record["status"] != "completed" or bool(value)
        keep.append(passed)
        records.append(record)

    # A bool mask: an empty object one would select columns, and lose them all
    # (found by the property test: a 0-row filter is a 0×n grid, its columns kept).
    data = frame[pd.Series(keep, index=frame.index, dtype=bool)]
    excluded = [i for i, k in zip(frame.index, keep) if not k]
    n = len(dropped_undecided)
    said = ([f"{n} row{'s' if n != 1 else ''} dropped: the test gave neither True nor False "
             f"(row{'s' if n != 1 else ''} {', '.join(map(str, dropped_undecided[:5]))}"
             f"{', …' if n > 5 else ''}); undecided=\"keep\" keeps them, failed"] if n else [])
    return Output(data=data, records=records, index=frame.index,
                  meta={"verb": "filter", "form": "column",
                        "value_column": None, "n_in": len(frame),
                        "n_dropped": len(excluded), "excluded": excluded, "warnings": said})


def group_(source: Any, fn: Callable, *, name: str = "group",
           replace: bool = False) -> Output:
    """``group`` — label each row with a key. n rows in, n rows out.

    The output is the input's rows and columns, on their row ids, plus the key
    *fn* returns for each row, as column *name* (owner, 2026-10-27). With
    *replace*, the key takes the place of the input column of that name.
    Grouping itself is :func:`collapse_` with ``by=name``.
    """
    frame = rows(source)
    blocked = _upstream_failures(source)
    keys, records = [], []
    for index, row in _units(frame, _absent_of(source)):
        if index in blocked:
            value, record = None, _blocked(*blocked[index])
        else:
            value, record = _call(fn, row)
        keys.append(value)
        records.append(record)

    # The rows it labels, with their key beside them (owner, 2026-10-27).
    data = frame.copy()
    data[name] = _typed(keys, frame.index)       # replaces in place, or appends
    return Output(data=data, records=records, index=frame.index,
                  meta={"verb": "group", "form": "column", "value_column": name,
                        "key": name, "n_in": len(frame)})


def _same_key(value: Any) -> Any:
    """What two keys must share to be one group (PK1–PK3): a missing key is
    one key; `True` is never `1` (pandas and Python merge them); a list, dict
    or set is its contents; `1` and `1.0` are one number."""
    if _is_missing(value) or value is ABSENT:
        return ("missing",)
    if isinstance(value, (bool, np.bool_)):
        return ("bool", bool(value))
    if isinstance(value, Mapping):
        return ("dict", frozenset((k, _same_key(v)) for k, v in value.items()))
    if isinstance(value, (list, tuple)):
        return (type(value).__name__, tuple(_same_key(v) for v in value))
    if isinstance(value, (set, frozenset)):
        return ("set", frozenset(_same_key(v) for v in value))
    try:
        hash(value)
    except TypeError:
        return ("repr", type(value).__name__, repr(value))
    return ("value", value)


def _groups(frame: pd.DataFrame, by: str) -> list:
    """Each key's rows, in first-seen order, the key shown as its first row
    held it. Every row lands in a group: a missing key is one of its own,
    never dropped (PK1: pandas drops it by default)."""
    found: dict = {}
    for index, value in zip(frame.index, frame[by]):
        found.setdefault(_same_key(value), (value, []))[1].append(index)
    return [(key, frame.loc[members]) for key, members in found.values()]


def collapse_(source: Any, fn: Callable, *, by: str | None = None,
              initial: Any = None, name: str = VALUE_COLUMN) -> Output:
    """``summarise`` — reduce to one row, or one row per ``by`` group.

    *fn* takes ``(accumulator, row_dict)``. With ``by`` it runs per group and
    the result carries the group key as a column.
    """
    frame = rows(source)
    blocked = _upstream_failures(source)
    if callable(by):
        # 008 C2: group by a tool's value per row; the key column is named
        # after the tool.
        key_name = getattr(by, "__name__", "key")
        keyed = frame.assign(**{key_name: _key_column(frame, by)})
        groups = _groups(keyed, key_name)
        groups = [(k, frame.loc[chunk.index]) for k, chunk in groups]
        by = key_name
    elif by is None:
        groups = [(None, frame)]
    elif isinstance(source, Output) and (source.meta.get("group") or {}).get("by") == by:
        # by="#s": each row's key is the row of step s it traces to, found by
        # the workflow through `#` columns; one group for every row of s, in
        # s's order, empty or not (R-D5, J-D5). Rows tracing to no row of s
        # are left out.
        plan = source.meta["group"]
        keys_ = list(plan["keys"])
        groups = [(k, frame.loc[[i for i, kk in zip(frame.index, keys_) if kk == k]])
                  for k in plan["all"]]
    else:
        if by not in frame.columns:
            # 010 C23: a step that fails, with the reason — not a bare KeyError.
            sid = (source.meta.get("name") if isinstance(source, Output) else None) or "the input"
            raise SelectionError(
                f"collapse groups by {by!r}, which {sid!r} does not have "
                f"(it has {', '.join(map(str, frame.columns)) or 'no columns'})")
        groups = _groups(frame, by)

    form = reducer_form(fn)
    reduced = [c for c in variables(frame.columns) if c != by]
    rows_params = rows_parameters(fn) if form == "group" else []
    results, keys, records, index = [], [], [], []
    cell_failures = []                       # (group position, column, error), per_column only
    for position, (key, chunk) in enumerate(groups):
        started = time.perf_counter()
        failed_in = [i for i in chunk.index if i in blocked]
        if failed_in:
            # 008 C10: one failed cell makes the summary a failed cell — a
            # total over rows that did not all arrive would be a wrong answer.
            accumulator = None
            records.append({**_blocked(*blocked[failed_in[0]]),
                            "unit": list(chunk.index)})
        else:
            accumulator, error, caught = (
                initial if initial is not None else empty_value(fn)), None, None
            try:
                # a placeholder row (I2) is no item: it gives nothing, though
                # its group, and its id among the group's rows, stay
                units = [(i, r) for i, r in _units(chunk) if not is_placeholder_id(i)]
                if form == "per_column":
                    # A built-in reducer, once per variable; never the key (R-D1).
                    # A column that won't reduce fails its own cell, not the
                    # group's other columns (L5).
                    accumulator = {}
                    for c in reduced:
                        acc_c = initial if initial is not None else empty_value(fn)
                        try:
                            for _index, row in units:
                                acc_c, caught_now = _unwrap(fn(acc_c, {c: row.get(c)}))
                                if caught_now is not None:
                                    caught, error = True, f"caught {caught_now}; used the default"
                        except _Tolerated:
                            raise
                        except Exception as exc:
                            cell_failures.append((position, c, f"{type(exc).__name__}: {exc}"))
                            acc_c = None
                        accumulator[c] = acc_c
                elif form == "group":
                    # Once per group: each column as a list, the key as itself, the
                    # rows for a list-of-records parameter (R-D13).
                    whole = {c: [row.get(c) for _i, row in units] for c in reduced}
                    if by is not None:
                        whole[by] = key
                    for p in rows_params:
                        whole.setdefault(p, [row for _i, row in units])
                    accumulator, caught_now = _unwrap(fn(whole))
                    if caught_now is not None:
                        caught, error = True, f"caught {caught_now}; used the default"
                else:
                    for _index, row in units:
                        acc_before = accumulator
                        try:
                            accumulator, caught_now = _unwrap(fn(accumulator, row))
                        except Exception as exc:
                            if acc_before is None and _index == units[0][0]:
                                # G5: say why, where it can only be the start
                                exc.args = (f"{exc.args[0] if exc.args else exc} "
                                            f"(acc starts as None: give initial=…)",)
                            raise
                        if caught_now is not None:
                            caught = True
                            error = f"caught {caught_now}; used the default"
                status = "completed"
            except _Tolerated as exc:
                status, accumulator, error, caught = "failed", None, str(exc), True
            except Exception as exc:
                status, accumulator = "failed", None
                error = f"{type(exc).__name__}: {exc}"
            records.append({"status": status, "error": error, "attempts": 1,
                            "seconds": round(time.perf_counter() - started, 6),
                            "unit": list(chunk.index), "caught": caught})
        results.append(accumulator)
        keys.append(key)
        index.append(position)

    # K19 D3: a group's row id is its key, so a reference to a group follows
    # it when groups are added or reordered (keys that are ints or strings).
    if by is not None and keys and all(isinstance(k, (int, str)) and not isinstance(k, bool)
                                       for k in keys):
        index = list(keys)
    data = pd.DataFrame(index=pd.Index(index, dtype=object if any(
        isinstance(i, str) for i in index) else None))
    # Each group's rows, in the order they were reduced (reshaping.md §8).
    data[_id_column_for(source)] = pd.Series([list(chunk.index) for _, chunk in groups],
                                             index=data.index, dtype=object)
    if by is not None:                       # key first reads better
        data[by] = _typed(keys, data.index)
    if form == "per_column":
        # One column per variable, under its own name (R-D1); a column any
        # group left out (`total(numeric_only=True)`: not numbers) isn't written (L5).
        reduced = [c for c in reduced
                   if not any(isinstance(r, dict) and r.get(c) is LEFT_OUT for r in results)]
        for c in reduced:
            data[c] = _typed([r.get(c) if isinstance(r, dict) else None for r in results],
                             data.index)
    else:
        data[name] = _typed(results, data.index)
    # Which input rows each output row was made from, so a change to one of
    # them marks only its group's row stale (owner, 2026-10-27).
    members = [[out_id, list(chunk.index)] for out_id, (_, chunk) in zip(index, groups)]
    out = Output(data=data, records=records, index=index,
                  meta={"verb": "collapse", "form": "scalar" if by is None
                        else "column",
                        # one variable reduced per column: that column is the payload
                        "value_column": (reduced[0] if len(reduced) == 1 else None)
                        if form == "per_column" else name, "by": by,
                        "n_in": len(frame), "groups": members})
    out.fail_cells([(index[position], c, error) for position, c, error in cell_failures
                    if c in out.data.columns])
    return out


def expand_(source: Any, fn: Callable, *, name: str = VALUE_COLUMN,
            columns: Sequence[str] | None = None, keep: bool = True) -> Output:
    """``unnest`` — each unit yields an iterable; results are concatenated.

    Output rows outnumber units, so they cannot share the input's index: each
    row records which unit produced it in the ledger's ``source`` column.

    With ``columns=``, a reshape (no tool): those list columns unpack together,
    item *j* of each in one row, and the grid's other columns are kept
    (reshaping.md §3, R-D4). When the lists are ones core packed, the items
    get back the row ids they were packed from (§6.2, R-D3): the workflow
    names the ``#`` list that lines up with them, as ``meta["restore"]``.
    Dict columns unpack into a row per key, the key in a ``key`` column
    (B2, D32). ``keep=False`` leaves the grid's other columns out.
    """
    restore = source.meta.get("restore") if isinstance(source, Output) else None
    if columns is not None:
        _no_tool("expand", fn)
        return _unpack(source, list(columns), restore, keep=keep)
    frame = rows(source)
    names_ = variables(frame.columns)
    if is_identity(fn) and VALUE_COLUMN not in names_ and len(names_) > 1 \
            and "column" not in _literals(fn):
        # C5: with no tool, identity would hand over the whole row, and every row
        # would melt into key, value rows. One column is meant: name it.
        raise ValueError(_expand_which(names_, (source.meta.get("name") if isinstance(
            source, Output) else None) or "the input"))
    none_rows = 0
    blocked = _upstream_failures(source)
    out_rows, records, ids = [], [], []
    kept_empty: list = []                 # rows kept with their item absent (I2)

    def keep_empty(index: Any, record: dict, mapping: bool = False) -> None:
        # I2 (owner): nothing to expand keeps its row, its item absent, so a
        # row is never lost by unnesting (expand.md V4); the row is a
        # placeholder: no item, so its place is absent and nesting skips it
        packed = frame.at[index, restore] if restore in frame.columns else None
        out_rows.append({"key": None, name: None} if mapping else {name: None})
        records.append({**record, "status": "completed", "unit": index})
        ids.append(packed[0] if isinstance(packed, list) and packed and is_placeholder_id(packed[0])
                   else _placeholder_id(index))
        kept_empty.append((ids[-1], mapping))

    def packed_from_nothing(index: Any) -> bool:
        # a list core packed from zero rows: unnesting it is the exact inverse,
        # zero rows (nest.md NS1)
        packed = frame.at[index, restore] if restore in frame.columns else None
        return isinstance(packed, list) and not packed

    for index, row in _units(frame, _absent_of(source)):
        arg = row
        # 008 C16: each item's row id is derived from its parent's — `1.0`,
        # `1.1` — so `zip_` can line the items back up with the row they came
        # from. One placeholder row for a failed parent keeps `1.0` too.
        if index in blocked:
            records.append({**_blocked(*blocked[index]), "unit": index})
            out_rows.append({name: None})
            ids.append(_child_id(index, 0))
            continue
        if arg and all(v is ABSENT for v in arg.values()):
            # a gap (F1: absent in data given) holds nothing to expand: kept as
            # None is, never opened as an empty mapping (identity gives {})
            none_rows += 1
            keep_empty(index, {"status": "completed", "error": None, "attempts": 0,
                               "seconds": 0.0})
            continue
        produced, record = _call(fn, arg)
        if record["status"] != "completed":
            records.append({**record, "unit": index})
            out_rows.append({name: None})
            ids.append(_child_id(index, 0))
            continue
        if isinstance(produced, pd.DataFrame):
            # Iterating a DataFrame yields its column names, so the old
            # behaviour was a silent wrong answer. A per-unit failure, like any
            # other unusable return, so it stays inspectable.
            records.append({**record, "status": "failed", "unit": index,
                            "error": "TypeError: expand received a DataFrame; "
                                     "iterating one yields its column names. "
                                     "Return a list of values, widen it into "
                                     "columns, or assign it as a source step."})
            out_rows.append({name: None})
            ids.append(_child_id(index, 0))
            continue
        # expand never tidies data for you (reshaping.md §9.2, J-D3): None, [],
        # {} keep their row, its item absent (I2, counted and said); a dict is
        # a mapping, one row per key (J-D4), and a record opens by field as a
        # mapping does (E2, expand.md V3); a single value where a list
        # belongs fails its row.
        produced = record_items(produced) or produced
        mapping = isinstance(produced, Mapping)
        if produced is None or produced is ABSENT:
            none_rows += 1
            keep_empty(index, record)
            continue
        if not mapping and (isinstance(produced, (str, bytes, set, frozenset))
                            or not isinstance(produced, Iterable)):
            records.append({**record, "status": "failed", "unit": index,
                            "error": _not_a_list(produced) if isinstance(produced, (set, frozenset))
                            else f"not a list: {type(produced).__name__}. If a single "
                                 f"value means a one-item list, say so first: "
                                 f"as_list[mod.map()]"})
            out_rows.append({name: None})
            ids.append(_child_id(index, 0))
            continue
        items = list(produced.items()) if mapping else list(produced)
        if not items:
            if packed_from_nothing(index):
                continue
            none_rows += 1
            keep_empty(index, record, mapping)
            continue
        packed_ids = frame.at[index, restore] if restore in frame.columns else None
        for k, item in enumerate(items):
            # Only the item (owner decision, 2026-10-20), on an id derived from
            # its parent's; the ledger's `unit` names the parent too. Items of
            # a list core packed get back the ids they were packed from.
            out_rows.append({"key": item[0], name: item[1]} if mapping else {name: item})
            records.append({**record, "unit": index})
            ids.append(packed_ids[k] if isinstance(packed_ids, list) and k < len(packed_ids)
                       else _child_id(index, k))

    # Column by column, so a carried int column and the payload both keep their
    # type when a failed unit leaves a gap (008 R8) — `DataFrame(rows)` would
    # turn every int column with a None into float64.
    data = pd.DataFrame(index=_id_index(ids))
    for column in list(dict.fromkeys(c for r in out_rows for c in r)):
        data[column] = _typed([r.get(column) for r in out_rows], data.index)
    if not len(data.columns):
        # Every unit expanded to nothing. `DataFrame([])` has no columns at all,
        # which would make a downstream step report "it has no columns" rather
        # than "it is empty" — two different problems. `filter` keeps its columns
        # when it drops every row; expand has to agree.
        #
        # Sliced from the input rather than rebuilt, so the carried columns keep
        # their **dtypes** too: an empty column built from `[]` would come out
        # float64 and a downstream `n: int` would be reported as a mismatch. The
        # payload is object, which is the honest answer — nothing was produced,
        # so its type is unknown, and an empty column is undecidable anyway.
        data = pd.DataFrame({name: pd.Series([], dtype=object)})
    # Each row's parent, as `#<input>` (reshaping.md §5.1): the row map, so
    # nothing has to read the parent back out of the "i.j" label.
    data.insert(0, _id_column_for(source), pd.Series(
        [r.get("unit") for r in records], index=data.index, dtype=object))
    warnings_ = ([f"{none_rows} row{'s' if none_rows != 1 else ''} held None, [] or no value: "
                  f"kept, {'their' if none_rows != 1 else 'its'} item absent"]
                 if none_rows else [])
    out = Output(data=data, records=records, index=data.index,
                 meta={"verb": "expand", "form": "column", "value_column": name,
                       "n_in": len(frame), "warnings": warnings_})
    absent: dict = {}
    for row_id, mapping in kept_empty:
        for column in ([name, "key"] if mapping else [name]):
            absent.setdefault(column, []).append(row_id)
    out.mark_absent(absent)
    return out


def _literals(fn: Callable) -> dict:
    """The literal arguments a tool was bound with, through any wrapper."""
    seen = 0
    while fn is not None and seen < 10:
        if hasattr(fn, "literals"):
            return fn.literals
        fn, seen = getattr(fn, "__wrapped__", None), seen + 1
    return {}


def _expand_which(names: list, sid: str, lists: list | None = None) -> str:
    """Why an expand with no tool is refused on several columns (C5)."""
    pick = (lists or names)[0]
    return (f"expand with no tool unpacks one column, and {sid!r} has "
            f"{', '.join(map(str, names))}: name it, mod.expand(columns=[{pick!r}])")


def _filter_which(names: list, sid: str, flags: list | None = None) -> str:
    """Why a filter with no tool is refused on several columns (C5)."""
    pick = (flags or names)[0]
    return (f"filter with no tool keeps the rows whose one column is true, and {sid!r} has "
            f"{', '.join(map(str, names))}: pick rows by a condition, "
            f"wf[{sid!r}][cols[{pick!r}] == True], or give the filter a tool")


def _not_a_list(value: Any, column: str | None = None) -> str:
    """Why expand won't unpack *value* (PK9): a set has no order to give its
    items row numbers by."""
    where = f" in {column!r}" if column else ""
    if isinstance(value, (set, frozenset)):
        return (f"a set{where} has no order to make rows in: sort it first, "
                f"returning sorted(…) from the tool that makes it")
    return f"not a list: {type(value).__name__}{where}"


def _id_index(ids: list) -> pd.Index:
    """Row ids as an index that keeps their type: ints stay ints."""
    return pd.Index(ids, dtype=object if any(isinstance(i, str) for i in ids) or not ids else None)


def _unpack(source: Any, columns: list[str], restore: str | None, keep: bool = True) -> Output:
    """``expand(columns=[…])``: unpack list columns together, keep the rest.
    Dict columns unpack by key: a ``key`` column, then each column's values
    (B2, D32)."""
    frame = rows(source)
    _require_columns("expand", frame, columns)
    blocked = _upstream_failures(source)
    kept = [c for c in variables(frame.columns) if c not in columns] if keep else []
    dicts = any(isinstance(v, Mapping) or record_items(v) is not None
                for c in columns for v in frame[c]
                if not is_id_column(c) and not _is_missing(v))
    if dicts and KEY_COLUMN in frame.columns and KEY_COLUMN not in columns:
        raise ValueError(f"expand of a dict writes its keys to {KEY_COLUMN!r}, which the input "
                         f"already has: rename it first")
    out_rows, records, ids = [], [], []
    none_rows = 0
    kept_empty: list = []                # rows kept with their items absent (I2)

    def keep_empty(index: Any, row: dict) -> None:
        # I2 (owner): nothing to unpack keeps its row, the unpacked columns
        # absent, the carried ones as they were (expand.md V4): a placeholder
        packed = frame.at[index, restore] if restore in frame.columns else None
        out_rows.append({c: row.get(c) for c in kept})
        records.append({"status": "completed", "error": None, "attempts": 0,
                        "seconds": 0.0, "unit": index})
        ids.append(packed[0] if isinstance(packed, list) and packed and is_placeholder_id(packed[0])
                   else _placeholder_id(index))
        kept_empty.append(ids[-1])

    for index, row in _units(frame):
        if index in blocked:
            records.append({**_blocked(*blocked[index]), "unit": index})
            out_rows.append({c: None for c in variables(frame.columns)})
            ids.append(_child_id(index, 0))
            continue
        lists = {c: (frame.at[index, c] if is_id_column(c) else row.get(c)) for c in columns}
        # a record opens by field, as a mapping (E2, expand.md V3)
        lists = {c: record_items(v) or v for c, v in lists.items()}
        if all(v is None for v in lists.values()):
            none_rows += 1                   # no list: kept, its items absent (I2)
            keep_empty(index, row)
            continue
        keys = None
        if dicts:
            # a dict unpacks by key: every column's dict must have the same keys
            mapped = {c: v for c, v in lists.items() if isinstance(v, Mapping)}
            key_sets = {c: list(v) for c, v in mapped.items()}
            if len(mapped) == len(lists) and len({tuple(k) for k in key_sets.values()}) == 1:
                keys = next(iter(key_sets.values()))
                lists = {c: [v[k] for k in keys] for c, v in mapped.items()}
            else:
                records.append({"status": "failed", "attempts": 1, "seconds": 0.0, "unit": index,
                                "error": "the dicts don't line up: "
                                         + ", ".join(f"{c} has keys {list(v)!r}" if isinstance(v, Mapping)
                                                     else f"{c} isn't a dict" for c, v in lists.items())})
                out_rows.append({c: None for c in variables(frame.columns)})
                ids.append(_child_id(index, 0))
                continue
        bad = [c for c, v in lists.items() if not isinstance(v, (list, tuple))]
        lengths = {c: len(v) for c, v in lists.items() if isinstance(v, (list, tuple))}
        error = (_not_a_list(lists[bad[0]], bad[0]) if bad else
                 None if len(set(lengths.values())) <= 1 else
                 "the lists don't line up: " + ", ".join(f"{c} has {n} items"
                                                          for c, n in lengths.items()))
        if error:
            records.append({"status": "failed", "error": error, "attempts": 1,
                            "seconds": 0.0, "unit": index})
            out_rows.append({c: None for c in variables(frame.columns)})
            ids.append(_child_id(index, 0))
            continue
        packed_ids = frame.at[index, restore] if restore in frame.columns else None
        n = next(iter(lengths.values()), 0)
        if n == 0:
            if restore in frame.columns and frame.at[index, restore] == []:
                continue                     # packed from zero rows: the exact inverse
            none_rows += 1                   # empty lists: kept, not lost silently (I2)
            keep_empty(index, row)
            continue
        for k in range(n):
            out_rows.append({**{c: row.get(c) for c in kept}, **{c: lists[c][k] for c in columns},
                             **({KEY_COLUMN: keys[k]} if keys is not None else {})})
            records.append({"status": "completed", "error": None, "attempts": 0,
                            "seconds": 0.0, "unit": index})
            ids.append(packed_ids[k] if isinstance(packed_ids, list) and k < len(packed_ids)
                       else _child_id(index, k))
    order = [c for c in variables(frame.columns) if c in kept or c in columns]
    if dicts:
        first = order.index(next(c for c in order if c in columns))
        order.insert(first, KEY_COLUMN)
    data = pd.DataFrame(index=_id_index(ids))
    for c in order:
        data[c] = _typed([r.get(c) for r in out_rows], data.index)
    data.insert(0, _id_column_for(source), pd.Series(
        [r.get("unit") for r in records], index=data.index, dtype=object))
    warnings_ = ([f"{none_rows} row{'s' if none_rows != 1 else ''} held no list (None, [] or no "
                  f"value): kept, {'their' if none_rows != 1 else 'its'} items absent"]
                 if none_rows else [])
    out = Output(data=data, records=records, index=data.index,
                 meta={"verb": "expand", "form": "column", "value_column": None,
                       "n_in": len(frame), "warnings": warnings_})
    out.mark_absent({c: list(kept_empty) for c in [*columns, *([KEY_COLUMN] if dicts else [])]
                     if kept_empty})
    return out


def _id_column_for(source: Any) -> str:
    """The `#` column naming rows of *source*: `#v` for step `v`."""
    name = source.meta.get("name") if isinstance(source, Output) else None
    return f"{ROW_ID}{name or 'input'}"


def table_(source: Any, fn: Callable) -> Output:
    """``table`` — hand the tool the **whole grid**; what it returns is the step's grid.

    008 K12: the mirror of a tool-backed ``source``, for pivots, unpivots and
    anything that needs every row at once::

        @tool
        def piv(df: pd.DataFrame) -> pd.DataFrame:
            return df.groupby("city", as_index=False)["n"].sum()

        wf["per_city"] = piv[mod.table()](wf["r"])

    One unit of work: it runs once, and the ledger records that run on every
    output row. A failed cell in the input blocks it without calling the tool.
    """
    frame = _rows_frame(source)
    blocked = _upstream_failures(source)
    meta = {"verb": "table", "form": "grid", "value_column": None, "n_in": len(frame)}
    if blocked:
        record = _blocked(*next(iter(blocked.values())))
        return Output(data=pd.DataFrame({VALUE_COLUMN: [None]}, index=[0], dtype=object),
                      records=[record], index=[0], meta=meta)
    value, record = _call(fn, values_of(frame[variables(frame.columns)]))
    if record["status"] != "completed":
        return Output(data=pd.DataFrame({VALUE_COLUMN: [None]}, index=[0], dtype=object),
                      records=[record], index=[0], meta=meta)
    if isinstance(value, pd.Series):
        value = value.to_frame()
    if not isinstance(value, pd.DataFrame):
        if record.get("caught"):
            value = _rows_frame(value)          # a try_except default
        else:
            record = {**record, "status": "failed",
                      "error": f"TypeError: table expects a DataFrame back, got "
                               f"{type(value).__name__}"}
            return Output(data=pd.DataFrame({VALUE_COLUMN: [None]}, index=[0], dtype=object),
                          records=[record], index=[0], meta=meta)
    tidied, renamed = _tidy_columns(value, "the table")
    data = _normalize_missing(_own_index(tidied, "the table"))
    records = [{**record, "unit": "table"} for _ in range(len(data))]
    return Output(data=data, records=records, index=data.index,
                  meta={**meta, "columns": list(data.columns),
                        "warnings": [*meta.get("warnings", []), *renamed]})


def auto_(source: Any, fn: Callable) -> Output:
    """``auto`` — pick the verb from the tool and the data, at run (008 N).

    Stored and saved as ``auto``; never run as itself. :func:`compile_operation`
    and ``Workflow.run`` resolve it with :func:`infer_verb` against the input
    the step actually gets, and staging shows the verb it would pick now,
    marked provisional.
    """
    raise RuntimeError("auto is resolved to a concrete verb before it runs")


def sweep_(fn: Callable, *, name: str = VALUE_COLUMN,
           **params: Sequence[Any]) -> Output:
    """``expand_grid`` — run *fn* over the cross product of named parameters.

    Each swept parameter becomes a **column**, so the result is a tidy table
    you can group and filter by::

        sweep_(plot, model=["a", "b"], window=[7, 30])
        →  model | window | value
    """
    if not isinstance(name, str):
        raise ValueError(
            f"sweep's name= is the payload column and must be a string, got "
            f"{type(name).__name__}. A swept parameter cannot be called 'name' "
            f"— it collides with the verb's own. Rename the tool's parameter, "
            f"or sweep it under another name and bind it."
        )
    if not params:
        raise ValueError("sweep_ needs at least one parameter list")
    names = list(params)
    combos = list(itertools.product(*(list(params[k]) for k in names)))

    out_rows, records = [], []
    for combo in combos:
        arg = dict(zip(names, combo))
        value, record = _call(fn, arg)
        out_rows.append({**arg, name: value})
        records.append(record)

    data = pd.DataFrame(out_rows)
    grid_shape = tuple(len(params[k]) for k in names)
    return Output(data=data, records=records, index=data.index,
                  meta={"verb": "sweep", "form": "grid", "value_column": name,
                        "params": names, "grid": grid_shape,
                        "n_in": len(combos)})


def _own_index(frame: pd.DataFrame, where: str = "the table") -> pd.DataFrame:
    """A loaded table's row ids (K19 D2, docs/design/row-ids.md §2).

    A table's own index is its row ids when it names each row once with an int
    or a string (``"Ada"``, ``10``); a named index is kept as a column too, so
    nothing is lost. Any other index (duplicates, dates, several levels)
    becomes an ordinary column, named ``index`` when it has no name, and the
    rows are counted 0…n-1. A column whose name starts with ``#`` is refused:
    those are core's id columns (``#``, ``#v``), and a tool can't write them.
    """
    forged = [str(c) for c in frame.columns if is_id_column(str(c))]
    if forged:
        raise SelectionError(
            f"{where} has a column named {forged[0]!r}, which is reserved for row "
            f"ids: names starting with {ROW_ID!r} are core's. Rename or remove that column")
    index = frame.index
    plain = (isinstance(index, pd.RangeIndex) and index.start == 0 and index.step == 1
             and index.name in (None, ROW_ID))
    if plain:
        return frame
    if (index.nlevels == 1 and index.is_unique
            and all(isinstance(v, (int, str)) and not isinstance(v, bool) for v in index)):
        out = frame.copy()
        if index.name is not None and str(index.name) not in (ROW_ID, *map(str, frame.columns)):
            out.insert(0, str(index.name), list(index))     # a named index: kept as a column too
        strings = any(isinstance(v, str) for v in index)
        out.index = pd.Index(list(index), dtype=object if strings else None)
        return out
    names = [str(n) if n is not None else ("index" if index.nlevels == 1 else f"index_{i}")
             for i, n in enumerate(index.names)]
    for name in names:
        if name == ROW_ID or name in frame.columns:
            raise SelectionError(
                f"{where}'s index {name!r} would become a column, but "
                f"{'that name is reserved for row ids' if name == ROW_ID else 'a column already has that name'}; "
                f"rename the index or the column")
    out = frame.copy()
    out.index = out.index.set_names(names)
    out = out.reset_index()
    return out


def grid(value: Any) -> Output:
    """Lift any value into an Output so a chain can start from it.

    ``score[mod.map()](grid(df))`` — how a chain begins. A table's own index
    becomes a column; its rows get ids 0…n-1 (see :func:`_own_index`).
    """
    tidied, renamed = _tidy_columns(rows(value), "the source")
    given = _own_index(tidied, "the source")
    frame = _normalize_missing(given)
    out = Output(
        data=frame,
        records=[{"status": "completed", "error": None, "attempts": 1,
                         "seconds": 0.0} for _ in range(len(frame))], index=frame.index,
        meta={"verb": "source", "form": "column", "value_column": None,
              "n_in": len(frame)},
    )
    # F1 (owner, 2026-11-24): a gap in data you give is absent, "no value".
    out.mark_absent(gap_cells(frame))
    # F2: a column keeps its dtype; one that may be integers written as
    # floats is said, never changed.
    floats = whole_float_gaps(frame)
    out.meta["warnings"] = list(renamed)            # tidy.md C2: names suffixed, said
    if floats:
        out.meta["warnings"] += [
            f"{', '.join(floats)} {'is' if len(floats) == 1 else 'are'} float, holding only "
            f"whole numbers and gaps: if {'these are' if len(floats) == 1 else 'they are'} "
            f"integers, give the column as Int64, or convert it (to=int)"]
    return out


def _no_tool(verb: str, fn: Callable) -> None:
    """Refuse a real tool on a verb that applies none (``source``, ``select``, ``drop``)."""
    if not is_identity(fn):
        raise ValueError(
            f"{verb} applies no tool, but got {getattr(fn, '__name__', fn)!r}. "
            f"It rearranges columns; to compute over them, use map."
        )


def _columns_of(frame: pd.DataFrame, names: Sequence[str]) -> pd.DataFrame:
    """*frame*'s columns *names*, in that order, sharing their memory.

    ``frame[names]`` and ``frame.drop(columns=…)`` copy the columns they keep
    (pandas takes them out of its block); built from the columns themselves,
    nothing is copied, and copy-on-write copies a column only if one side is
    written to (decision ST, docs/old/1.x/decisions.md §0).
    """
    out = pd.DataFrame({c: frame[c] for c in names}, index=frame.index, copy=False)
    out.attrs.update(frame.attrs)
    return out


def _require_columns(verb: str, frame: pd.DataFrame, names: Sequence[str]) -> None:
    """Refuse a column the frame does not have — a typo must not pass silently."""
    missing = [c for c in names if c not in frame.columns]
    if missing:
        raise KeyError(
            f"{verb} names {', '.join(map(repr, missing))}, which the input does "
            f"not have (it has {', '.join(map(str, frame.columns))})"
        )


def select_(source: Any, fn: Callable = identity, *,
            columns: Any = None, rows: Any = None) -> Output:
    """``select`` — keep these columns, **in this order**. n rows in, n rows out.

    The column-axis mirror of :func:`filter_`: filter chooses rows, select
    chooses columns. Like ``source`` and :func:`drop_` it applies **no tool**,
    which is what makes it buildable while ``colmap`` is not — nothing executes,
    so nothing can fail, so there are no per-column ledger entries and none of
    §5's index-space problems arise.

    Reordering is half the reason to reach for it. To remove columns instead,
    use :func:`drop_` — a separate verb, because "select drop" never read right
    and a verb that does one thing needs no mutually-exclusive arguments.

    You rarely need this *before* a map: column binding already hands a tool only
    the values it declares. Its job is the grid you carry **forward** — ``map``
    passes every input column through, and this is how you narrow what
    downstream sees.
    """
    _no_tool("select", fn)
    row_sel = rows
    if not columns and row_sel is None:
        raise ValueError("select needs columns= or rows=")
    frame = _rows_frame(source)
    if callable(columns):
        # 008 C2: a tool is a predicate on column names.
        columns = [c for c in variables(frame.columns) if columns(c)]     # never a `#` column
    if isinstance(columns, (list, tuple)) and ROW_ID in columns:
        columns = {"names": list(columns)}
    if isinstance(columns, dict) or row_sel is not None:
        # 008 C7/K9: every selection form; kept rows keep their ids.
        data = _apply_selection(frame, row_sel, columns or None,
                                (source.meta.get("name") if isinstance(source, Output)
                                 else None) or "the input")
        out = _column_output("select", frame, data, index=data.index, source=source)
        if data.attrs.get("matched_nothing"):
            out.meta["matched_nothing"] = data.attrs["matched_nothing"]
        if data.attrs.get("undecided"):                 # TK9: dropped, and said
            out.meta.setdefault("warnings", []).append(data.attrs["undecided"])
        return out
    _require_columns("select", frame, columns)
    return _column_output("select", frame, _columns_of(frame, list(columns)), source=source)


def drop_(source: Any, fn: Callable = identity, *,
          columns: Sequence[str] | None = None) -> Output:
    """``drop`` — remove these columns, keeping the rest in place.

    The complement of :func:`select_`, and strict about it: dropping a column
    that is not there is a typo, not a no-op, so it raises rather than quietly
    doing nothing.
    """
    _no_tool("drop", fn)
    if not columns:
        raise ValueError("drop needs columns= — the columns to remove")
    frame = rows(source)
    _require_columns("drop", frame, columns)
    dropped = set(columns)
    return _column_output("drop", frame, _columns_of(frame, [c for c in frame.columns
                                                            if c not in dropped]),
                          source=source)


def _rows_named(positions: list[int]) -> str:
    return f"row{'s' if len(positions) > 1 else ''} {', '.join(map(str, positions))}"


def _widen_columns(cells: list[Any], records: list[dict],
                   columns: Sequence[str] | None) -> list[str]:
    """The columns a widen writes, once the column's shape is checked.

    **Mappings** (dicts) by key: ``columns=`` chooses the keys, else the union
    of the keys, first seen first. **Sequences** (lists, tuples) by position,
    **as wide as the longest row** (owner, 2026-11-23, after pandas: widen.md
    U3, U11, U13; it was "never padded", PK6): a namedtuple names them,
    ``columns=`` names the positions, else ``var0, var1, …``. Mappings and
    sequences in one column are refused, naming the rows.
    """
    present = [(n, c) for n, (c, r) in enumerate(zip(cells, records))
               if r["status"] == "completed" and not (_is_missing(c) or c is ABSENT)]
    dicts = [n for n, c in present if isinstance(c, Mapping)]
    sequences = [(n, c) for n, c in present if isinstance(c, (tuple, list))]
    if dicts and sequences:
        raise ValueError(f"widen takes dicts or sequences (lists, tuples), not both: this "
                         f"column holds dicts ({_rows_named(dicts)}) and sequences "
                         f"({_rows_named([n for n, _ in sequences])})")
    if sequences:
        if columns:
            return list(columns)
        width = max(len(c) for _n, c in sequences)
        fields = next((getattr(c, "_fields", None) for _n, c in sequences
                       if getattr(c, "_fields", None)), None)
        if fields and len(fields) == width:
            return list(fields)
        # a position is a numeric name, so var0, var1, … as a source's are (L21, PK8)
        return [_column_name(i, i) for i in range(width)]
    if columns:
        return list(columns)
    # the union of the dicts' keys; a row that isn't one fails on its own
    return list(dict.fromkeys(k for _n, c in present if isinstance(c, Mapping) for k in c))


def _widen_cell(cell: Any, wanted: Sequence[str], spread: str) -> tuple[dict, str | None]:
    """Lift one cell into the wanted columns, with a per-row error or None.

    A mapping is matched by key, a sequence (a list, a tuple) by position; a
    key or position the cell lacks is **absent**, never a failure. A unit (a
    string, a number, an array), or a value not openable as it is (a set, a
    generator), fails its own row, naming why (widen.md U4, U7).
    """
    if _is_missing(cell) or cell is ABSENT:
        # No dict at all: every field absent, never a failure (C6).
        return {c: ABSENT for c in wanted}, None
    if isinstance(cell, Mapping):
        # A key the record lacks is absent, never a failure (J-D2).
        return {c: (cell[c] if c in cell else ABSENT) for c in wanted}, None
    if isinstance(cell, (tuple, list)):
        # a position the row lacks is absent (U13): ragged rows go to the longest
        return {c: (cell[i] if i < len(cell) else ABSENT) for i, c in enumerate(wanted)}, None
    failed = {c: None for c in wanted}
    if isinstance(cell, (set, frozenset)):
        return failed, (f"TypeError: widen opens a sequence by position, and a set has no "
                        f"order: sort it into a list first")
    if isinstance(cell, range) or inspect.isgenerator(cell) or inspect.isgeneratorfunction(cell):
        return failed, (f"TypeError: widen can't open a {type(cell).__name__} as it is (it is "
                        f"lazy): make it a list first")
    return failed, f"TypeError: widen takes a dict, a list or a tuple, got {type(cell).__name__}"


def widen_(source: Any, fn: Callable = identity, *, column: str | None = None,
           columns: Sequence[str] | None = None,
           replace: bool = False) -> Output:
    """``unnest_wider`` — one cell's fields become columns. n rows in, n rows out.

    The column-axis counterpart of :func:`expand_`, and the pair completes the
    unnesting story: ``expand`` makes a collection **longer** (one row per
    element), this makes a record **wider** (one column per field).

        value                          ->  city   temp
        {"city": "SF", "temp": 18}         SF     18

    The column it spreads: ``column`` (``mod.widen("info")``), else the only
    data column, else the one data column holding dicts; none or several is
    refused, naming them (B1, D31). One layer: a nested dict stays a value.

    Two kinds of cell widen, by two matching rules:

    - a **mapping** is matched **by key**: ``columns=`` names the fields, else
      they are the records' keys, known only once it runs.
    - a **sequence** (tuple/list) is matched **by position**. With ``columns=``
      it names the positions; **without it the columns default to** ``c0, c1,
      …`` (width = the longest row), so a column of tuples widens instead of
      failing. Positional names are unambiguous where a record's keys are not,
      which is why only this case is auto-named.

    Applies **no tool**. It runs per row, so it has a real ledger: a cell that is neither a mapping nor a
    sequence, or an explicitly declared field a cell cannot supply, is a
    **per-unit failure** — inspectable and re-drivable like any other.
    """
    _no_tool("widen", fn)
    frame = rows(source)
    blocked = _upstream_failures(source)
    spread = _spread_column(frame, column, source)

    cells: list[Any] = []
    records: list[dict] = []
    for index, row in _units(frame):
        if index in blocked:
            cells.append(None)
            records.append(_blocked(*blocked[index]))
            continue
        cell, record = _call(fn, {spread: row.get(spread)})
        cells.append(cell)
        records.append(record)

    wanted = _widen_columns(cells, records, columns)

    lifted: list[dict] = []
    for cell, record in zip(cells, records):
        if record["status"] != "completed":
            lifted.append({column: None for column in wanted})
            continue
        values, error = _widen_cell(cell, wanted, spread)
        lifted.append(values)
        if error:
            record["status"] = "failed"
            record["error"] = error

    # Each field's name (widen.md U17–U20): a string (an integer key is var1,
    # tidy.md T1); a "#" key loses it; two fields with one name, or a field
    # named like a column kept beside it (C4), are suffixed _1, and it is
    # said; replace=True lets a field take its column's place.
    named, said = widen_field_names(wanted, [c for c in frame.columns if c != spread], replace)

    # What the rows hold that the declared fields don't, and declared fields
    # that no row has (U15, U16), and fields that are probably values (U29).
    if columns:
        declared = set(columns)
        extra = list(dict.fromkeys(
            k for c, r in zip(cells, records) if r["status"] == "completed"
            and isinstance(c, Mapping) for k in c if k not in declared))
        longest = max((len(c) for c, r in zip(cells, records) if r["status"] == "completed"
                       and isinstance(c, (tuple, list))), default=0)
        if extra:
            said.append(f"field{'s' if len(extra) > 1 else ''} not among the declared columns, "
                        f"not added: {', '.join(map(str, extra))}")
        if longest > len(columns):
            said.append(f"positions past the {len(columns)} declared columns, not added: "
                        f"{len(columns)}–{longest - 1}")
    elif len(wanted) > 50:
        said.append(f"{len(wanted)} fields: the keys are probably values; to make them rows, "
                    f"unnest into rows instead (expand)")
    if not len(frame) and not columns:
        said.append("no rows: no fields to discover; declare them with columns=[…]")

    # Carried columns first, then the fields — the order `map` uses, and the
    # order a reader sees. With replace=True, a field takes its column's place.
    data = frame.copy()
    opened_nothing = not wanted and any(r["status"] != "completed" for r in records)
    if spread not in wanted and not opened_nothing:
        # its fields are the columns now (G10); but when nothing opened, it
        # stays, so its failed cells show (I1: they vanished with it)
        data = data.drop(columns=[spread])
    absent: dict = {}
    for column in wanted:
        values = [row[column] for row in lifted]
        name = named[column]
        absent[name] = [i for i, v in zip(frame.index, values) if v is ABSENT]
        data[name] = _typed([None if v is ABSENT else v for v in values], frame.index)
        if columns and len(frame) and len(absent[name]) == len(frame):
            said.append(f"declared field {name!r} is missing from every row: its cells are absent")
    empty = sum(1 for cell, record in zip(cells, records)
                if record["status"] == "completed" and (_is_missing(cell) or cell is ABSENT))
    out = Output(data=data, records=records, index=frame.index,
                 meta={"verb": "widen", "form": "column", "value_column": None,
                       "n_in": len(frame), "columns": list(data.columns),
                       "warnings": ([f"{empty} row{'s' if empty != 1 else ''} held no dict (None, "
                                     f"or no value): {'their' if empty != 1 else 'its'} fields are "
                                     f"absent"] if empty else []) + said})
    out.mark_absent(absent)
    return out


def _spread_column(frame: pd.DataFrame, column: str | None = None, source: Any = None) -> str:
    """The column ``widen`` spreads: *column*, else the only variable, else the
    one variable holding dicts. Refused when that can't be told (B1, D31)."""
    if column is not None:
        _require_columns("widen", frame, [column])
        return column
    names = variables(frame.columns)
    if len(names) == 1:
        return names[0]
    holding = [c for c in names
               if any(isinstance(v, Mapping) for v in frame[c] if not _is_missing(v))]
    if len(holding) == 1:
        return holding[0]
    sid = (source.meta.get("name") if isinstance(source, Output) else None) or "the input"
    which = (f"{', '.join(holding)} hold dicts" if holding else "none holds dicts")
    raise ValueError(f"widen which column? {sid!r} has {', '.join(map(str, names))} and "
                     f"{which}: name one, mod.widen({(holding or names or ['info'])[0]!r})")


def pack_(source: Any, fn: Callable = identity, *, columns: Sequence[str] | None = None,
          name: str = VALUE_COLUMN) -> Output:
    """``pack`` — a row's variables into one dict, whatever its width (R-D2).

    With ``columns=``, those; without, every variable. Never a ``#`` column:
    those are ids, not data. The other columns are kept. ``widen`` is its
    inverse.
    """
    _no_tool("pack", fn)
    frame = rows(source)
    chosen = list(columns) if columns else variables(frame.columns)
    forged = [c for c in chosen if is_id_column(c)]
    if forged:
        raise ValueError(f"pack can't pack {forged[0]!r}: `#` columns are ids, not variables")
    _require_columns("pack", frame, chosen)
    data = frame[[c for c in frame.columns if c not in chosen]].copy()
    # An absent cell is left out of the dict, so pack(widen(d)) is d (§9.1).
    data[name] = [{c: row.get(c) for c in chosen if row.get(c) is not ABSENT}
                  for _index, row in _units(frame, _absent_of(source))]
    return _column_output("pack", frame, data, source=source)


def slice_(source: Any, fn: Callable = identity, *, start: int = 0,
           stop: int | None = None, at: Sequence[int] | None = None) -> Output:
    """``slice`` — rows **by position**. The one selection no tool can express.

    A tool never sees its row index — not even with ``**row`` — so positional
    selection is not merely verbose without this verb, it is impossible. The
    nearest workaround was to put the position in a column at the source
    (``df.reset_index(names="row_no")``) and ``filter`` on it.

    Two forms, and they are exclusive::

        mod.slice(stop=10)            the first ten rows
        mod.slice(start=5, stop=10)   a half-open range, like Python's
        mod.slice(at=[0, 2, 4])       exactly these positions, in this order

    Applies **no tool**: it chooses rows without computing anything, so nothing
    can fail and the ledger records no attempt — the same reasoning as
    ``select`` and ``drop``.

    **Positional selection is brittle on purpose-built pipelines**: position 2
    is a different row the moment upstream data changes. ``filter`` with a
    predicate survives that and says in its ledger which rows it kept. Reach
    for this for "the first N" and fixed offsets, not for picking records.
    """
    _no_tool("slice", fn)
    if at is not None and (start or stop is not None):
        raise ValueError(
            "slice takes at= or start=/stop=, not both: one names positions, "
            "the other a range."
        )
    frame = rows(source)
    if at is not None:
        out_of_range = [p for p in at if not -len(frame) <= p < len(frame)]
        if out_of_range:
            raise IndexError(
                f"slice at={list(at)} names position(s) {out_of_range}, but the "
                f"input has {len(frame)} row(s)."
            )
        data = frame.iloc[list(at)]
    else:
        data = frame.iloc[start:stop]
    return _column_output("slice", frame, data, index=data.index, source=source)


def rename_(source: Any, fn: Callable = identity, *,
            columns: dict[str, str] | None = None) -> Output:
    """``rename`` — change column names, keeping their order and values.

    The missing piece between a step's output and the next tool's parameter
    names: without it, matching a column to a differently-named parameter took
    a ``map`` over ``identity`` and then a ``select``, two steps of pure
    plumbing. Applies **no tool**.

    Strict about a name that is not there, for the same reason ``drop`` is: it
    is a typo, not a no-op.
    """
    _no_tool("rename", fn)
    if not columns:
        raise ValueError("rename needs columns={old: new}")
    frame = rows(source)
    if callable(columns):
        # 008 C2: a tool maps each column name to its new one.
        columns = {c: columns(c) for c in variables(frame.columns) if columns(c) != c}
        if not columns:
            return _column_output("rename", frame, frame, source=source)
    _require_columns("rename", frame, list(columns))
    forged = [new for new in columns.values() if is_id_column(new)]
    if forged:
        # `#v` → a variable is allowed (it ends the trace); a variable → `#v` isn't.
        raise ValueError(f"rename can't name a column {forged[0]!r}: names starting "
                         f"with {ROW_ID!r} are core's id columns")
    clashes = [new for new in columns.values()
               if new in frame.columns and new not in columns]
    if clashes:
        raise ValueError(
            f"rename would overwrite existing column(s) "
            f"{', '.join(map(repr, clashes))}. Drop them first, or pick other "
            f"names — silently replacing a column loses it."
        )
    return _column_output("rename", frame, frame.rename(columns=dict(columns)),
                          source=source)


def copy_(source: Any, fn: Callable = identity, *,
          columns: dict[str, str] | None = None, lineage: dict | None = None) -> Output:
    """``copy`` — each named column into a new data column; the original stays.

    The one way lineage becomes data (CA-D, core-asks rule 25): a ``#`` column's
    copy holds the lineage as shown, the ancestor's row numbers. *lineage* is
    the input's, attached by the workflow when it runs. Applies **no tool**.
    """
    _no_tool("copy", fn)
    if not columns:
        raise ValueError("copy needs columns={old: new}")
    frame = rows(source)
    data = frame.copy()
    for old, new in columns.items():
        if is_id_column(new):
            raise ValueError(f"copy can't name a column {new!r}: names starting with "
                             f"{ROW_ID!r} are lineage, which core writes")
        if new in frame.columns:
            raise ValueError(f"copy would overwrite {new!r}; pick another name")
        if is_id_column(old):
            values = (lineage or {}).get(old)
            if values is None:
                raise SelectionError(f"there's no lineage {old!r} to copy (its lineage: "
                                     f"{', '.join(lineage or {}) or 'none'})")
            data[new] = pd.Series(list(values), index=frame.index, dtype=object)
        else:
            _require_columns("copy", frame, [old])
            data[new] = frame[old]
    return _column_output("copy", frame, data, source=source)


def sort_(source: Any, fn: Callable = identity, *, by: Sequence[str] | None = None,
          ascending: bool = True) -> Output:
    """``sort`` — reorder rows by one or more columns. Same rows, same columns.

    The index travels with its row, so a cell keeps its address and the ledger
    stays joinable — sorting moves rows about without renaming any of them.
    Applies **no tool**.
    """
    _no_tool("sort", fn)
    if not by:
        raise ValueError("sort needs by= — the column(s) to order on")
    frame = rows(source)
    if callable(by):
        # 008 C2: order by a tool's value per row.
        keys = pd.Series(_key_column(frame, by), index=frame.index)
        data = frame.loc[keys.sort_values(ascending=ascending, kind="stable").index]
        return _column_output("sort", frame, data, index=data.index, source=source)
    order = [by] if isinstance(by, str) else list(by)
    _require_columns("sort", frame, order)
    try:
        data = frame.sort_values(order, ascending=ascending, kind="stable")
    except TypeError as exc:
        # TF1: a column of values that can't be compared, said, not a raw error
        mixed = {c: sorted({type(v).__name__ for v in frame[c] if not _is_missing(v)})
                 for c in order}
        which = "; ".join(f"{c} holds {', '.join(t)}" for c, t in mixed.items() if len(t) > 1)
        raise ValueError(f"sort can't order values that can't be compared ({which or exc}): "
                         f"convert them to one type first") from None
    return _column_output("sort", frame, data, index=data.index, source=source)


def distinct_(source: Any, fn: Callable = identity, *,
              columns: Sequence[str] | None = None) -> Output:
    """``distinct`` — keep the first row of each duplicate group.

    With ``columns``, two rows are duplicates when those columns match; without
    it, when the whole row matches. Keeps the **first** occurrence and its
    index, so what survives is addressable. Applies **no tool**.
    """
    _no_tool("distinct", fn)
    frame = rows(source)
    if callable(columns):
        # 008 C2: two rows are duplicates when the tool gives them the same key.
        keys = list(_key_column(frame, columns))
    else:
        if columns:
            _require_columns("distinct", frame, list(columns))
        # Rows compare on their variables, never their `#` columns.
        subset = list(columns) if columns else variables(frame.columns)
        keys = [tuple(_hashable(v) for v in row)
                for row in frame[subset].itertuples(index=False, name=None)]
    members: dict = {}
    for row_id, key in zip(frame.index, keys):
        members.setdefault(_hashable(key), []).append(row_id)
    kept = [group[0] for group in members.values()]
    data = frame.loc[kept].copy()
    # The rows each kept row stands for (reshaping.md §5).
    data.insert(0, _id_column_for(source), pd.Series(list(members.values()),
                                                     index=data.index, dtype=object))
    return _column_output("distinct", frame, data, index=data.index,
                          source=source)


def _hashable(value: Any) -> Any:
    """*value*, or its repr when it can't be a dict key (a list in a cell)."""
    try:
        hash(value)
        return value
    except TypeError:
        return repr(value)


def _column_output(verb: str, frame: pd.DataFrame, data: pd.DataFrame,
                   index: Any = None, source: Any = None) -> Output:
    """The Output shared by every verb that rearranges without computing.

    Nothing ran, so every unit is trivially complete and ``attempts: 0`` says
    so. The ledger stays row-aligned, which keeps ``view()`` a clean join.

    *index* is for the verbs that choose **rows** (``slice``, ``sort``,
    ``distinct``): their ledger covers the rows that survived, since a row that
    was never selected has no unit to record. The column verbs leave it alone
    and keep one entry per input row.
    """
    ledger_index = frame.index if index is None else index
    # 008 C10: a row that failed upstream is carried through still failed —
    # rearranging it does not make it a value.
    blocked = _upstream_failures(source)
    records = [_blocked(*blocked[i]) if i in blocked
               else {"status": "completed", "error": None, "attempts": 0,
                     "seconds": 0.0} for i in ledger_index]
    return Output(data=data, records=records, index=ledger_index,
                  meta={"verb": verb, "form": "column", "value_column": None,
                        "n_in": len(frame), "columns": list(data.columns)})


def source_(value: Any, fn: Callable = identity, **_params) -> Output:
    """``source`` — start a flow, from a literal or a no-input tool.

    Making this a verb rather than a special case is what closes the algebra:
    every step is then (verb, tool, arguments), the first one included. With the
    default ``identity`` tool it **holds** a literal you assigned. With a real
    tool it **computes** the first grid from the tool's bound arguments and no
    input row — ``load_csv.bind(path=…)[mod.source()]`` — so loading data is a
    step in the workflow, saved and re-runnable, not something done outside it. A
    returned DataFrame becomes the step's rows and columns.
    """
    if is_identity(fn):
        return _wrapped(grid(value), value)
    # A no-input tool: an empty row lets `_d_apply` fill the bound arguments.
    # A tool that raises is a failed step, like any other unit — it no longer
    # escapes `run` (the run stops on it unless the step catches it).
    try:
        value, caught = _unwrap(fn({}))
    except _Tolerated as exc:
        return _source_failure(str(exc), caught=True)
    except Exception as exc:
        return _source_failure(f"{type(exc).__name__}: {exc}", caught=None)
    out = _wrapped(grid(value), value)
    if caught is not None:
        out.meta["notes"] = {i: {"error": f"caught {caught}; used the default",
                                 "caught": True} for i in out.data.index}
    return out


def _wrapped(out: Output, value: Any) -> Output:
    """Mark a source's one column that core made, ``value``, holding something
    that isn't a table: the step names it after itself (FT2, 012 C39). A
    DataFrame's columns are its own."""
    if not isinstance(value, (pd.DataFrame, pd.Series, Output)) \
            and list(out.data.columns) == [VALUE_COLUMN]:
        out.meta["wrapped"] = True
    return out


def _source_failure(error: str, caught: Any) -> Output:
    return Output(
        data=pd.DataFrame({VALUE_COLUMN: [None]}, index=[0], dtype=object),
        records=[{"status": "failed", "error": error, "attempts": 1,
                         "seconds": 0.0, "caught": caught}], index=[0],
        meta={"verb": "source", "form": "scalar", "value_column": None})


# Names used only inside functions, imported last so the modules can refer
# to each other (see grid.py).
from .system_tools import LEFT_OUT, empty_value, is_identity, reducer_form, rows_parameters  # noqa: E402
from .errors import SelectionError  # noqa: E402
from .output import _is_missing  # noqa: E402
from .modifiers import _d_apply  # noqa: E402
from .system_tools import _base  # noqa: E402
from .values import _optional_parts, _return_hint, record_items  # noqa: E402
from .output import (  # noqa: E402
    Output,
    ROW_ID,
    _blocked,
    _column_name,
    _is_missing,
    _normalize_missing,
    _str_columns,
    _tidy_columns,
    gap_cells,
    whole_float_gaps,
    widen_field_names,
    _typed,
    _upstream_failures,
    ABSENT,
    is_id_column,
    variables,
)
from .references import _apply_selection, rows  # noqa: E402
