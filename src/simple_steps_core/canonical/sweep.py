"""One call per combination of settings: a sweep (grammar.md §6.3, K-o.combo;
D23: the values come in the call).

    fit[mod.calls.each_combination(["model", "window"])](
        model=["a", "b"], window=[7, 30], data=wf["p"]["x"])

The parameters swept are **named**, so a list is never guessed to be a set
of values; each is bound to a literal list of its values. One call per
combination, the first named outermost; each lands as **one row**, the
swept values beside the output, a column per swept parameter. Anything else
bound is the same in every call: a literal, a resource, or a pick **nested
over everything** (a per-row pick has no row here: R15).
"""

from __future__ import annotations

import itertools
import time
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any


from .components import Expression, Literal, Pick, Resource, strict
from .conditions import Problem
from .types import DECLARED, UNKNOWN, Column, Rows, Schema, fits, for_tool, is_gap, type_of, union


def plan_each_combination(planner: Any) -> Any:
    from .plan import Plan
    e: Expression = planner.e
    problems = planner.problems
    of = e.of_class("calls")[0].arg("of")
    of = [of] if isinstance(of, str) else list(of) if isinstance(of, (list, tuple)) else None
    bound = dict(e.bindings)
    if not of or not all(isinstance(n, str) for n in of):
        problems.append(Problem("RF8", "each_combination names the parameters it sweeps",
                                'mod.calls.each_combination(["model", "window"])'))
        return Plan(None, tuple(problems))
    for n in of:
        src = bound.get(n)
        if not (isinstance(src, Literal) and isinstance(src.value, (list, tuple)) and src.value):
            problems.append(Problem("RF5", f"each_combination sweeps {n!r}, which is bound to "
                                           f"{'nothing' if src is None else 'one value'}",
                                    f"bind its values: {n}=[…]"))
    twice = sorted({n for n in of if of.count(n) > 1})
    if twice:
        problems.append(Problem("TK24", f"each_combination names {twice[0]!r} twice"))
    others = [m for m in e.modifiers if m.cls == "output" and m.word != "rename"] + \
             [m for m in e.of_class("input") if m.word != "nest"]
    if others:
        problems.append(Problem("RP0", f"mod.{others[0].cls}.{others[0].word} with each_combination "
                                       f"comes later"))
    nests = {m.arg("param"): m for m in e.of_class("input") if m.word == "nest"}
    for n, src in bound.items():
        if isinstance(src, Pick):
            if n not in nests or nests[n].arg("over", "all") != "all":
                problems.append(Problem("R15", f"{n!r} is a pick, and a sweep's calls have no row: "
                                               f"nest it over everything",
                                        f'mod.input.nest("{n}", over="all")'))
            else:
                planner.schema_of(src)
    if problems:
        return Plan(None, tuple(problems))
    count = 1
    for n in of:
        count *= len(bound[n].value)
    swept = [Column(n, union({type_of(v) for v in bound[n].value}), "observed", False) for n in of]
    rename = next((m.arg("to") for m in e.of_class("output") if m.word == "rename"), None)
    name = rename if isinstance(rename, str) else planner.step
    if name in of:
        problems.append(Problem("R26", f"the output's name {name!r} is a swept parameter's",
                                "mod.output.rename(\"…\")"))
        return Plan(None, tuple(problems))
    ret = e.tool.returns
    out = Column(name, ret, DECLARED if ret is not None else UNKNOWN)
    planner.sweep = (of, name)
    return Plan(Schema(tuple(swept) + (out,), Rows.exactly(count)), (), tuple(planner.warnings))


