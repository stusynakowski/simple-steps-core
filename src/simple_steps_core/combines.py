"""Combines: join, stack and zip_, the operations that read several steps.

Moved from grid.py unchanged (phase 2 of docs/design/cleanup-plan.md).
"""

from __future__ import annotations

from typing import Any
import pandas as pd


# ─────────────────────────────────────────────────────────────────────────
# Combine verbs — join / stack / zip, operations in their own right (005 B)
# ─────────────────────────────────────────────────────────────────────────
# A combine reads more than one grid and applies no tool, so it is not a
# modifier: it is built by a constructor (`join(a, b, on=...)`) and stored as
# its own tool_id with the grids in `Operation.inputs`. The config is literal;
# the grids are references in `inputs`, never in modifiers.
def _variables_only(frames: list[pd.DataFrame]) -> list[pd.DataFrame]:
    """`join` and `stack` make new rows, so their inputs' `#` columns don't
    describe them. They will write their own (reshaping.md §5.1, step 4)."""
    return [f[[c for c in f.columns if not is_id_column(c)]] for f in frames]


def own_id_columns(names: list[str]) -> list[str]:
    """The `#` column a join or stack writes for each input: `#a`, `#b`; a step
    read twice gets `#a_1`, `#a_2` (reshaping.md §5)."""
    base = [f"{ROW_ID}{n}" for n in names]
    out, seen = [], {}
    for b in base:
        if base.count(b) > 1:
            seen[b] = seen.get(b, 0) + 1
            out.append(f"{b}_{seen[b]}")
        else:
            out.append(b)
    return out


def _input_names(frames: list[pd.DataFrame]) -> list[str]:
    return [f.attrs.get("name") or f"input{i + 1}" for i, f in enumerate(frames)]


def _ids_as_column(frame: pd.DataFrame, values: list) -> pd.Series:
    return pd.Series(values, index=frame.index, dtype=object)


def _combine_stack(frames: list[pd.DataFrame], config: dict) -> pd.DataFrame:
    own = own_id_columns(_input_names(frames))
    parts = []
    for n, (frame, plain) in enumerate(zip(frames, _variables_only(frames))):
        part = plain.copy()
        for m, column in enumerate(own):     # each row: the row it came from, in its input
            part.insert(m, column, _ids_as_column(
                part, list(frame.index) if m == n else [None] * len(part)))
        parts.append(part)
    # A column one input doesn't have is absent in that input's rows, and the
    # column keeps its type (reshaping.md §9.1, G2): the gap is filled with None
    # before the rows meet, so pandas never turns an int into a float.
    absent, offset = {}, 0
    if config.get("join", "outer") == "outer":
        union = list(dict.fromkeys(c for part in parts for c in part.columns))
        for n, part in enumerate(parts):
            for c in union:
                if c not in part.columns:
                    absent.setdefault(c, []).extend(range(offset, offset + len(part)))
                    part[c] = pd.Series([None] * len(part), index=part.index, dtype=object)
            parts[n] = part[union]
            offset += len(part)
    out = pd.concat(parts, axis=0, join=config.get("join", "outer"), ignore_index=True)
    # JN4 (joins.md): a column whose values are of one type in one input and
    # another in the next is mixed now: said, never silently
    said = []
    names = _input_names(frames)
    for c in out.columns:
        if is_id_column(c):
            continue
        kinds = {}
        for name, frame in zip(names, _variables_only(frames)):
            if c in frame.columns:
                seen = sorted({type(v).__name__ for v in frame[c] if not _is_missing(v)})
                if seen:
                    kinds[name] = seen
        if len({tuple(k) for k in kinds.values()}) > 1:
            said.append(f"{c} is mixed now: " + ", ".join(
                f"{name!r} has {' | '.join(k)}" for name, k in kinds.items()))
    typed = _retyped(out, absent)
    if said:
        typed.attrs["said"] = said
    return typed


