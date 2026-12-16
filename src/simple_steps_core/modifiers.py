"""Modifiers: the modifier kinds, their run-time decorators, Modifier and mod.

Moved from grid.py unchanged (phase 2 of docs/design/cleanup-plan.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field
import threading
from typing import Any
from typing import Callable
from typing import Sequence
import inspect

import pandas as pd

from .output import ABSENT  # noqa: E402
from .verbs import (
    auto_,
    collapse_,
    distinct_,
    drop_,
    expand_,
    filter_,
    group_,
    map_,
    rename_,
    copy_,
    select_,
    slice_,
    sort_,
    source_,
    sweep_,
    table_,
    widen_,
    pack_,
)


# ─────────────────────────────────────────────────────────────────────────
# Compiling a stack into real runtime decorators
# ─────────────────────────────────────────────────────────────────────────
# The stack is stored as data so staging and serialization work. At run time
# it is *applied* — each modifier is a genuine higher-order function, wrapped
# innermost-first, exactly as `@` would have done at definition time.
#
# Two kinds, distinguished by what they do to the signature:
#   shape verbs       lift it:      (a -> b)  becomes  ([a] -> Output)
#   execution mods    preserve it:  (a -> b)  stays    (a -> b)
def _d_name(fn: Callable, *, to: Any = None, pattern: str | None = None) -> Callable:
    """``mod.name("temp_f")`` — what the step's output column is called (G12).

    A naming modifier wraps nothing: the name it gives is the shape verb's
    output column (see :attr:`Operation.shape_verb`). The last one written wins
    (owner, 2026-10-27).
    """
    return fn


def _d_retry(fn: Callable, *, times: int) -> Callable:
    """Preserves the signature; retries whatever it wraps."""
    def run(x):
        last = None
        for _ in range(times + 1):
            try:
                return fn(x)
            except Exception as exc:
                last = exc
        # Every attempt failed: the note says retry gave up, and how often (G7).
        last.where, last.attempts = "retry", times + 1
        raise last
    run.__name__ = f"retry({getattr(fn, '__name__', 'fn')})"
    return run


#: "No default given" to `mod.try_except` — distinct from `default=None`.
_NO_DEFAULT = object()


def _caught_by(exc: BaseException, on: Sequence[str] | None) -> bool:
    """Is *exc* one of the exception types named in ``on=`` (any, when None)?"""
    if not on:
        return True
    names = {on} if isinstance(on, str) else set(on)
    return any(k.__name__ in names for k in type(exc).__mro__)


def _d_try_except(fn: Callable, *, default: Any = _NO_DEFAULT,
                  on: Sequence[str] | None = None) -> Callable:
    """``mod.try_except(default=0, on=[ValueError])`` — let a unit's failure through.

    Without it, a failed row stops ``run_all``. With it, a caught failure
    either becomes ``default`` (the row completes; the error stays in the
    ledger) or, with no default, the row stays failed and the run carries on —
    rows that read it downstream are blocked, not run. ``on=`` limits which
    exceptions are caught; others still stop the run. Order is semantics:
    ``[mod.try_except(…), mod.retry(times=2)]`` retries first.
    """
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (_Tolerated, _Stopped):
            raise
        except Exception as exc:
            if not _caught_by(exc, on):
                raise
            error = f"{type(exc).__name__}: {exc}"
            if default is not _NO_DEFAULT:
                return _Caught(default, error)
            raise _Tolerated(error) from exc
    run.__name__ = f"try_except({getattr(fn, '__name__', 'fn')})"
    return run


#: The types ``mod.cast`` converts a column to, by name (S3, core-asks L51b).
CASTS: dict[str, Callable] = {"str": str, "int": int, "float": float, "bool": bool}


#: The words text converts to a bool from (expression-grammar/convert.md CV9).
_BOOL_WORDS = {"true": True, "false": False, "yes": True, "no": False, "1": True, "0": False}


def _cast_cell(value: Any, to: str) -> Any:
    """*value* as type *to*, **keeping its meaning exactly, or failing**
    (convert.md CV1: no truncation, no rounding, no "anything non-empty is
    true"); an absent or missing cell stays as it is (CV13)."""
    import json
    import numbers

    if value is None or value is ABSENT or (isinstance(value, float) and value != value):
        return value
    if hasattr(value, "item") and getattr(value, "ndim", None) == 0:
        value = value.item()                          # a numpy scalar is a number
    if to == "int":
        if isinstance(value, str):
            text = value.strip()
            try:
                return int(text)
            except ValueError:
                try:
                    number = float(text)              # "2.0" is the whole number 2 (CV6)
                except ValueError:
                    raise ValueError(f"{value!r} isn't a number") from None
                value = number
        if isinstance(value, float) and not value.is_integer():
            raise ValueError(f"{value!r} isn't a whole number")
        return int(value)
    if to == "float" and isinstance(value, numbers.Integral) and not isinstance(value, bool):
        if float(value) != value:                     # past 2**53: not held exactly (CV7)
            raise ValueError(f"{value!r} is too large to hold exactly as a float")
        return float(value)
    if to == "bool":
        if isinstance(value, str):
            word = value.strip().lower()
            if word not in _BOOL_WORDS:
                raise ValueError(f"{value!r} isn't true or false (or yes, no, 1, 0)")
            return _BOOL_WORDS[word]
        if isinstance(value, numbers.Number) and not isinstance(value, bool):
            if value not in (0, 1):                   # 2 isn't True (CV10)
                raise ValueError(f"{value!r} isn't 0 or 1")
            return bool(value)
    if to == "str" and isinstance(value, (list, tuple, dict)):
        try:                                          # a structure as text: JSON (CV12)
            return json.dumps(value)
        except (TypeError, ValueError):
            raise ValueError(f"a {type(value).__name__} that JSON can't hold: write it "
                             f"as text with a tool") from None
    if to == "str" and (isinstance(value, (set, frozenset)) or hasattr(value, "__array__")
                        or hasattr(value, "to_frame") or hasattr(value, "__next__")):
        # a structure with no text of its own (a set, an array, a table): a
        # unit such as a date keeps its own text
        raise ValueError(f"a {type(value).__name__} has no text of its own here: write it "
                         f"as text with a tool")
    return CASTS[to](value)


def _d_cast(fn: Callable, **columns: str) -> Callable:
    """``mod.cast(n="str")`` — convert input columns before the tool sees them
    (S3, core-asks L51b), so a parameter binds the column by its new type.

    Written before the verb it gets the input grid: each named column is
    converted, and a cell that doesn't convert is a failed cell, so only its
    row is blocked, saying why. Written after it, it gets one row at a time.
    """
    from .output import Output, _state_column

    def convert_grid(source: Any) -> Any:
        if not isinstance(source, Output):
            return source
        data, states = source.data.copy(), source.states.copy()
        notes = dict(source.meta.get("notes") or {})
        for column, to in columns.items():
            if column not in data.columns:
                continue
            marks = list(states[column].astype(str))
            values = []
            for n, (i, cell) in enumerate(data[column].items()):
                try:
                    values.append(_cast_cell(cell, to) if marks[n] == "known" else cell)
                except (TypeError, ValueError) as exc:
                    values.append(None)
                    marks[n] = "failed"
                    if "error" not in notes.get(i, {}):     # the column written, first
                        notes[i] = {**notes.get(i, {}), "error": f"cast {column} to {to}: {exc}",
                                    "where": "cast"}
            data[column] = pd.Series(values, index=data.index, dtype=object)
            states[column] = _state_column(marks, data.index)
        return Output(data, states, {**source.meta, "notes": notes})

    def run(*args, **kwargs):
        if args and isinstance(args[-1], dict):          # after the verb: one row
            *leading, row = args
            row = {k: _cast_cell(v, columns[k]) if k in columns else v for k, v in row.items()}
            return fn(*leading, row, **kwargs)
        if args:                                         # before it: the input grid
            return fn(*(*args[:-1], convert_grid(args[-1])), **kwargs)
        return fn(*args, **kwargs)
    run.__name__ = f"cast({getattr(fn, '__name__', 'fn')})"
    return run


#: What auto's breaker stops after (009 decision 4).
BREAKER_AFTER = 5


def _d_breaker(fn: Callable, *, after: int | None = BREAKER_AFTER) -> Callable:
    """``mod.breaker(after=5)`` — stop a step after *after* failures in a row.

    Cheap failures (009 §7): one bad row never trips it, but a systematic
    error — a bad API key, a broken tool — costs *after* calls instead of one
    per row. Once tripped, the rest of the step's units are recorded as *"not
    run: stopped after 5 failures in a row (…)"* with no call made; work
    already done is kept. ``after=None`` never stops early. Auto adds
    ``breaker(after=5)`` to row-wise steps; writing one replaces that default.
    """
    if after is None:
        return fn
    state = {"streak": 0, "kind": None, "first": None, "tripped": None}

    def run(*args, **kwargs):
        if state["tripped"]:
            raise _Stopped(state["tripped"])
        try:
            value = fn(*args, **kwargs)
        except Exception as exc:
            text = str(exc) if isinstance(exc, _Tolerated) else f"{type(exc).__name__}: {exc}"
            kind = text.split(":", 1)[0]
            if kind == state["kind"]:
                state["streak"] += 1
            else:
                state.update(streak=1, kind=kind, first=text)
            if state["streak"] >= after:
                state["tripped"] = (f"not run: stopped after {after} failures in a "
                                    f"row ({state['first']})")
            raise
        state.update(streak=0, kind=None)
        return value
    run.__name__ = f"breaker({getattr(fn, '__name__', 'fn')})"
    return run


def _d_expect(fn: Callable, *, rows: int | None = None, min_rows: int | None = None,
              max_rows: int | None = None, columns: Any = None,
              more_columns: bool = False) -> Callable:
    """``mod.expect(…)`` — what the author knows the step's output will be (008 C9).

    It changes nothing about how the tool runs. Staging uses it as the plan
    (marked ``stated``), declaration refuses it when it contradicts what core
    already knows, and the run fails the step when the output doesn't match.
    ``columns`` is a list of names, or ``{name: type}``; ``more_columns=True``
    says those are some of the columns, not all.
    """
    return fn


class TimedOut(Exception):
    """A call ran past its ``timeout``. Its note says ``where: timeout``."""

    where = "timeout"


def _d_timeout(fn: Callable, *, seconds: float) -> Callable:
    """``mod.timeout(seconds=1)`` — a call past *seconds* fails (K18).

    The call runs in a worker thread with a deadline (phase4-plan.md A-D2).
    Python can't stop a thread, so a call past it may finish in the
    background; its result is dropped, and the row has failed already.
    """
    def run(*args, **kwargs):
        box: dict = {}

        def work():
            try:
                box["value"] = fn(*args, **kwargs)
            except BaseException as exc:   # handed back to the caller's thread
                box["error"] = exc

        worker = threading.Thread(target=work, daemon=True)
        worker.start()
        worker.join(seconds)
        if worker.is_alive():
            raise TimedOut(f"took longer than {seconds}s")
        if "error" in box:
            raise box["error"]
        return box["value"]
    run.__name__ = f"timeout({getattr(fn, '__name__', 'fn')})"
    return run


class _FromRow:
    """An argument bound to a column of the input: the tool gets the row's
    cell, as a parameter named for a column does (K19, S3)."""

    def __repr__(self) -> str:
        return "FROM_ROW"


FROM_ROW = _FromRow()


def _int_parameters(fn: Callable, parameters: Any) -> set[str]:
    """The parameters *fn* declares as ``int`` (or ``int | None``), never
    ``bool``: the ones a whole float is passed to as an int (D68). A
    ``float`` parameter needs nothing: an int already is one (PEP 484)."""
    import typing
    from .values import _optional_parts
    try:
        hints = typing.get_type_hints(fn)
    except Exception:                                # unresolvable: what's written
        hints = {n: p.annotation for n, p in parameters.items()}
    return {n for n in parameters
            if _optional_parts(hints.get(n, inspect.Parameter.empty))[1] is int}


def _as_int(name: str, value: Any) -> Any:
    """D68: a value given to an ``int`` parameter as it is, not as pandas
    stored it. A whole float (``3.0``, pandas' spelling of an integer in a
    column with a gap) is the int ``3``; a float with a fraction fails its
    cell, never rounded; anything else is passed as it is."""
    import numpy as np
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (float, np.floating)):
        return value
    if value != value:                               # NaN: a gap is None (008 C14)
        return None
    if float(value).is_integer():
        return int(value)
    raise ValueError(f"{name} takes an int, and {value!r} is not a whole number "
                     f"(a value is never rounded): accept float, or convert it first")


