"""The workflow: the recipe (owner, 2026-12-01, D28). The named steps in
order, each a canonical expression or data (D0), what was written for each,
and (later) sections and resource specs. Assigning a step stages it
(D10): ``w["f"] = …``. A kernel runs a workflow (``Kernel(w)``) and keeps
the results; several kernels may run one workflow, each told of every
change. Nothing here runs a tool or reads a result."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Iterable

from .components import Expression, Literal, Pick, Tool, core, mod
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

    def __init__(self, tools: Iterable[Tool | Callable] = (), resources: Iterable[type] = (),
                 loaded: Any = None, *, catalog: Any = None) -> None:
        from .catalog import Catalog
        if catalog is None:
            catalog = Catalog(tools, resources, loaded)
        elif tools or resources or loaded:
            raise TypeError("a workflow takes a catalog, or tools=/resources=/loaded=, not both")
        #: what it may use (shared, read-only); its own copies below may grow (w.define(…, Type))
        self.catalog = catalog
        self.tools: dict[str, Tool] = dict(catalog.tools)
        self.resource_types: dict[str, Any] = dict(catalog.resource_types)
        loaded = catalog.loaded
        self._specs: dict[str, Any] = {}           # the resources defined: name -> ResourceSpec
        #: a deployment's ready-made resources (D29), never saved; and this workflow's
        #: changes to their unlocked settings, which are
        self.loaded: dict[str, Any] = dict(loaded or {})
        for ld in self.loaded.values():
            self.resource_types.setdefault(ld.type.name, ld.type)
        self._changes: dict[str, dict[str, Any]] = {}
        self._steps: dict[str, _Step] = {}
        self._next_table = 0
        self._kernels: list[Any] = []              # the kernels running it, told of each change
        self._own: Any = None                      # its own kernel, built on first use (D31)
        self._viewer: Any = None                   # plans from the types alone: the staged state (D34)
        self.version = 0                           # one per change, each logged (D35)
        self._log: list[LogEntry] = []
        self._by = "python"                        # who makes changes now (D36)

    @property
    def steps(self) -> tuple[str, ...]:
        return tuple(self._steps)

    def __getitem__(self, name: str) -> "Step":
        """``w["d"]``: a step handle (owner, 2026-12-01, D31, D32): run it,
        read its state, table and text; and a pick of it, as ``wf["d"]`` is,
        within this workflow only."""
        if not isinstance(name, str):
            raise TypeError(f'w[…] takes a step\'s name as text: w["p"], not {name!r}')
        return Step(name, of=self)

    @property
    def kernel(self) -> Any:
        """The workflow's own kernel, built on first use (D31): what
        ``w["d"].run()`` runs on. A server runs others: ``Kernel(w)``."""
        if self._own is None:
            from .kernel import Kernel
            self._own = Kernel(self)
        return self._own

    # ── resources (owner, 2026-12-01: D6, D30; the app's M4) ───────────────
    def define(self, name: str, rtype: Any = None, **settings: Any) -> None:
        """A resource by its settings: ``w.define("db", ClinicalDB,
        url="…", api_key=env("DB_KEY"))``, read in a step as ``res["db"]``.
        Its settings are checked against the type's; the live object is
        built by a kernel when a step first needs it."""
        from .resources import Env, spec_of, type_of_resource
        if not (isinstance(name, str) and name.isidentifier()):
            raise ValueError(f"a resource's name is a Python name, not {name!r}")
        if name in self.loaded:                    # ready-made: only its unlocked settings (D25)
            ld = self.loaded[name]
            if rtype is not None:
                raise TypeError(f"{name!r} is ready-made ({ld.type.name}): set its unlocked settings, "
                                f"w.define({name!r}, setting=…)")
            for key, value in settings.items():
                if key in ld.locked:
                    raise TypeError(f"{name!r}'s setting {key!r} is locked by the deployment")
                if isinstance(value, Env):
                    raise TypeError(f"{name!r}'s secrets are the deployment's")
            spec_of(name, ld.type, {**ld.settings, **self._changes.get(name, {}), **settings})
            self._changes[name] = {**self._changes.get(name, {}), **settings}
            if self.steps:
                self._tell(self.steps[0])
            for k in self._kernels:
                k._live.pop(name, None)
            self._record("define", name, f"w.define({name!r}, {_settings_text(settings)})")
            return
        if rtype is None:
            raise TypeError(f"w.define({name!r}, <a resource type>, …): which type?")
        rt = self.resource_types.get(rtype) if isinstance(rtype, str) else type_of_resource(rtype)
        if rt is None:
            raise TypeError(f"no resource type {rtype!r}: the types are "
                            f"{', '.join(self.resource_types) or 'none'}")
        self.resource_types.setdefault(rt.name, rt)
        self._specs[name] = spec_of(name, rt, settings)
        if self.steps:                             # its readers' plans and keys change
            self._tell(self.steps[0])
        for k in self._kernels:
            k._live.pop(name, None)
        self._record("define", name, f"w.define({name!r}, {rt.name}, {_settings_text(settings)})")

    def resource_tools(self) -> dict[str, Tool]:
        """Each resource's tools, by their text: ``res["db"].query``, the
        methods of its type marked ``@simple_step_tool``, run on its live
        object (D4, M3)."""
        out: dict[str, Tool] = {}
        for name in self.resources:
            spec = self.spec(name)
            rt = self.resource_types.get(spec.type_name) if spec is not None else None
            if rt is None:
                continue
            for attr, value in vars(rt.cls).items():
                if isinstance(value, Tool) and value.fn is not None:
                    params = value.parameters[1:]          # its object: the live resource
                    out[f'res["{name}"].{value.name}'] = Tool(
                        value.name, params, value.returns, value.fn, open=value.open, doc=value.doc,
                        extras=value.extras, panel=value.panel, resource=name)
        return out

    def _resolve_resource_tool(self, value: Any) -> Any:
        """A shorthand or an expression naming ``res["db"].method``: its tool
        resolved against the resource's type, or refused naming what's there."""
        import dataclasses
        tool = getattr(value, "tool", None)
        if not isinstance(tool, Tool) or tool.resource is None or tool.fn is not None:
            return value
        if tool.resource not in self.resources:
            raise ValueError(f"no resource {tool.resource!r}: define it, w.define({tool.resource!r}, "
                             f"<type>, …); the resources: {', '.join(self.resources) or 'none'}")
        found = self.resource_tools().get(f'res["{tool.resource}"].{tool.name}')
        if found is None:
            spec = self.spec(tool.resource)
            mine = [k.split(".", 1)[1] for k in self.resource_tools() if k.startswith(f'res["{tool.resource}"]')]
            raise ValueError(f"res[{tool.resource!r}].{tool.name} isn't a tool of {spec.type_name}: its "
                             f"tools are {', '.join(mine) or 'none'} (mark a method @simple_step_tool)")
        return dataclasses.replace(value, tool=found)

    @property
    def resources(self) -> tuple[str, ...]:
        """The resources it can read, by name: defined, and ready-made."""
        return tuple(dict.fromkeys([*self._specs, *self.loaded]))

    def spec(self, name: str) -> Any:
        """Resource *name*'s spec: defined here, or ready-made with this
        workflow's changes; None when it has neither."""
        if name in self._specs:
            return self._specs[name]
        if name in self.loaded:
            return self.loaded[name].spec(name, self._changes.get(name))
        return None

    def run_all(self) -> None:
        """Every step, in order, on the workflow's own kernel."""
        for name in self.steps:
            self.kernel.run(name)

    def __setitem__(self, name: str, value: Any) -> None:
        """A step given: data (a DataFrame, a Table, one value), None (the
        empty step), an expression, or its canonical text. Data given to a
        data step that exists replaces its table, keeping its identity
        (identity.md §2). Runs nothing."""
        if not isinstance(name, str) or not name.isidentifier():
            raise ValueError(f"a step's name is a Python name, not {name!r}")
        written = _written(value)
        value = self._resolve_resource_tool(value)
        foreign = _foreign_pick(value, self)
        if foreign is not None:                    # workflows are isolated (owner, 2026-12-01, D32)
            raise ValueError(f"{name!r} reads step {foreign.step!r} of another workflow: workflows are "
                             f"isolated; read this workflow's own, wf[{foreign.step!r}]")
        self._tell(name)
        try:
            self._set(name, value)
        finally:
            self._tell(name)
        self._record("set", name, written)

    def _set(self, name: str, value: Any) -> None:
        import pandas as pd

        from .table import Table
        from .surface import Computed, Packed, TableWritten, Written, open_, read
        if isinstance(value, str):                         # text: read as Python builds it (shorthand
            value = read(value, {**self.tools, **self.resource_tools()})   # or longhand: §8)
            value = self._resolve_resource_tool(value)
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
        self._record("edit", name, None)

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
        if self._viewer is not None:
            self._viewer._changed(name)

    # ── the staged state: from the types, no kernel needed (D34) ────────────
    def plan(self, name: str) -> Any:
        """Step *name*'s plan from the types alone: what assigning it gives,
        before anything runs."""
        if self._viewer is None:
            from .kernel import Kernel
            self._viewer = Kernel._viewing(self)
        return self._viewer.plan(name)

    def problems(self, name: str) -> tuple:
        step = self._step(name)
        if step.data is not None and not step.empty and step.source is None:
            from .kernel import _in_memory
            return (_in_memory(name),)
        return tuple(self.plan(name).problems) if step.expression is not None else ()

    def said(self, name: str) -> tuple[str, ...]:
        return tuple(self._step(name).said)

    def text(self, name: str) -> str | None:
        """Step *name*'s canonical text, as staged (its picks as written)."""
        from .text import to_text
        step = self._step(name)
        if step.waits_for is not None:
            from .surface import surface_text
            return surface_text(step.provisional)
        if step.data is not None and not step.empty:
            if step.source == "inline":
                return to_text(_load(data=inline_json(step.data.frame())))
            return None if step.source is None else to_text(_load(path=step.source))
        return None if step.expression is None else to_text(step.expression)

    # ── the log (D35, D36) ───────────────────────────────────────────────────
    @property
    def log(self) -> tuple["LogEntry", ...]:
        return tuple(self._log)

    def log_since(self, version: int) -> tuple["LogEntry", ...]:
        """The changes after *version*: what a client catches up on."""
        return tuple(e for e in self._log if e.version > version)

    def as_client(self, label: str) -> Any:
        """``with w.as_client("ann · tab 2"): …``: the changes made inside
        are logged as by *label* (recorded, never checked: D36)."""
        from contextlib import contextmanager

        @contextmanager
        def client():
            before, self._by = self._by, label
            try:
                yield self
            finally:
                self._by = before
        return client()

    def _record(self, kind: str, name: str, written: str | None) -> None:
        import time
        self.version += 1
        staged = name in self._steps
        self._log.append(LogEntry(
            self.version, kind, name, written,
            self.text(name) if staged else None,
            self.said(name) if staged else (),
            tuple((p.condition, p.message, p.fix) for p in self.problems(name)) if staged else (),
            self._by, time.time()))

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