def _row_lookup(frame: pd.DataFrame) -> dict:
    """row id → row id. Ids match exactly: ``1`` is not ``"1"`` (reshaping.md §6)."""
    return {i: i for i in frame.index}


def _combine_zip(frames: list[pd.DataFrame], config: dict) -> pd.DataFrame:
    """Put grids side by side, **row id to row id** — strictly (009 decision 2).

    Each row of the finest grid (the one whose ids are derived from the
    others', e.g. ``expand`` items ``1.0``, ``1.1``) is paired with the row of
    the same id in every other grid, or with the row it was derived from. The
    result keeps the finest grid's rows and ids; with no finer grid, the first.

    **No row is ever dropped silently.** A row with no match fails the step,
    and so does a row of a same-level grid that nothing matched — use ``join``
    for partial matches. Only a parent grid may have rows nothing points to (a
    row that expanded to nothing). Grids that share no row ids are refused:
    rows are never paired by position (K19).
    """
    names = [f.attrs.get("name") or f"input {i + 1}" for i, f in enumerate(frames)]
    traces = [{} if config.get("match_ids") else (f.attrs.get("traces") or {}) for f in frames]

    def finer(i: int, j: int) -> bool:
        """Do *i*'s rows come from *j*'s, and not the other way round?"""
        return traces[i].get(j) is not None and traces[j].get(i) is None

    # The finest grid (an expand's items, say) leads: each of its rows is
    # paired with the row of every other grid it came from, found through its
    # `#` columns. With none finer, the first leads and rows pair by id.
    primary = max(range(len(frames)),
                  key=lambda i: (sum(finer(i, j) for j in range(len(frames))), -i))
    target = frames[primary].index
    keys = list(target)
    aligned, picked_ids = [], []
    for i, frame in enumerate(frames):
        if i == primary:
            aligned.append(frame)
            picked_ids.append(list(frame.index))
            continue
        lookup = _row_lookup(frame)
        traced = traces[primary].get(i)
        wanted = list(traced) if traced is not None else keys
        related = any(k in lookup for k in wanted if k is not None)
        if not related and len(frame):
            # K19: rows pair by id, never by position (docs/design/row-ids.md §5).
            raise ValueError(
                f"zip_ pairs rows by id, and {names[primary]!r} and {names[i]!r} "
                f"share none ({_rows_text([str(x) for x in list(target)[:3]])} … vs "
                f"{_rows_text([str(x) for x in list(frame.index)[:3]])} …). "
                "Use join to match them on a column")
        picked, unmatched, used = [], [], set()
        for key, want in zip(keys, wanted):
            if want is None or want not in lookup:
                unmatched.append(key)
                continue
            picked.append(lookup[want])
            used.add(want)
        if unmatched:
            raise ValueError(
                f"zip_ pairs rows by id: {_rows_text(unmatched)} of {names[primary]!r} "
                f"{'has' if len(unmatched) == 1 else 'have'} no matching row in "
                f"{names[i]!r}. For a partial match, use join")
        if not finer(primary, i):         # a coarser grid may have rows nothing points to
            extra = [k for k in lookup if k not in used]
            if extra:
                raise ValueError(
                    f"zip_ pairs rows by id: {_rows_text(extra)} of {names[i]!r} "
                    f"{'has' if len(extra) == 1 else 'have'} no matching row in "
                    f"{names[primary]!r}. For a partial match, use join")
        out = frame.loc[picked]
        out.index = target
        aligned.append(out)
        picked_ids.append(picked)
    clash = _zip_clash([(names[i], list(f.columns)) for i, f in enumerate(frames)])
    if clash:
        raise ValueError(clash)                  # 010 C22: never keep one silently
    data = pd.concat(aligned, axis=1)
    # Grids of one origin share their `#` columns: keep one of each (§5.1).
    data = data.loc[:, ~(data.columns.duplicated() & [is_id_column(c) for c in data.columns])]
    data.attrs["zip_picked"] = picked_ids        # for carrying each cell's state
    return data


