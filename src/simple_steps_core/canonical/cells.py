"""Core's own cell tools (grammar.md §6.1, T-k.core; conditions.md: "core's
cell tools (identity, gather, total, …)"), called like a user's (W1): how
many calls comes from the call modifier, what each sees from the input
modifiers. The methods on picks open into them (roadmap phase 4; owner,
2026-11-30: ``.sum``, ``.mean``, ``.min``, ``.max``, ``.count``,
``.cumsum``, ``.rank``, ``.shift``, pandas' names).

Each takes the cells it is given as a list (a gap is ``None`` in it, NS10)
and, as pandas does, leaves gaps out: a total of nothing is 0, a mean, a
least or a greatest of nothing is a gap. A gap is returned as ``NaN``, so
its cell is absent, never a known ``None``. Nothing at module level changes.
"""

from __future__ import annotations

import builtins
from typing import Any

GAP_OUT = float("nan")


def _present(values: list) -> list:
    return [v for v in values if v is not None]


def identity(value: object | None) -> Any:
    """The cell as it is."""
    return GAP_OUT if value is None else value


def gather(values: list) -> list:
    """The cells as one list."""
    return list(values)


def total(values: list) -> Any:
    """Their sum, gaps left out; 0 when there are none (pandas' ``sum``)."""
    present = _present(values)
    return sum(present[1:], present[0]) if present else 0


def mean(values: list) -> float | None:
    """Their mean, gaps left out; a gap when there are none."""
    present = _present(values)
    return sum(present) / len(present) if present else GAP_OUT


def min(values: list) -> Any:  # noqa: A001  (pandas' name, decided)
    """The least, gaps left out; a gap when there are none."""
    present = _present(values)
    return builtins.min(present) if present else GAP_OUT


def max(values: list) -> Any:  # noqa: A001
    """The greatest, gaps left out; a gap when there are none."""
    present = _present(values)
    return builtins.max(present) if present else GAP_OUT


def count(values: list) -> int:
    """How many cells aren't gaps."""
    return len(_present(values))


def rank(value: object | None, values: list) -> float | None:
    """This cell's rank among *values*, from 1, ties sharing their average
    (pandas' ``rank()``); a gap's rank is a gap."""
    if value is None:
        return GAP_OUT
    present = _present(values)
    below = sum(1 for v in present if v < value)
    same = sum(1 for v in present if v == value)
    return below + (same + 1) / 2


def shift(values: list, n: int = 1) -> Any:
    """The cell *n* rows before this one: *values* are this row and the *n*
    before it (``window(n)``); a gap when there aren't *n* before."""
    if len(values) < n + 1 or values[0] is None:
        return GAP_OUT
    return values[0]


#: core's cell tools, by name: each a plain function, its signature its types
CELL_TOOLS = {"identity": identity, "gather": gather, "total": total, "mean": mean,
              "min": min, "max": max, "count": count, "rank": rank, "shift": shift}