def _d_apply(fn: Callable, **literals) -> Callable:
    """Innermost decoration: hand the tool the columns it actually asked for.

    **Supplying rows is the modifier's job, not the tool's.** A tool declares
    the values it needs and nothing else::

        @tool
        def score(n, weight=1):        # not  def score(row): row["n"] * 10
            return n * 10 * weight

    ``map`` then binds each row's columns to those parameters by name — the
    same thing the engine's ``_run_item`` does when it sets ``kwargs[arg] =
    item``. Without this a tool has to name the row twice, once as a parameter
    and once as a lookup, which makes it unusable unmapped and hard-codes the
    column name in the body.

    Rules:

    * columns bind to parameters **by name**; anything the tool does not
      declare is simply not passed. A parameter with a default takes a column
      only when bound to it (``FROM_ROW``), never by name (core-asks L50c):
      ``scale(x, factor=2)`` keeps its 2 though the input has ``factor``;
    * a tool with ``**kwargs`` receives the whole row, for the cases that
      genuinely want it (``identity``);
    * bound arguments fill the rest, and an explicit argument **wins** a name
      collision with a column (008 N2): the step says ``city="NYC"``, so the
      tool gets ``"NYC"`` whether or not the input happens to have a ``city``;
    * a non-dict input (an unorchestrated step over a bare value) is passed
      positionally, since there are no columns to bind.

    ``*leading`` carries ``collapse``'s accumulator, the one verb whose tool
    takes something before the row.
    """
    try:
        parameters = inspect.signature(fn).parameters
    except (TypeError, ValueError):                  # builtins have no signature
        parameters = {}
    wants_everything = any(p.kind is inspect.Parameter.VAR_KEYWORD
                           for p in parameters.values())
    declared = set(parameters)
    whole = _int_parameters(fn, parameters)

    def run(*args):
        *leading, row = args
        if not isinstance(row, dict):
            return fn(*leading, row, **literals)
        merged = {**row, **{k: v for k, v in literals.items() if v is not FROM_ROW}}
        bound = merged if wants_everything else {
            k: v for k, v in merged.items() if k in declared
            and (k in literals or parameters[k].default is inspect.Parameter.empty
                 or getattr(parameters[k].default, "binds_by_name", False))
        }
        # An absent cell (reshaping.md §9.1): the parameter's default, as for a
        # missing argument, else None. A **kwargs tool just doesn't get the key.
        for k in [k for k, v in bound.items() if v is ABSENT]:
            p = parameters.get(k)
            if wants_everything and p is None or (p is not None and p.default is not inspect.Parameter.empty):
                del bound[k]
            else:
                bound[k] = None
        for k in whole.intersection(bound):
            bound[k] = _as_int(k, bound[k])
        return fn(*leading, **bound)

    run.__name__ = f"apply({getattr(fn, '__name__', 'fn')})"
    # The verbs that apply no tool (source, select) need to recognize identity
    # through this wrapper — compile_operation always applies it, so comparing
    # against the bare function would never match.
    run.__wrapped__ = fn
    run.literals = literals              # what it was bound with: expand reads `column`
    return run


