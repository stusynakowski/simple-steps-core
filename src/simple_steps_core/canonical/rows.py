"""Conditions: tests that choose rows (model.md §2, "condition"), the row
part of a pick: ``wf["p"][cols["age"] > 60]`` (take.md §B).

A condition is data, read by core and never run as Python: tests on a
column's value (``cols["x"]``) or on a row's own number (``row["p"]``),
joined by ``&``, ``|`` and ``~``. A test on another step's row numbers
(lineage) comes later (RP0 says so).

- **TK7**: the rows where it is true are kept, in their order.
- **TK8**: types that can't be compared (``"a" > 1``) are refused when the
  column's type is known (the plan), else that row's test fails, naming
  the values.
- **TK9**: a gap can't be decided, so its row is **dropped, and said**: how
  many, and the first few row numbers. ``undecided="keep"`` keeps them
  instead (take.md §C.1), where a setting can say so.
- **TK20**: a list or dict cell is compared by ``key(…, read=…)``, which
  comes later: until then, refused, saying so.
"""

from __future__ import annotations

import typing
from dataclasses import dataclass
from typing import Any

from .types import is_gap, may_fit

OPS = ("==", "!=", "<", "<=", ">", ">=", "isin")


# ── operands: cols["x"], row["p"] ───────────────────────────────────────────

class _Comparable:
    """Python's comparison operators make tests (data, never evaluated)."""

    def _test(self, op: str, value: Any) -> "Test":
        return Test(self, op, value)

    def __eq__(self, other: Any) -> "Test":            # type: ignore[override]
        return self._test("==", other)

    def __ne__(self, other: Any) -> "Test":            # type: ignore[override]
        return self._test("!=", other)

    def __lt__(self, other: Any) -> "Test":
        return self._test("<", other)

    def __le__(self, other: Any) -> "Test":
        return self._test("<=", other)

    def __gt__(self, other: Any) -> "Test":
        return self._test(">", other)

    def __ge__(self, other: Any) -> "Test":
        return self._test(">=", other)

    def isin(self, values: Any) -> "Test":
        return Test(self, "isin", tuple(values))


@dataclass(frozen=True, eq=False)
class Col(_Comparable):
    """``cols["x"]``: the value in column x of the row."""

    name: str

    def __hash__(self) -> int:
        return hash(("col", self.name))

    def same(self, other: Any) -> bool:
        return isinstance(other, Col) and other.name == self.name


@dataclass(frozen=True, eq=False)
class RowOf(_Comparable):
    """``row["p"]``: the row's number in step p (its own, for now)."""

    step: str

    def __hash__(self) -> int:
        return hash(("row", self.step))

    def same(self, other: Any) -> bool:
        return isinstance(other, RowOf) and other.step == self.step


class _Cols:
    __slots__ = ()

    def __getitem__(self, name: str) -> Col:
        if not isinstance(name, str) or not name:
            raise TypeError(f"cols[…] takes a column's name, not {name!r}")
        return Col(name)


class _Row:
    __slots__ = ()

    def __getitem__(self, step: str) -> RowOf:
        if not isinstance(step, str) or not step:
            raise TypeError(f"row[…] takes a step's name, not {step!r}")
        return RowOf(step)


cols, row = _Cols(), _Row()


# ── the condition itself ────────────────────────────────────────────────────

class Condition:
    """A test, or tests joined. ``&``, ``|``, ``~`` join them; Python's
    ``and``/``or``/``not`` can't, and say so."""

    def __and__(self, other: "Condition") -> "Condition":
        return All((self, _condition(other)))

    def __or__(self, other: "Condition") -> "Condition":
        return Any_((self, _condition(other)))

    def __invert__(self) -> "Condition":
        return Not(self)

    def __bool__(self) -> bool:
        raise TypeError("a condition joins with &, | and ~, each test in brackets: "
                        "(cols['n'] > 15) & (cols['ward'] == 'A')")


@dataclass(frozen=True, eq=False)
class Test(Condition):
    on: Col | RowOf
    op: str
    value: Any

    def __post_init__(self) -> None:
        if self.op not in OPS:
            raise ValueError(f"a test is one of {', '.join(OPS)}, not {self.op!r}")
        value = self.value
        if isinstance(value, list):
            object.__setattr__(self, "value", tuple(value))
        ok = lambda v: v is None or isinstance(v, (bool, int, float, str))  # noqa: E731
        if self.op == "isin":
            if not (isinstance(self.value, tuple) and all(ok(v) for v in self.value)):
                raise TypeError(f".isin takes a list of values (numbers, text, True, None), "
                                f"not {value!r}")
        elif not ok(self.value):
            raise TypeError(f"a test compares with a value (a number, text, True, None), "
                            f"not {type(value).__name__}")

    def _key(self) -> tuple:
        from .components import strict
        return ("test", type(self.on).__name__, getattr(self.on, "name", getattr(self.on, "step", None)),
                self.op, strict(self.value))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Condition) and _key(self) == _key(other)

    def __hash__(self) -> int:
        return hash(_key(self))