def _zip_clash(named: list[tuple[str, list]]) -> str | None:
    """The first column two zipped grids share, as a problem — or None (010 C22)."""
    owner: dict = {}
    for name, columns in named:
        for c in columns:
            if is_id_column(c):
                continue                         # merged, not collided (§5.1)
            if c in owner and owner[c] != name:
                return (f"zip_: {c!r} is in both {owner[c]!r} and {name!r}; rename "
                        f"one (mod.name(…) or mod.rename)")
            owner.setdefault(c, name)
    return None


def _rows_text(keys: list) -> str:
    keys = [str(k) for k in keys]
    shown = ", ".join(keys[:5]) + ("…" if len(keys) > 5 else "")
    return f"row{'s' if len(keys) > 1 else ''} {shown}"


def _combine_join(frames: list[pd.DataFrame], config: dict) -> pd.DataFrame:
    problem = next((f.attrs["on_problem"] for f in frames if f.attrs.get("on_problem")), None)
    if problem:
        raise ValueError(problem)
    own = own_id_columns(_input_names(frames))
    left, right = _variables_only(frames)
    keys = config.get("on")
    on_lineage = all("on_values" in f.attrs for f in frames)
    if on_lineage:
        # a join on lineage (S5e): one row with one row, matched by row number
        # through a temporary key (a group's list is refused before this)
        left = left.assign(**{_ON: frames[0].attrs["on_values"]})
        right = right.assign(**{_ON: frames[1].attrs["on_values"]})
        keys = _ON
    merge_on = keys
    keys = {keys} if isinstance(keys, str) else set(keys or [])
    sfx = tuple(config.get("suffixes") or ("_left", "_right"))
    sides = []                                   # each side's columns, as named after the merge
    ints = set()                                 # of those, the ones that were ints before the merge
    for this, other, s in ((left, right, sfx[0]), (right, left, sfx[1])):
        named = {c: c if c not in other.columns else f"{c}{s}" for c in this.columns if c not in keys}
        sides.append(list(named.values()))
        ints |= {named[c] for c in named if pd.api.types.is_integer_dtype(this[c].dtype)}
    left = left.assign(**{own[0]: _ids_as_column(left, list(frames[0].index))})
    right = right.assign(**{own[1]: _ids_as_column(right, list(frames[1].index))})
    suffixes = tuple(config.get("suffixes") or ("_left", "_right"))
    out = pd.merge(left, right, on=merge_on,
                   how=config.get("how", "inner"),
                   suffixes=suffixes).reset_index(drop=True)
    if on_lineage:
        out = out.drop(columns=[_ON])
    for column in own:                       # each row's pair of input rows, in front
        ids = out.pop(column)
        out.insert(own.index(column), column,
                   pd.Series([None if pd.isna(v) else v for v in ids], index=out.index, dtype=object))
    # The side a row has no partner on is absent there, and keeps its type (§9.1).
    absent = {}
    for column, names in zip(own, sides):
        missing = [i for i, v in zip(out.index, out[column]) if v is None]
        for c in names:
            if c in out.columns and missing:
                absent[c] = missing
    if on_lineage:
        out, absent, ints = _merge_shared(out, absent, ints, left, right, sfx)
    return _retyped(out, absent, ints)


#: A join on lineage matches through this column, dropped once matched.
_ON = "__on__"


def _merge_shared(out: pd.DataFrame, absent: dict, ints: set, left: pd.DataFrame,
                  right: pd.DataFrame, sfx: tuple) -> tuple:
    """In a join on lineage, a column both sides have with the same values on
    every matched row came through from the shared ancestor: it appears once
    (CA-C). One that differs keeps both, suffixed."""
    for c in [c for c in left.columns if c in right.columns and c != _ON]:
        a, b = f"{c}{sfx[0]}", f"{c}{sfx[1]}"
        if a not in out.columns or b not in out.columns or c in out.columns:
            continue                     # c taken (a side had c_left and c): keep both
        pairs = [(x, y) for x, y in zip(out[a], out[b]) if not _is_missing(x) and not _is_missing(y)]
        if any(x != y for x, y in pairs):
            continue
        out[a] = [y if _is_missing(x) else x for x, y in zip(out[a], out[b])]
        out = out.drop(columns=[b]).rename(columns={a: c})
        gone = set(absent.pop(a, [])) & set(absent.pop(b, []))
        if gone:
            absent[c] = sorted(gone, key=list(out.index).index)
        if a in ints or b in ints:
            ints = (ints - {a, b}) | {c}
    return out, absent, ints