def _lift(verb: Callable) -> Callable:
    """Turn a verb into a decorator that lifts (a -> b) into (source -> Output)."""
    def make(fn: Callable, **params) -> Callable:
        params.pop("over", None)          # `over` names the source, not a param
        def run(source):
            return verb(source, fn, **params)
        run.__name__ = f"{verb.__name__.rstrip('_')}({getattr(fn, '__name__', 'fn')})"
        return run
    return make


@dataclass(frozen=True)
class ModifierKind:
    """One entry in the modifier vocabulary: its class, and how it applies.

    ``cls`` is not taxonomy — it says what the modifier does to the signature
    it wraps, which is what lets staging fold shape *without running*:

    ``"shape"``
        lifts it — ``(row -> b)`` becomes ``(source -> Output)``. Changes rows
        or columns, so staging must fold it.
    ``"execution"``
        preserves it — ``(row -> b)`` stays ``(row -> b)``. Shape-preserving,
        so staging ignores it entirely.
    """

    name: str
    cls: str                     # "shape" | "execution"
    apply: Callable              # (fn, **params) -> fn
    #: The parameter names this kind accepts, derived from the underlying verb
    #: or decorator. ``None`` means "anything" — only ``sweep``, whose
    #: parameters *are* the user's own names.
    accepts: frozenset[str] | None = None
    #: The raw verb/decorator function, kept for introspection only
    #: (:func:`modifier_catalog` reads its defaults). Never serialized.
    verb: Callable | None = None