@dataclass(frozen=True)
class Step(Pick):
    """``w["d"]``: a step of a workflow, by name (D31): ``.run()`` on the
    workflow's own kernel, ``.state``, ``.table``, ``.text``, ``.expression``;
    and a pick of it, ``w["d"]["x"]``, read within this workflow only (D32)."""

    def run(self) -> Any:
        return self.of.kernel.run(self.step)

    @property
    def state(self) -> str:
        return self.of.kernel.state(self.step).state

    # its staged state, the workflow's: no kernel needed (D34)
    @property
    def plan(self) -> Any:
        return self.of.plan(self.step)

    @property
    def problems(self) -> tuple:
        return self.of.problems(self.step)

    @property
    def said(self) -> tuple[str, ...]:
        return self.of.said(self.step)

    @property
    def table(self) -> Any:
        t = self.of.kernel.table(self.step)
        return None if t is None else t.frame()

    @property
    def text(self) -> str | None:
        return self.of.kernel.text(self.step)

    @property
    def expression(self) -> Any:
        return self.of.kernel.expression(self.step)


def _foreign_pick(value: Any, workflow: Workflow, seen: int = 0) -> Pick | None:
    """The first pick in *value* taken from another workflow, if any."""
    if seen > 50:
        return None
    if isinstance(value, Pick):
        return value if value.of is not None and value.of is not workflow else None
    if isinstance(value, (list, tuple)):
        values = value
    elif isinstance(value, dict):
        values = list(value.values())
    elif isinstance(value, Expression):
        values = [s for _, s in value.bindings] + [v for m in value.modifiers for _, v in m.args]
    else:
        values = []
        for attr in ("pick", "by", "picks", "positional", "keywords", "parts", "args", "value", "over"):
            if hasattr(value, attr) and not isinstance(value, (str, bytes)):
                v = getattr(value, attr)
                values += list(v) if isinstance(v, (list, tuple)) else [v]
    for v in values:
        found = _foreign_pick(v[1] if isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], str)
                              else v, workflow, seen + 1)
        if found is not None:
            return found
    return None


@dataclass(frozen=True)
class LogEntry:
    """One change to a workflow (D35): its version, what kind (set, edit,
    define), the step or resource, the text as written, the canonical text
    and what was said and refused then, who (D36), and when."""

    version: int
    kind: str
    step: str
    written: str | None
    canonical: str | None
    said: tuple[str, ...]
    problems: tuple[tuple, ...]
    by: str
    at: float


def _written(value: Any) -> str | None:
    """A change as written: its text, or a shorthand printed as Python
    would read it; a table, None (its canonical text says it)."""
    if isinstance(value, str):
        return value
    try:
        from .surface import surface_text
        return surface_text(value)
    except TypeError:
        return None


def _settings_text(settings: dict) -> str:
    return ", ".join(f"{k}={v!r}" for k, v in settings.items())
