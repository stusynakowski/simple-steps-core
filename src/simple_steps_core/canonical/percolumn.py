"""One call per column (pivot-fill-columns.md §3, PC1–PC7; owner,
2026-11-30: "yes fine").

    centre[mod.calls.each_column()](values=wf["p"][["a", "b"]])

The columns are the pick's (canonical.md: taking columns is the pick's
job), so ``each_column()`` takes no argument. The one parameter bound to a
pick gets **each column's cells as a list** (a gap is ``None``, NS10); a
parameter named ``column``, if the tool has one and nothing is bound to it,
gets the column's name (PC1). Other parameters take literals or resources.

Where the output lands is decided by the tool's return type, stated before
the run (foundation 4):

- **a list** (``-> list[float]``): as many values as rows, **on the rows**,
  the same shape (PC3; a transform: centring, ranking); any other length
  fails that column, "returned 2 values for 3 rows" (PC4);
- **one value**: **one row**, a column per input column (PC2; a summary).

With no return type, the first column's result decides, and a column that
returns the other kind fails, saying so. The output columns keep the input
columns' names (PC5); a call that fails fails its own column (PC6); PC7: a
summary's cell names every input row of its column, a row's cell its own.
"""

from __future__ import annotations

import time
import typing
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any


from .components import Expression, Literal, Pick, Resource
from .conditions import Problem
from .types import DECLARED, UNKNOWN, Column, Rows, Schema, fits, for_tool, is_gap


def _shape(ret: Any) -> str | None:
    """"rows" for a declared list return, "summary" for a unit, None unknown."""
    import numpy as np
    if ret is None or ret is typing.Any:
        return None
    origin = typing.get_origin(ret) or ret
    if isinstance(origin, type) and (issubclass(origin, (list, tuple)) or origin is np.ndarray) \
            and not hasattr(origin, "_fields"):
        return "rows"
    return "summary"


def _item(ret: Any) -> Any:
    args = typing.get_args(ret)
    if len(args) == 1 or (len(args) == 2 and args[1] is Ellipsis):
        return args[0]
    return None


def plan_each_column(planner: Any) -> Any:
    """The plan of one call per column, from the planner's working."""
    import numpy as np
    from .plan import Plan, _rows_of
    e: Expression = planner.e
    problems = planner.problems
    picked = [(n, s) for n, s in e.bindings if isinstance(s, Pick)]
    if len(picked) != 1:
        problems.append(Problem("PC1", "one call per column takes its columns from one pick, bound "
                                       f"to one parameter; {len(picked)} are bound to picks",
                                "values=wf[\"p\"][[\"a\", \"b\"]]"))
        return Plan(None, tuple(problems))
    param, pick = picked[0]
    other = [m for m in e.modifiers if m.cls in ("input", "output")
             and not (m.word == "convert" and m.arg("param") == param)]
    if other:
        problems.append(Problem("PC1", f"one call per column gives each column whole: "
                                       f"mod.{other[0].cls}.{other[0].word} has no place here"))
        return Plan(None, tuple(problems))
    schema = planner.schema_of(pick)
    if schema is None:
        return Plan(None, tuple(problems))
    columns = planner.columns_of(pick, schema)
    if columns is None or not planner.condition_fits(pick, schema):
        return Plan(None, tuple(problems))
    tool = e.tool
    p = tool.parameter(param)
    if p is not None and p.type is not None:
        origin = typing.get_origin(p.type) or p.type
        if not (origin in (list, typing.Any) or origin is np.ndarray or
                (isinstance(origin, type) and issubclass(origin, (list, tuple)))):
            planner.warnings.append(f"PC1: {param!r} gets each column as a list, and "
                                    f"{tool.name} takes {getattr(p.type, '__name__', p.type)}")
    rows = _rows_of((pick, schema))
    shape, ret = _shape(tool.returns), tool.returns
    if shape == "rows":
        item = _item(ret)
        out_rows = rows
        cols = tuple(Column(c.name, item, DECLARED if item is not None else UNKNOWN) for c in columns)
    elif shape == "summary":
        out_rows = Rows.exactly(1)
        cols = tuple(Column(c.name, ret, DECLARED) for c in columns)
    else:
        out_rows = Rows(min(1, rows.at_least), None if rows.at_most is None else max(1, rows.at_most))
        cols = tuple(Column(c.name) for c in columns)
    planner.each_column = (param, pick)
    return Plan(Schema(cols, out_rows), (), tuple(planner.warnings))