def _accepted_params(fn: Callable, extra: Sequence[str] = ()) -> frozenset[str] | None:
    """Keyword names *fn* takes, or None when it takes arbitrary ones."""
    try:
        parameters = inspect.signature(fn).parameters.values()
    except (TypeError, ValueError):
        return None
    if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in parameters):
        return None                              # sweep: the params are the data
    names = {p.name for p in parameters
             if p.kind in (inspect.Parameter.KEYWORD_ONLY,
                           inspect.Parameter.POSITIONAL_OR_KEYWORD)}
    return frozenset(names - {"source", "fn"} | set(extra))


def _kind(name: str, cls: str, apply: Callable,
          verb: Callable | None = None) -> ModifierKind:
    # `over` names the step this modifier reads; every shape verb takes it even
    # though the verb function itself never sees it (`_lift` pops it).
    # `over` is authoring sugar for the input and is hoisted out of the
    # modifier, so it is never a stored modifier parameter.
    extra = ()
    return ModifierKind(name, cls, apply,
                        _accepted_params(verb, extra) if verb else None,
                        verb)


def _lift_generated(verb: Callable) -> Callable:
    """Like :func:`_lift`, for a verb that *generates* its rows.

    ``sweep`` builds its grid from parameter lists, so it has no input to
    coerce — it still takes a source argument, and still ignores it, so that
    every compiled stack has one uniform signature.
    """
    def make(fn: Callable, **params) -> Callable:
        params.pop("over", None)
        def run(_source: Any = None):
            return verb(fn, **params)
        run.__name__ = f"{verb.__name__.rstrip('_')}({getattr(fn, '__name__', 'fn')})"
        return run
    return make