@dataclass(frozen=True, eq=False)
class All(Condition):
    parts: tuple[Condition, ...]

    def __post_init__(self) -> None:
        # one form: (a & b) & c and a & (b & c) are one condition, a & b & c
        flat: list[Condition] = []
        for p in self.parts:
            flat += list(p.parts) if isinstance(p, All) else [_condition(p)]
        if len(flat) < 2:
            raise ValueError("&, | join two or more tests")
        object.__setattr__(self, "parts", tuple(flat))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Condition) and _key(self) == _key(other)

    def __hash__(self) -> int:
        return hash(_key(self))


@dataclass(frozen=True, eq=False)
class Any_(Condition):
    parts: tuple[Condition, ...]

    def __post_init__(self) -> None:
        # one form: (a & b) & c and a & (b & c) are one condition, a & b & c
        flat: list[Condition] = []
        for p in self.parts:
            flat += list(p.parts) if isinstance(p, Any_) else [_condition(p)]
        if len(flat) < 2:
            raise ValueError("&, | join two or more tests")
        object.__setattr__(self, "parts", tuple(flat))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Condition) and _key(self) == _key(other)

    def __hash__(self) -> int:
        return hash(_key(self))


@dataclass(frozen=True, eq=False)
class Not(Condition):
    part: Condition

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Condition) and _key(self) == _key(other)

    def __hash__(self) -> int:
        return hash(_key(self))


def _key(c: Condition) -> tuple:
    if isinstance(c, Test):
        return c._key()
    if isinstance(c, All):
        return ("all", tuple(_key(p) for p in c.parts))
    if isinstance(c, Any_):
        return ("any", tuple(_key(p) for p in c.parts))
    return ("not", _key(c.part))


def _condition(value: Any) -> Condition:
    if not isinstance(value, Condition):
        raise TypeError(f"&, | and ~ join conditions, not {type(value).__name__}")
    return value


def columns_of(c: Condition) -> list[str]:
    """The columns a condition reads, in order."""
    if isinstance(c, Test):
        return [c.on.name] if isinstance(c.on, Col) else []
    parts = (c.part,) if isinstance(c, Not) else c.parts
    out: list[str] = []
    for p in parts:
        out += [n for n in columns_of(p) if n not in out]
    return out


def steps_of(c: Condition) -> list[str]:
    """The steps a condition's ``row[…]`` tests name."""
    if isinstance(c, Test):
        return [c.on.step] if isinstance(c.on, RowOf) else []
    parts = (c.part,) if isinstance(c, Not) else c.parts
    return [s for p in parts for s in steps_of(p)]


def tests_of(c: Condition) -> list[Test]:
    if isinstance(c, Test):
        return [c]
    parts = (c.part,) if isinstance(c, Not) else c.parts
    return [t for p in parts for t in tests_of(p)]


def renamed(c: Condition, names: dict[str, str]) -> Condition:
    """*c* with its columns renamed (old → new): a condition follows a rename."""
    if isinstance(c, Test):
        if isinstance(c.on, Col) and c.on.name in names:
            return Test(Col(names[c.on.name]), c.op, c.value)
        return c
    if isinstance(c, Not):
        return Not(renamed(c.part, names))
    return type(c)(tuple(renamed(p, names) for p in c.parts))


# ── text ────────────────────────────────────────────────────────────────────

def condition_text(c: Condition, top: bool = True) -> str:
    from .text import _value_text
    if isinstance(c, Test):
        on = (f"cols[{_value_text(c.on.name)}]" if isinstance(c.on, Col)
              else f"row[{_value_text(c.on.step)}]")
        text = (f"{on}.isin({_value_text(list(c.value))})" if c.op == "isin"
                else f"{on} {c.op} {_value_text(c.value)}")
        return text if top else f"({text})"
    if isinstance(c, Not):
        return f"~{condition_text(c.part, False)}"
    joiner = " & " if isinstance(c, All) else " | "
    text = joiner.join(condition_text(p, False) for p in c.parts)
    return text if top else f"({text})"


# ── types, before the run (TK8, TK20) ───────────────────────────────────────