def run_each_column(e: Expression, planner: Any, pl: Any, inputs: Mapping[str, Table],
                    resources: Mapping[str, Any], table_id: str, previous: Table | None,
                    on_event: Any, cancel: Any, warnings: list) -> tuple[Table | None, int, bool]:
    from .table import CellId, CellState, Lineage, Table
    import numpy as np
    import pandas as pd
    from .core_tools import assign_column_ids, assign_row_ids
    from .combines import _taken
    from .run import Event, _series, convert
    param, pick = planner.each_column
    t = inputs[pick.step]
    rows = _taken(pick, t, warnings, inputs)         # a row condition's rows (TK9 said)
    names = list(t.names if pick.columns is None else
                 ((pick.columns,) if isinstance(pick.columns, str) else pick.columns))
    to = next((m.arg("to") for m in e.of_class("input") if m.word == "convert"), None)
    fixed = {}
    for n, s in e.bindings:
        if n == param:
            continue
        fixed[n] = s.value if isinstance(s, Literal) else resources[s.name] if isinstance(s, Resource) else s
    takes_column = e.tool.parameter("column") is not None and "column" not in fixed
    retries = next((m.arg("retry") for m in e.of_class("run") if m.word == "on_failure"
                    and m.arg("retry") is not None), 0) or 0
    shape = _shape(e.tool.returns)
    results: dict[str, Any] = {}
    failed: dict[str, CellState] = {}
    calls, cancelled = 0, False
    for i, name in enumerate(names):
        if cancel.cancelled:
            cancelled = True
            for rest in names[i:]:
                failed[rest] = CellState("pending", "cancelled")
            break
        started = time.perf_counter()
        cells = [CellId(t.id, r, t.column_id(name)) for r in rows]
        bad = next((c for c in cells if t.state(c).state in ("failed", "blocked", "pending", "invalid")), None)
        if bad is not None:
            failed[name] = CellState("blocked", f"a cell of {name} is {t.state(bad).state}", (bad,))
        else:
            values = [None if is_gap(t.value(c)) else t.value(c) for c in cells]
            if to is not None:
                done = [convert(v, to) if v is not None else (None, None) for v in values]
                why = next(((c, err) for c, (_, err) in zip(cells, done) if err), None)
                if why is not None:
                    failed[name] = CellState("blocked", f"convert {name}: {why[1]} (CV14)", (why[0],))
                values = [v for v, _ in done]
            if name not in failed:
                kwargs = {param: values, **fixed, **({"column": name} if takes_column else {})}
                error = None
                for _ in range(1 + retries):
                    try:
                        value = e.tool.fn(**{k: for_tool(v) for k, v in kwargs.items()})
                    except Exception as exc:                       # PC6: its own column fails
                        error = f"{type(exc).__name__}: {exc}"
                        continue
                    error = None
                    break
                calls += 1
                if error is not None:
                    failed[name] = CellState("failed", error)
                else:
                    results[name] = value
        if on_event is not None:
            on_event(Event("call", i + 1, len(names), "failed" if name in failed else "known",
                           time.perf_counter() - started))
    if on_event is not None:
        on_event(Event("cancelled" if cancelled else "done", calls, len(names)))

    # which shape: declared, else the first result's
    if shape is None:
        first = next(iter(results.values()), None)
        shape = "rows" if isinstance(first, (list, tuple, np.ndarray)) and not hasattr(first, "_fields") \
            else "summary"
    n = len(rows)
    for name, value in list(results.items()):
        many = isinstance(value, (list, tuple, np.ndarray)) and not hasattr(value, "_fields")
        if shape == "rows":
            if not many:
                failed[name] = CellState("failed", f"returned one value, where a value per row was "
                                                   f"expected (PC3)")
            elif len(value) != n:
                failed[name] = CellState("failed", f"returned {len(value)} values for {n} rows (PC4)")
            else:
                item = _item(e.tool.returns) if e.tool.returns is not None else None
                wrong = next((x for x in value if item is not None and not is_gap(x)
                              and not fits(x.item() if isinstance(x, np.generic) else x, item)), None)
                if wrong is not None:
                    failed[name] = CellState("failed", f"returned {wrong!r} among its values, which "
                                                       f"isn't {getattr(item, '__name__', item)}")
        else:
            if many and _shape(e.tool.returns) is None:
                failed[name] = CellState("failed", "returned a value per row, where one value was "
                                                   "expected (PC2)")
            elif e.tool.returns is not None and not fits(value, e.tool.returns):
                failed[name] = CellState("failed", f"returned {value!r}, which isn't "
                                                   f"{getattr(e.tool.returns, '__name__', e.tool.returns)}")
        if name in failed:
            results.pop(name)

    keys = [("row", r) for r in rows] if shape == "rows" else [("summary",)]
    ids, next_row = assign_row_ids(keys, previous)
    column_ids, next_column = assign_column_ids(names, previous)
    data = pd.DataFrame(index=pd.RangeIndex(len(ids)))
    states: dict[CellId, CellState] = {}
    for name, cid in zip(names, column_ids):
        if name in results:
            v = results[name]
            values = [None if is_gap(x) else (x.item() if isinstance(x, np.generic) else x)
                      for x in (list(v) if shape == "rows" else [v])]
        else:
            values = [None] * len(ids)
            for rid in ids:
                states[CellId(table_id, rid, cid)] = failed[name]
        data[name] = _series(values)
    data.index = pd.Index(ids, dtype="int64")
    scope = "row" if shape == "rows" else "all"          # PC7
    lineage = Lineage(
        columns=MappingProxyType({cid: ((t.id, t.column_id(name), scope),)
                                  for name, cid in zip(names, column_ids)}),
        rows=MappingProxyType(dict(zip(ids, rows)) if shape == "rows" else {}),
        all_rows=MappingProxyType({t.id: tuple(rows)}),
        keys=MappingProxyType(dict(zip(ids, keys))),
        rows_of=t.id if shape == "rows" else None)
    out = Table(table_id, data, tuple(column_ids), MappingProxyType({}), None, next_row, next_column,
                0, lineage)
    return (out.with_states(states) if states else out), calls, cancelled