def run_each_combination(e: Expression, planner: Any, inputs: Mapping[str, Table],
                         resources: Mapping[str, Any], table_id: str, previous: Table | None,
                         on_event: Any, cancel: Any) -> tuple[Table, int, bool]:
    from .table import CellId, CellState, Lineage, Table
    import pandas as pd
    from .core_tools import assign_column_ids, assign_row_ids
    from .run import Event, _row_ids, _series
    of, name = planner.sweep
    bound = dict(e.bindings)
    fixed, nested_from = {}, []
    for n, src in bound.items():
        if n in of:
            continue
        if isinstance(src, Literal):
            fixed[n] = src.value
        elif isinstance(src, Resource):
            fixed[n] = resources[src.name]
        else:                                            # a pick, nested over everything
            t = inputs[src.step]
            col = src.columns if isinstance(src.columns, str) else src.columns[0]
            rows = _row_ids(src, t)
            fixed[n] = [None if is_gap(v) else v
                        for v in (t.value(CellId(t.id, r, t.column_id(col))) for r in rows)]
            nested_from.append((t, col, rows))
    retries = next((m.arg("retry") for m in e.of_class("run") if m.word == "on_failure"
                    and m.arg("retry") is not None), 0) or 0
    default = next(((True, m.arg("default")) for m in e.of_class("run") if m.word == "on_failure"
                    and any(k == "default" for k, _ in m.args)), (False, None))
    stop_after = next((m.arg("stop_after") for m in e.of_class("run") if m.word == "on_failure"
                       and m.arg("stop_after") is not None), None)
    combos = list(itertools.product(*[bound[n].value for n in of]))
    values, states, failures, calls, cancelled = [], {}, 0, 0, False
    for i, combo in enumerate(combos):
        if cancel.cancelled:
            cancelled = True
            for j in range(i, len(combos)):
                values.append(None)
                states[j] = CellState("pending", "cancelled")
            break
        if stop_after is not None and failures >= stop_after:
            values.append(None)
            states[i] = CellState("blocked", f"the step stopped after {failures} failed calls")
            continue
        started = time.perf_counter()
        kwargs = {**fixed, **dict(zip(of, combo))}
        error = None
        for _ in range(1 + retries):
            try:
                value = e.tool.fn(**{k: for_tool(v) for k, v in kwargs.items()})
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
                continue
            if e.tool.returns is not None and not fits(value, e.tool.returns):
                error = (f"{e.tool.name} returned {value!r}, which isn't "
                         f"{getattr(e.tool.returns, '__name__', e.tool.returns)} as it declares")
                break
            error = None
            break
        calls += 1
        if error is None:
            values.append(value)
            if value is None:
                states[i] = CellState("known")
        elif default[0]:
            values.append(default[1])
            states[i] = CellState("known", f"the default, after: {error}")
        else:
            values.append(None)
            states[i] = CellState("failed", error)
            failures += 1
        if on_event is not None:
            on_event(Event("call", i + 1, len(combos), states.get(i, CellState("known")).state,
                           time.perf_counter() - started))
    if on_event is not None:
        on_event(Event("cancelled" if cancelled else "done", calls, len(combos)))
    keys = [("combo", tuple(strict(v) for v in c)) for c in combos]
    ids, next_row = assign_row_ids(keys, previous)
    names = list(of) + [name]
    column_ids, next_column = assign_column_ids(names, previous)
    data = pd.DataFrame(index=pd.RangeIndex(len(ids)))
    for j, n in enumerate(of):
        data[n] = _series([c[j] for c in combos])
    data[name] = _series(values)
    data.index = pd.Index(ids, dtype="int64")
    lineage = Lineage(
        columns=MappingProxyType({column_ids[-1]: tuple((t.id, t.column_id(col), "all")
                                                        for t, col, _ in nested_from)}),
        all_rows=MappingProxyType({t.id: tuple(rows) for t, _, rows in nested_from}),
        keys=MappingProxyType(dict(zip(ids, keys))))
    out = Table(table_id, data, tuple(column_ids), MappingProxyType({}), None, next_row, next_column,
                0, lineage)
    cell_states = {CellId(table_id, ids[i], column_ids[-1]): s for i, s in states.items()}
    return (out.with_states(cell_states) if cell_states else out), calls, cancelled