#: **The modifier vocabulary — the one place a modifier kind is declared.**
#: Adding a verb means adding one entry here; the classification, the
#: validation in ``mod``, and the runtime decorators all derive from it, so
#: there is no second list to keep in step.
MODIFIERS: dict[str, ModifierKind] = {k.name: k for k in (
    # shape verbs — at most one decides the step's final shape (§1.1)
    _kind("source",   "shape", _lift(source_), source_),
    _kind("map",      "shape", _lift(map_), map_),
    _kind("filter",   "shape", _lift(filter_), filter_),
    _kind("select",   "shape", _lift(select_), select_),
    _kind("drop",     "shape", _lift(drop_), drop_),
    _kind("widen",    "shape", _lift(widen_), widen_),
    _kind("pack",     "shape", _lift(pack_), pack_),
    _kind("slice",    "shape", _lift(slice_), slice_),
    _kind("rename",   "shape", _lift(rename_), rename_),
    _kind("copy",     "shape", _lift(copy_), copy_),
    _kind("sort",     "shape", _lift(sort_), sort_),
    _kind("distinct", "shape", _lift(distinct_), distinct_),
    _kind("group",    "shape", _lift(group_), group_),
    _kind("expand",   "shape", _lift(expand_), expand_),
    _kind("collapse", "shape", _lift(collapse_), collapse_),
    _kind("sweep",    "shape", _lift_generated(sweep_), sweep_),
    _kind("table",    "shape", _lift(table_), table_),
    _kind("auto",     "shape", _lift(auto_), auto_),
    # execution modifiers — shape-preserving
    _kind("retry",    "execution", _d_retry, _d_retry),
    # naming — what the output column is called; it wraps nothing (G12)
    _kind("name",     "naming", _d_name, _d_name),
    _kind("timeout",  "execution", _d_timeout, _d_timeout),
    _kind("expect",   "execution", _d_expect, _d_expect),
    _kind("try_except", "execution", _d_try_except, _d_try_except),
    _kind("breaker",  "execution", _d_breaker, _d_breaker),
    _kind("cast",     "execution", _d_cast),
)}


#: What type each modifier parameter must be. Checked at declaration, because
#: staging reads several of them to predict columns — a list where a column
#: *name* belongs used to crash inside `stage()` with `unhashable type: 'list'`,
#: which named neither the parameter nor the verb.
PARAM_TYPES: dict[str, tuple[type, ...]] = {
    "name": (str,),
    "by": (str,),
    "times": (int,),
    "seconds": (int, float),
    "columns": (list, tuple, dict),
    "start": (int,),
    "stop": (int,),
    "at": (list, tuple),
    "ascending": (bool,),
    "replace": (bool,),
    # a row id (an int, or a string such as expand's "0.1"), a list of ids,
    # or {start, stop}: a range of positions (K19)
    "rows": (int, str, list, dict),
    "to": (str, list, dict),
    "pattern": (str,),
}


#: The verbs that write a value column, which a naming modifier names (G12).
NAMED_VERBS = frozenset({"map", "expand", "collapse", "group", "sweep", "pack"})