def type_problem(test: Test, hint: Any) -> str | None:
    """Why *test* can't be decided on a column of type *hint*, when that is
    known: lists and dicts (TK20), or types that can't be compared (TK8)."""
    if hint is None or not isinstance(test.on, Col):
        return None
    origin = typing.get_origin(hint) or hint
    parts = typing.get_args(hint) if origin in (typing.Union, __import__("types").UnionType) else (hint,)
    if any((typing.get_origin(p) or p) in (list, dict, tuple) for p in parts):
        return (f"cols[{test.on.name!r}] holds lists or dicts, compared by key(…, read=…), "
                f"which comes later (TK20)")
    values = test.value if test.op == "isin" else (test.value,)
    for v in values:
        if v is None:
            continue
        if test.op in ("==", "!=", "isin"):
            continue                       # equality is defined across types: simply false
        if not may_fit(type(v), hint) and not may_fit(hint, type(v)) and not (
                _number(type(v)) and all(_number(p) for p in parts)):
            return (f"cols[{test.on.name!r}] holds {getattr(hint, '__name__', hint)}, which "
                    f"can't be compared {test.op} {v!r} (TK8)")
    return None


def _number(t: Any) -> bool:
    return t in (int, float) or (isinstance(t, type) and issubclass(t, (int, float))
                                 and t is not bool)


# ── evaluating, on a table ──────────────────────────────────────────────────

@dataclass(frozen=True)
class Taken:
    """The rows a condition keeps (ids, in order); those it couldn't decide
    (TK9); and, per row whose test failed, why (TK8 at run)."""

    kept: tuple[int, ...]
    undecided: tuple[int, ...]
    failed: tuple[tuple[int, str], ...]


def evaluate(c: Condition, table: Any, rows: list[int], step: str,
             inputs: Any = None) -> Taken:
    """Which of *rows* (row ids of *table*, in order) *c* keeps. A test on
    another step's row numbers (``row["s"]``) follows each row's lineage back
    to step s among *inputs*: one row there, its number; none or several,
    undecided (dropped and said, as a gap)."""
    kept, undecided, failed = [], [], []
    numbers = {r: i for i, r in enumerate(table.row_ids)}
    context = (dict(inputs or {}), {t.id: t for t in (inputs or {}).values() if t is not None})
    for r in rows:
        try:
            verdict = _decide(c, table, r, numbers, step, context)
        except _Cant as e:
            failed.append((r, str(e)))
            continue
        if verdict is None:
            undecided.append(r)
        elif verdict:
            kept.append(r)
    return Taken(tuple(kept), tuple(undecided), tuple(failed))


class _Cant(Exception):
    pass


def traced(table: Any, r: int, target: str, by_id: dict, depth: int = 0) -> set[int]:
    """The rows of table *target* that row *r* of *table* came from, through
    its lineage: its input row (``rows_of``), each side of a combine."""
    if table.id == target:
        return {r} if table.row_number(r) is not None else set()
    lin = table.lineage
    if lin is None or depth > 50:
        return set()
    found: set[int] = set()
    if lin.rows_of is not None and r in lin.rows and lin.rows_of in by_id:
        found |= traced(by_id[lin.rows_of], lin.rows[r], target, by_id, depth + 1)
    for tid, m in lin.sides:
        if r in m and tid in by_id:
            found |= traced(by_id[tid], m[r], target, by_id, depth + 1)
    return found


def _decide(c: Condition, table: Any, r: int, numbers: dict, step: str, context: Any = ({}, {})
            ) -> bool | None:
    """True, False, or None (can't be decided: a gap), in three-valued logic."""
    if isinstance(c, Test):
        if isinstance(c.on, Col):
            from .table import CellId
            value = table.value(CellId(table.id, r, table.column_id(c.on.name)))
        elif c.on.step == step:
            value = numbers[r]
        else:
            by_step, by_id = context
            target = by_step.get(c.on.step)
            found = traced(table, r, target.id, by_id) if target is not None else set()
            if len(found) != 1:
                return None                          # traces to no row there, or several
            value = target.row_number(next(iter(found)))
        return _test(c, value)
    if isinstance(c, Not):
        v = _decide(c.part, table, r, numbers, step, context)
        return None if v is None else not v
    verdicts = [_decide(p, table, r, numbers, step, context) for p in c.parts]
    if isinstance(c, All):
        return False if False in verdicts else (None if None in verdicts else True)
    return True if True in verdicts else (None if None in verdicts else False)


def _test(t: Test, value: Any) -> bool | None:
    if is_gap(value):
        if t.value is None and t.op in ("==", "!="):
            return t.op == "=="                    # == None asks whether it is a gap
        return None                                # TK9: can't be decided
    if isinstance(value, (list, dict, tuple)):
        raise _Cant(f"{value!r} is a list or dict: compared by key(…, read=…), later (TK20)")
    if t.op == "isin":
        return value in t.value
    if t.op == "==":
        return value == t.value
    if t.op == "!=":
        return value != t.value
    try:
        return bool({"<": lambda: value < t.value, "<=": lambda: value <= t.value,
                     ">": lambda: value > t.value, ">=": lambda: value >= t.value}[t.op]())
    except TypeError:
        raise _Cant(f"can't compare {value!r} {t.op} {t.value!r} (TK8)") from None