def _retyped(out: pd.DataFrame, absent: dict, ints: set = frozenset()) -> pd.DataFrame:
    """*out* with gaps as None in typed columns (an int stays an int), and the
    absent cells named for the step's states. *ints* names columns that were
    ints before a merge filled their gaps with ``NaN`` and made them floats (R8)."""
    for c in absent:
        values = [None if _is_missing(v) else v for v in out[c]]
        if c in ints:
            values = [None if v is None else int(v) for v in values]
        out[c] = _typed(values, out.index)
    out.attrs["absent"] = absent
    return out


#: Each combine verb: how it folds row counts (for staging), the minimum grids
#: it reads, and the function that performs it. Keyed by the tool_id a combine
#: Operation carries.
COMBINE: dict[str, dict] = {
    "stack": {"rows": "sum", "min_inputs": 1, "apply": _combine_stack},
    "zip":   {"rows": "same", "min_inputs": 2, "apply": _combine_zip},
    "join":  {"rows": "unknown", "min_inputs": 2, "apply": _combine_join},
}


def is_combine(operation: Operation) -> bool:
    """True for a ``join``/``stack``/``zip`` — a multi-grid operation."""
    return operation.tool in COMBINE


def _combine_op(kind: str, grids: tuple, config: dict) -> Operation:
    refs = tuple(g if isinstance(g, StepRef) else StepRef(str(g)) for g in grids)
    return Operation(tool=kind, arguments=config,
                     input=refs[0] if refs else None, inputs=refs)


def stack(*grids: Any, join: str = "outer") -> Operation:
    """Append the rows of several grids — a vertical concat. The row count is the
    **sum**; columns are the union (``join="inner"`` keeps only shared ones)."""
    return _combine_op("stack", grids, {"join": join})


def zip_(*grids: Any, match_ids: bool = False) -> Operation:
    """Put grids side by side, each row beside the rows it matches.

    Rows match only as core recorded it (docs/design/reshaping.md §6): the
    same rows (one origin), or a row and the one it came from. Anything else
    is refused when the step is declared. ``match_ids=True`` is you vouching
    that the grids number the same samples the same way: their ids must then
    be the same set, of the same type. Named ``zip_`` so it does not shadow
    the builtin ``zip``."""
    return _combine_op("zip", grids, {"match_ids": True} if match_ids else {})


def join(left: Any, right: Any, *, on: Any = None, how: str = "inner",
         suffixes: Any = ("_left", "_right")) -> Operation:
    """Merge two grids on a shared key, like ``pd.merge``. The row count is
    **unknown** until it runs (1:1, 1:many, many:many); columns are the union,
    with ``suffixes`` applied to any non-key collision."""
    for key in (on if isinstance(on, (list, tuple)) else [on]):
        if isinstance(key, ResRef):
            raise TypeError(f"join(on=res[{key.name!r}]): join applies no tool, so it takes no resource")
        if isinstance(key, StepRef):
            raise TypeError(f"join(on={key.id!r}): join(on=…) is a setting, and settings are "
                            "literals, the key column's name, on=\"city\". The steps it "
                            "combines go first, as wf[\"…\"]")
    return _combine_op("join", (left, right),
                       {"on": on, "how": how, "suffixes": list(suffixes)})