#: Where one verb means something different by the same parameter name.
#: ``collapse(by=)`` is a single grouping column — it becomes a column name in
#: the output, so it must be hashable. ``sort(by=)`` is an ordering, which is
#: naturally several columns.
PARAM_TYPES_BY_VERB: dict[str, dict[str, tuple[type, ...]]] = {
    "sort": {"by": (str, list, tuple)},
    "try_except": {"on": (list, tuple, str)},
    "breaker": {"after": (int, type(None))},
    "expect": {"rows": (int,), "min_rows": (int,), "max_rows": (int,),
               "columns": (list, tuple, dict), "more_columns": (bool,)},
}


#: Shape verbs whose literal setting is mandatory — caught at declaration (005
#: A2) instead of raised at run. ``widen`` is absent on purpose: a tuple cell
#: auto-names, so ``columns=`` is optional there.
REQUIRED_PARAMS: dict[str, tuple[str, ...]] = {
    "select": (),                      # columns= or rows= — checked in `check`
    "drop": ("columns",),
    "rename": ("columns",),
    "copy": ("columns",),
    "sort": ("by",),
}


def _required_settings(kind: str) -> tuple[str, ...]:
    """Settings a modifier cannot run without (008 O).

    :data:`REQUIRED_PARAMS` for the shape verbs that default theirs to ``None``,
    plus every keyword the modifier's own function takes with no default —
    ``retry(times=)``, ``timeout(seconds=)`` — so a new modifier is covered
    without a second list.
    """
    names = list(REQUIRED_PARAMS.get(kind, ()))
    entry = MODIFIERS.get(kind)
    if entry is not None and entry.verb is not None:
        try:
            parameters = inspect.signature(entry.verb).parameters.values()
        except (TypeError, ValueError):
            parameters = ()
        names += [p.name for p in parameters
                  if p.name not in ("source", "fn", "_source")
                  and p.kind is inspect.Parameter.KEYWORD_ONLY
                  and p.default is inspect.Parameter.empty
                  and p.name not in names]
    return tuple(names)


#: The shape verbs, derived — never written out a second time.
SHAPE_VERBS: tuple[str, ...] = tuple(
    name for name, kind in MODIFIERS.items() if kind.cls == "shape"
)


def is_shape(kind: str) -> bool:
    """Does this modifier kind change the grid's shape?"""
    return kind in MODIFIERS and MODIFIERS[kind].cls == "shape"


#: kind -> decorator factory, derived from :data:`MODIFIERS`.
DECORATORS: dict[str, Callable] = {n: k.apply for n, k in MODIFIERS.items()}


def _setting_type(verb: str, param: str) -> str | None:
    """A readable type name for a verb's setting, from the PARAM_TYPES tables."""
    types = PARAM_TYPES_BY_VERB.get(verb, {}).get(param) or PARAM_TYPES.get(param)
    takes_tool = param in TOOL_SETTINGS.get(verb, ())
    if types:
        return " | ".join(t.__name__ for t in types) + (" | tool" if takes_tool else "")
    return "tool" if takes_tool else None


def _modifier_settings(name: str, kind: ModifierKind) -> list[dict]:
    """The settings a verb form shows, each with type, required and default."""
    if name == "source":                 # a source holds a literal — no settings
        return []
    settings: list[dict] = []
    takes_extra = False
    try:
        for p in inspect.signature(kind.verb).parameters.values():
            if p.name in ("source", "fn"):
                continue
            if p.kind is inspect.Parameter.VAR_KEYWORD:
                takes_extra = True
                continue
            if p.kind is inspect.Parameter.VAR_POSITIONAL:
                continue
            required = p.default is inspect.Parameter.empty
            setting = {"name": p.name, "type": _setting_type(name, p.name),
                       "required": required,
                       "default": None if required or p.default is _NO_DEFAULT
                       else p.default}
            if p.name == "name" and p.default == VALUE_COLUMN and name in NAMED_VERBS \
                    and name != "group" and DEFAULT_PAYLOAD.get(name) == VALUE_COLUMN:
                # D9: the output is named after its step (012 C36)
                setting["default"], setting["default_is"] = None, "the step's name"
            settings.append(setting)
    except (TypeError, ValueError):
        pass
    if takes_extra:                       # sweep: extra named params are the data
        settings.append({"name": "<swept>", "type": "list", "required": False,
                         "default": None,
                         "description": "any extra named parameter is swept; "
                                        "its value is a list of values"})
    return settings


