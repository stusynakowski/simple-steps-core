"""The workflow: the recipe (owner, 2026-12-01, D28). The named steps in
order, each a canonical expression or data (D0), what was written for each,
and (later) sections and resource specs. Assigning a step stages it
(D10): ``w["f"] = …``. A kernel runs a workflow (``Kernel(w)``) and keeps
the results; several kernels may run one workflow, each told of every
change. Nothing here runs a tool or reads a result."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Iterable

from .components import Expression, Literal, Tool, core, mod
from .conditions import Problem

if TYPE_CHECKING:                       # annotations only: the workflow imports no pandas
    from .table import Held, Table

INLINE_CELLS = 1000                     # D15: up to about 1,000 cells in the text


@dataclass
class _Step:
    name: str
    table_id: str
    data: Table | None = None                  # a data step (or the empty step)
    expression: Expression | None = None       # with its picks as last resolved
    held: dict[tuple, Held] = field(default_factory=dict)
    empty: bool = False
    said: tuple[str, ...] = ()                 # what the resolver chose, opening a shorthand
    provisional: Any = None                    # the shorthand as written, opened before its
                                               # input's columns were known: opened again then
    waits_for: str | None = None               # not opened until this step has run (D17)
    source: str | None = None                  # a data step's values: "inline" (its text), a
                                               # file it was saved to, or None (only in memory: D16)


class Workflow:
    """The steps, in order: what is staged, saved and replicated."""

    def __init__(self, tools: Iterable[Tool | Callable] = ()) -> None:
        self.tools: dict[str, Tool] = {}
        for t in tools:
            tool = t if isinstance(t, Tool) else Tool.of(t)
            self.tools[tool.name] = tool
        self._steps: dict[str, _Step] = {}
        self._next_table = 0
        self._kernels: list[Any] = []              # the kernels running it, told of each change

    @property
    def steps(self) -> tuple[str, ...]:
        return tuple(self._steps)

    def __setitem__(self, name: str, value: Any) -> None:
        """A step given: data (a DataFrame, a Table, one value), None (the
        empty step), an expression, or its canonical text. Data given to a
        data step that exists replaces its table, keeping its identity
        (identity.md §2). Runs nothing."""
        if not isinstance(name, str) or not name.isidentifier():
            raise ValueError(f"a step's name is a Python name, not {name!r}")
        self._tell(name)
        try:
            self._set(name, value)
        finally:
            self._tell(name)

    def _set(self, name: str, value: Any) -> None:
        import pandas as pd

        from .table import Table
        from .surface import Computed, Packed, TableWritten, Written, open_, read
        if isinstance(value, str):                         # text: read as Python builds it (shorthand
            value = read(value, self.tools)                # or longhand: app-surface.md §8)
            from .components import reads_workflow
            if getattr(getattr(value, "tool", None), "run_at_declaration", False) \
                    and not reads_workflow(value):
                value = value.run()                        # D27: what Python does with the line
        if isinstance(value, Packed):
            raise ValueError(f"{value.written} packs an argument's cells: it goes in a tool's call, "
                             f"f[mod.map()](xs={value.written}), not as a step")
        if isinstance(value, (Written, TableWritten, Computed)):     # a shorthand: opened, its choices said
            schemas = self._schemas_before(name)
            opened = open_(value, schemas, name)
            if opened.expression is None and opened.waits_for is not None:
                step = self._steps.get(name) or _Step(name, self._table_id())
                step.data, step.empty, step.expression, step.held = None, False, None, {}
                step.provisional, step.waits_for, step.said = value, opened.waits_for, opened.said
                self._steps[name] = step
                return
            if opened.expression is None:
                raise ValueError("; ".join(str(p) for p in opened.problems))
            for helper, expression in opened.steps:      # a method as an argument: its own step,
                there = self._steps.get(helper)           # just before the step that reads it
                if there is not None and (there.expression is None or not there.expression.tool.core):
                    raise ValueError(f"a method given as an argument makes the step {helper!r}, and "
                                     f"{helper!r} is a step of yours: rename it, or write the method "
                                     f"as a step of its own")
                self[helper] = expression
                self._before(helper, name)
            provisional = value if opened.provisional else None      # opened again once known
            value = opened.expression
            said = opened.said
        else:
            said, provisional = (), None
        step = self._steps.get(name) or _Step(name, self._table_id())
        step.said = tuple(said)
        step.provisional, step.waits_for = provisional, None
        inline = _inline_data(value)
        if inline is not None:                           # load_table(data=…): a data step's own form
            value = inline
        if isinstance(value, Expression):
            step.data, step.empty, step.expression = None, False, value
            step.held = {}
            self._steps[name] = step
            self._hold(step)
            return
        step.expression, step.held = None, {}
        if value is None:
            step.data, step.empty = Table.of(pd.DataFrame({name: ["empty"]}), id=step.table_id), True
        elif isinstance(value, Table):
            step.data, step.empty, step.table_id = value, False, value.id
        else:
            frame = value if isinstance(value, pd.DataFrame) else pd.DataFrame({name: [value]})
            if step.data is not None and not step.empty:
                step.data = step.data.replace(frame)
            else:
                step.data = Table.of(frame, id=step.table_id)
            step.empty = False
        step.source = "inline" if step.data is not None and not step.empty and \
            inline_json(step.data.frame()) is not None else None
        self._steps[name] = step

    def edit(self, name: str, change: Callable[[Table], Table]) -> None:
        """A data step's table edited in place, by *change* (a Table's own
        edits keep every id they can: identity.md §2)."""
        from .table import Table
        step = self._data_step(name)
        out = change(step.data)
        if not isinstance(out, Table) or out.id != step.table_id:
            raise ValueError("an edit gives the step's table, edited (Table.insert_rows, "
                             "set_value, …)")
        step.data = out
        step.source = "inline" if inline_json(out.frame()) is not None else None   # edited: in step
        self._tell(name)

    def _before(self, first: str, then: str) -> None:
        """*first* moved just before *then*, when *then* is a step already."""
        names = list(self._steps)
        if then not in names or names.index(first) < names.index(then):
            return
        names.remove(first)
        names.insert(names.index(then), first)
        self._steps = {n: self._steps[n] for n in names}
        self._tell(first)

    def _table_id(self) -> str:
        self._next_table += 1
        return f"t{self._next_table}"

    def _step(self, name: str) -> _Step:
        if name not in self._steps:
            raise KeyError(f"no step {name!r}: the steps are {', '.join(self._steps) or 'none'}")
        return self._steps[name]

    def _data_step(self, name: str) -> _Step:
        step = self._step(name)
        if step.data is None or step.empty:
            raise ValueError(f"{name!r} isn't a data step")
        return step

    # ── the kernels running it ──────────────────────────────────────────────
    def _tell(self, name: str) -> None:
        for k in self._kernels:
            k._changed(name)

    def _hold(self, step: _Step) -> None:
        for k in self._kernels[:1]:
            k._hold(step)

    def _schemas_before(self, name: str) -> dict:
        """The schemas a new step is opened against: its kernel's (what has
        run, else the plans), or, run nowhere yet, the plans alone."""
        from .kernel import Kernel
        k = self._kernels[0] if self._kernels else Kernel._viewing(self)
        return dict(k._schemas_before(name))


# ── data steps: loading a value, in the canonical form (owner, 2026-12-01) ──
INLINE_CELLS = 1000                     # D15: up to about 1,000 cells in the text


def inline_json(frame: Any) -> str | None:
    """*frame* as JSON text (``{"column": [values]}``) when it fits inline
    and JSON keeps it exactly (its columns, dtypes and values read back the
    same); else None."""
    import json
    import math

    import pandas as pd
    if frame.size > INLINE_CELLS or not all(isinstance(c, str) for c in frame.columns):
        return None

    def plain(v: Any) -> Any:
        if hasattr(v, "item") and not isinstance(v, (list, dict, str)):
            v = v.item()
        if v is None or v is pd.NA or (isinstance(v, float) and math.isnan(v)):
            return None
        return v
    try:
        text = json.dumps({c: [plain(v) for v in frame[c].tolist()] for c in frame.columns},
                          allow_nan=False)
        back = pd.DataFrame(json.loads(text))
    except (TypeError, ValueError):
        return None
    mine = frame.reset_index(drop=True)
    if list(back.columns) != list(mine.columns) or not back.dtypes.equals(mine.dtypes) \
            or not back.equals(mine):
        return None
    return text


def _load(**binding: Any) -> Expression:
    from .components import core
    return core.load_table[mod.calls.once(), mod.output.unnest(into="table")](**binding)


def _inline_data(value: Any) -> Any:
    """``core.load_table[…](data='…')``: the value it writes, as a frame."""
    if not (isinstance(value, Expression) and value.tool.core and value.tool.name == "load_table"):
        return None
    data, path = value.binding("data"), value.binding("path")
    if path is not None or not isinstance(data, Literal) or not isinstance(data.value, str):
        return None
    import json

    import pandas as pd
    return pd.DataFrame(json.loads(data.value))