def _combine_columns(operation: Operation, schemas: list[list[str]]) -> list[str]:
    """Predicted output columns of a combine, folded from its inputs' schemas."""
    if operation.tool in ("join", "stack"):
        # They make new rows: their inputs' `#` columns don't describe them,
        # and they write their own, in front (reshaping.md §5).
        own = own_id_columns([str(g) for g in operation.inputs])
        schemas = [[c for c in s if not is_id_column(c)] for s in schemas]
    if operation.tool == "join":
        on = operation.arguments.get("on")
        keys = [on] if isinstance(on, str) else list(on or [])
        suffixes = operation.arguments.get("suffixes") or ["_left", "_right"]
        left, right = schemas
        out = list(left)
        for c in right:
            if c in keys:
                continue
            if c in left:                       # collision — pandas suffixes both
                if c in out:
                    out[out.index(c)] = f"{c}{suffixes[0]}"
                out.append(f"{c}{suffixes[1]}")
            else:
                out.append(c)
        return own + out
    out: list[str] = list(own) if operation.tool == "stack" else []   # stack / zip: union
    for schema in schemas:
        for c in schema:
            if c not in out:
                out.append(c)
    return out


def _stage_combine(operation: Operation, workflow: "Workflow | None") -> Output:
    """Stage a combine from its inputs' predicted schemas and row counts."""
    spec = COMBINE[operation.tool]
    steps = ([] if workflow is None
             else [workflow.steps.get(str(g)) for g in operation.inputs])
    schemas: list[list[str]] = []
    counts: list[Any] = []
    for st in steps:
        if st is None:
            schemas.append([]); counts.append(None); continue
        basis = workflow.basis(st.name)                 # its plan (PL)
        schemas.append(predicted_columns(basis))
        counts.append(basis.meta.get("expected")
                      if basis.meta.get("staged") else len(basis.data))
    columns = _combine_columns(operation, schemas)
    columns_open = any(st is None or columns_unknown(workflow.basis(st.name)) for st in steps)
    on = operation.arguments.get("on") if operation.tool == "join" else None
    if isinstance(on, str) and is_id_column(on):
        columns_open = True           # shared columns merge when their values agree (S5e)
    rule, expected = spec["rows"], None
    known = bool(counts) and all(c is not None for c in counts)
    if rule == "sum" and known:
        expected = sum(counts)
    elif rule == "same" and known and len(set(counts)) == 1:
        expected = counts[0]
    index = list(range(expected)) if expected is not None else []
    records = [{"status": "staged", "error": None, "attempts": 0, "seconds": 0.0}
               for _ in index]
    return Output(
        data=pd.DataFrame({c: [None] * len(index) for c in columns or [VALUE_COLUMN]},
                          index=index),
        records=records, index=index,
        meta={"verb": operation.tool, "form": "column", "value_column": None,
              "staged": True, "problems": (), "n_in": None, "expected": expected,
              "rows_rule": rule, "columns": columns, "columns_open": columns_open},
    )


def _run_combine(operation: Operation, frames: list[pd.DataFrame]) -> Output:
    """Apply a combine to its (already-run) input grids — no tool, so every
    output row is trivially complete."""
    data = COMBINE[operation.tool]["apply"](frames, operation.arguments)
    absent = data.attrs.pop("absent", {})
    said = data.attrs.pop("said", [])
    records = [{"status": "completed", "error": None, "attempts": 0,
                "seconds": 0.0} for _ in range(len(data))]
    out = Output(data=data, records=records, index=data.index,
                 meta={"verb": operation.tool, "form": "column",
                       "value_column": None, "n_in": None,
                       "columns": list(data.columns), "warnings": list(said)})
    out.mark_absent(absent)
    return out


# Names used only inside functions, imported last so the modules can refer
# to each other (see grid.py).
from .checks import columns_unknown, predicted_columns  # noqa: E402
from .operation import Operation  # noqa: E402
from .output import Output, VALUE_COLUMN  # noqa: E402
from .references import ResRef, StepRef  # noqa: E402
from .output import ROW_ID, _is_missing, _typed, is_id_column  # noqa: E402
from .workflow import Workflow  # noqa: E402