#: Which verbs apply a tool (008 K13). The column verbs apply none — `check`
#: refuses one; `source`, `expand` and `collapse` fall back to a builtin.
_TAKES_TOOL: dict[str, Any] = {
    "map": True, "filter": True, "group": True, "sweep": True, "table": True,
    "auto": True,
    "select": False, "drop": False, "widen": False, "pack": False, "slice": False,
    "rename": False, "copy": False, "sort": False, "distinct": False,
    "source": "optional", "expand": "optional", "collapse": "optional",
    "retry": None, "timeout": None, "expect": None, "try_except": None,
    "breaker": None,
}


def modifier_catalog() -> dict[str, dict]:
    """Every modifier kind as JSON — class, row rule, and settings per verb.

    Feeds ``GET /modifiers`` (docs/react-api.md): a client builds each verb's
    form from this instead of hard-coding the fields. Unlike :data:`MODIFIERS`
    — which holds the appliers and so cannot be serialized — this is plain data.
    """
    return {
        name: {
            "name": name,
            "class": kind.cls,                                   # shape | execution
            "row_rule": ROWS_RULE.get(name) if kind.cls == "shape" else None,
            "settings": _modifier_settings(name, kind),
            # 008 K13: whether the verb applies a tool — true (needs one),
            # false (refuses one), "optional" (has a default) — and the
            # default it uses. Execution modifiers wrap the step's tool
            # rather than choosing one, so theirs is null.
            "takes_tool": _TAKES_TOOL.get(name),
            "default_tool": (DEFAULT_TOOL.get(name)
                             if _TAKES_TOOL.get(name) not in (True, None) else None),
        }
        for name, kind in MODIFIERS.items()
    }


# ─────────────────────────────────────────────────────────────────────────
# The deferred half: a stack of modifiers, as data
# ─────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True, eq=False)
class Modifier:
    """One entry in an Operation's stack: what to apply, and with what.

    ``params`` are **literals only** — how to orchestrate, never what data. A
    reference to another step is not a modifier setting: the data input lives in
    :attr:`Operation.input` and a value reference lives in
    :attr:`Operation.arguments`. The input is given after the brackets;
    ``over=`` is refused (EX3).
    """

    kind: str
    settings: dict = field(default_factory=dict)

    def __call__(self, source: Any, /, **literals) -> "Operation":
        """``mod.select(columns=["n"])(wf["r"])`` — a verb that needs no tool, applied.

        008 K8: the same Operation as ``op("identity")[mod.select(…)](wf["r"])``,
        using the verb's default tool (``identity``, or ``gather`` for
        ``collapse``). Verbs that need a tool of their own refuse.
        """
        default = DEFAULT_TOOL.get(self.kind)
        if default is None or self.kind in ("map", "filter", "group"):
            raise TypeError(
                f"{self.kind!r} needs a tool: write <tool>[mod.{self.kind}(...)](…)")
        return Operation(tool=default, fn=BUILTIN_TOOLS[default])[self](
            source, **literals)

    def __eq__(self, other: Any) -> bool:
        """Equal when they name the same step — however it was named.

        A setting holding ``wf["raw"]`` and one holding ``"raw"`` are the same
        modifier, so equality compares the flattened params. Hand-written
        because the dataclass default would call a `StepRef` different from its
        own id and break every round-trip comparison.
        """
        if not isinstance(other, Modifier):
            return NotImplemented
        return (self.kind == other.kind
                and _deref(self.settings) == _deref(other.settings))

    @property
    def cls(self) -> str:
        """``"shape"``, ``"execution"``, or ``"unknown"`` for an unregistered kind."""
        entry = MODIFIERS.get(self.kind)
        return entry.cls if entry else "unknown"

    @property
    def is_shape(self) -> bool:
        return self.cls == "shape"

    def __repr__(self) -> str:
        # Flattened, for the same reason __eq__ is: how a step was named is not
        # part of what this modifier says, so a repr must not depend on it.
        args = ", ".join(f"{k}={v!r}" for k, v in _deref(self.settings).items())
        return f"{self.kind}({args})"


class _Mods:
    """Modifier constructors, for the vertical :func:`stack` form.

    ``mod.map()`` just builds a :class:`Modifier`; nothing is applied until
    it decorates a tool and the step is given its input.
    """

    def __getattr__(self, kind: str):
        if kind not in MODIFIERS:
            raise AttributeError(
                f"no modifier {kind!r}. Known: {', '.join(sorted(MODIFIERS))}. "
                "Modifier kinds are declared in MODIFIERS; add one there."
            )

        def make(*given, **params) -> Modifier:
            if given and kind == "widen":
                # mod.widen("info"): the column it spreads (B1, D31).
                if len(given) != 1 or "column" in params:
                    raise TypeError("mod.widen() takes one column name: mod.widen(\"info\")")
                if not isinstance(given[0], str):
                    # mod.widen(wf["s"]) took the step for a column name (R11)
                    raise TypeError(f"mod.widen() takes a column name, not "
                                    f"{type(given[0]).__name__}: to widen a step, pass it "
                                    f"after the modifier: mod.widen()(wf[\"…\"])")
                params["column"], given = given[0], ()
            if given:
                # mod.name("temp_f"): the one modifier that takes its value first.
                if kind != "name" or len(given) != 1 or "to" in params:
                    raise TypeError(f"mod.{kind}() takes settings by keyword"
                                    if kind != "name" else
                                    "mod.name() takes one name, a list or a mapping, then "
                                    "pattern=: mod.name(\"temp_f\"), mod.name([\"lo\", \"hi\"])")
                params["to"] = given[0]
            if kind == "try_except" and params.get("on") is not None:
                # Exception classes are written as classes and saved by name.
                on = params["on"]
                on = [on] if isinstance(on, (str, type)) else list(on)
                params["on"] = [o.__name__ if isinstance(o, type) else o for o in on]
            if kind == "cast":
                # written as a type or its name: saved by name (str, int, float, bool)
                params = {k: v.__name__ if isinstance(v, type) else v for k, v in params.items()}
            if kind == "expect" and isinstance(params.get("columns"), dict):
                # Types are written as Python types and saved as their names.
                params["columns"] = {k: _type_label(v)
                                     for k, v in params["columns"].items()}
            if kind == "rename" and isinstance(params.get("columns"), dict) and any(
                    isinstance(c, str) and c.startswith("#") for c in params["columns"]):
                # lineage is read-only: renaming it copies it (CA-D), saved as copy
                if not all(isinstance(c, str) and c.startswith("#") for c in params["columns"]):
                    raise TypeError("rename moves data columns and copies lineage: split them, "
                                    "mod.rename(columns={…}) and mod.copy(columns={'#r': …})")
                return Modifier("copy", params)
            if "cols" in params:
                # owner, 2026-11-09 (W15, core-asks L26): cols= and columns= are
                # both acceptable, saved as columns=, so one spec prints back
                if "columns" in params:
                    raise TypeError(f"mod.{kind}() takes cols= or columns=, not both: "
                                    f"they are one setting")
                params["columns"] = params.pop("cols")
            if isinstance(params.get("rows"), (Condition, Rows, slice)):
                # saved as data, as a pick saves it: a condition (S5c), a range
                # {start, stop} (core-asks L32), rows[…]
                params["rows"] = _row_part(params["rows"])
            if "over" in params:
                # EX3 (owner, 2026-11-03): one way to give a step its input,
                # after the brackets. A saved file never held over=.
                if isinstance(params["over"], (list, tuple)):
                    raise TypeError("one step reads one input; to combine steps use "
                                    "join, stack or zip_ (over= got a list)")
                raise TypeError(
                    f"over= is retired: give the input after the brackets, "
                    f"tool[mod.{kind}(…)](wf[\"…\"]) or mod.{kind}(…)(wf[\"…\"])")
            for name, value in params.items():
                items = (value if isinstance(value, (list, tuple)) else
                         [*value.keys(), *value.values()] if isinstance(value, dict) else [value])
                if any(isinstance(v, ResRef) for v in items):
                    # 012 #38: accepted, a step that couldn't run
                    raise TypeError(f"mod.{kind}({name}=…) is a setting, and settings are "
                                    f"literals. A resource goes in the call: "
                                    f"tool[…](wf[\"…\"], name=res[\"…\"])")
            return Modifier(kind, params)
        make.__name__ = kind
        return make


#: ``mod.map(...)``, ``mod.retry(times=2)`` — descriptors for :func:`stack`.
mod = _Mods()


# Names used only inside functions, imported last so the modules can refer
# to each other (see grid.py).
from .system_tools import BUILTIN_TOOLS, DEFAULT_TOOL  # noqa: E402
from .checks import DEFAULT_PAYLOAD, NAMED_VERBS, ROWS_RULE  # noqa: E402
from .output import VALUE_COLUMN  # noqa: E402
from .operation import Operation  # noqa: E402
from .references import TOOL_SETTINGS, Condition, ResRef, Rows, _deref, _row_part  # noqa: E402
from .values import _type_label  # noqa: E402
from .verbs import _Caught, _Stopped, _Tolerated  # noqa: E402
