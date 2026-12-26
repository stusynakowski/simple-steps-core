"""A kernel on the new core: steps in a workflow, outputs in a store, and
every state read off the two (model.md §8.1, the session model SM;
roadmap phase 3, foundation 1).

**Two things are kept, and nothing else:** the workflow (each step's data,
or its expression and the picks in it, held by identity) and a **store** of
outputs, each filed under its **run key**: a hash of the step's **spec id**
and the **data versions** of the inputs it read. The store is a part that
can be swapped (hook 6): anything with ``get``, ``put`` and ``latest``.

**Every state is derived when asked**, never kept as a flag:

| A step is | When |
|---|---|
| ``invalid`` | its expression has problems now (its plan, or a pick whose row is gone) |
| ``completed`` | the store holds an output for its run key now |
| ``failed`` | as ``completed``, and that output has failed cells |
| ``stale`` | no output for its run key now, but an earlier one; with the reason, the difference between the two keys |
| ``staged`` | no output at all |

A data step is ``completed``: its data is its output. An **empty step** (no
expression yet) is a 1×1 table holding ``"empty"``, its column named after
the step, ``staged``, and nothing can read it.

The **spec id** hashes the expression's canonical text with each pick's rows
held by **row id**, never row number, so an input sorted leaves the step's
spec as it was; with the tool's code and the spec ids of what it reads. A
**data version** hashes a table's values, names, row and column ids and
states: lineage names ids, so they are part of what an output was made from.
"""

from __future__ import annotations

import hashlib
import inspect
import threading
from collections.abc import Callable, Iterable, Mapping
from contextlib import contextmanager
from dataclasses import field, replace
from typing import Any

import pandas as pd

from .components import Expression, Group, Literal, Modifier, Pick, Tool, mod
from .conditions import Problem
from .ledger import Chain
from .step import Status
from .store import MemoryStore, Record, Store
from .plan import Plan, plan
from .run import Cancel, Event, run
from .table import Held, Table, hold, resolve
from .text import to_text
from .types import Schema, schema_of


# ── steps ───────────────────────────────────────────────────────────────────

def _sha(*parts: Any) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(repr(p).encode())
        h.update(b"\x00")
    return h.hexdigest()


def data_version(table: Table) -> str:
    """A hash of a table's values, names, ids and states."""
    from .stored import version_text                  # an array by its content; a handle as its value
    columns = [(name, [version_text(v) for v in table.data[name].tolist()]) for name in table.names]
    states = sorted((c.row, c.column, s.state, s.reason) for c, s in table.states.items())
    return _sha(table.id, table.names, table.column_ids, table.row_ids, columns, states)


def tool_code(tool: Tool) -> str:
    """A hash of a tool's code: its source, or its bytecode when there is none."""
    fn = tool.fn
    if fn is None:
        return _sha("core", tool.name)
    try:
        return _sha(_without_decorators(inspect.getsource(fn)))     # its declaring isn't its code
    except (OSError, TypeError):
        code = getattr(fn, "__code__", None)
        return _sha(code.co_code, code.co_consts) if code is not None else _sha(repr(fn))




from .workflow import INLINE_CELLS, Workflow, _Step, _inline_data, _load, inline_json  # noqa: E402



class _Writer:
    """A kernel's writes to its folder (D74), one after another on a thread
    of their own, so a run isn't kept waiting; ``wait`` until they're done.
    Every writer is waited for when Python exits."""

    _all: Any = None

    def __init__(self, lost: set) -> None:
        import queue
        import threading
        import weakref
        self._jobs: Any = queue.Queue()
        self._lost, self._error = lost, None
        self._thread = threading.Thread(target=self._work, name="simple-steps-writer", daemon=True)
        self._thread.start()
        if _Writer._all is None:
            import atexit
            _Writer._all = weakref.WeakSet()
            atexit.register(lambda: [w.wait(quiet=True) for w in list(_Writer._all)])
        _Writer._all.add(self)

    def put(self, job: tuple) -> None:
        self._jobs.put(job)

    def _work(self) -> None:
        from . import saving
        while True:
            job = self._jobs.get()
            try:
                saving.finish(job, self._lost)
            except Exception as e:                       # kept, said at the next wait
                self._error = e
            finally:
                self._jobs.task_done()

    def wait(self, quiet: bool = False) -> None:
        self._jobs.join()
        error, self._error = self._error, None
        if error is not None and not quiet:
            raise error

class Kernel:
    """One live workflow: its catalog of tools, its resources, its steps in
    order, and the store of their outputs."""

    def handle(self, message: Any) -> Any:
        """The app's one way in (system/kernel/handle.md; D69, D70): a public
        message (a dataclass of canonical/messages.py, or its JSON) and its
        reply (the same: a dataclass, or JSON). Steps by identity."""
        from .handle import handle
        with self._writes_held():                       # one message, one write (D74)
            return handle(self, message)

    def __init__(self, workflow: Workflow | None = None, *, tools: Iterable[Any] = (),
                 resources: Iterable[type] = (), loaded: Any = None,
                 live: Mapping[str, Any] | None = None, store: Store | None = None,
                 attach: bool = True, undo_limit: int = 100, cell_types: Iterable[Any] = (),
                 folder: Any = None, inline: int = 1_000_000) -> None:
        """``Kernel(tools=[…], resources=[types], loaded={…})``: the parent,
        its workflow created with it, ``k.workflow`` (owner, 2026-12-01,
        D37). ``Kernel(workflow=w)``: another kernel running a workflow that
        exists (D28). ``live=``: objects given as they are, by name.
        ``cell_types=``: yours, tried ahead of the built-ins (cell_types.py, M11).
        ``folder=``: kept there as it goes (D74): every output written the
        moment it lands, the workflow after every change; ``Kernel.open``
        brings it back, nothing re-run. ``inline=``: in a folder, a cell over
        this many bytes (and every image and chart) is written there on its
        own, a handle kept in memory (stored.py)."""
        from .catalog import Catalog
        from .cell_types import BUILT_IN, CellType
        for t in cell_types:
            if not isinstance(t, CellType):
                raise TypeError(f"cell_types takes CellType(name, matches, summary), not {t!r}")
        #: the cell types, in the order tried: yours, then the built-ins
        self.cell_types = tuple(cell_types) + BUILT_IN
        if isinstance(workflow, Catalog):               # Kernel(catalog): its workflow from it
            if tools or resources or loaded:
                raise TypeError("a kernel takes a catalog, or tools=/resources=/loaded=, not both")
            workflow = Workflow(catalog=workflow)
            if attach:
                workflow._own = self
        elif workflow is None:
            workflow = Workflow(tools=tools, resources=resources, loaded=loaded)
            if attach:
                workflow._own = self                     # its own kernel is this one
        elif not isinstance(workflow, Workflow) or tools or resources or loaded:
            raise TypeError("Kernel(catalog) or Kernel(tools=…, resources=…) creates its workflow; "
                            "Kernel(workflow=w) runs one that exists, with its own catalog")
        self.workflow = workflow
        self.catalog = workflow.catalog
        if attach:
            workflow._kernels.append(self)
        self.resources = dict(live or {})             # live objects given as they are
        self._live: dict[str, Any] = {}               # built from the workflow's specs, on first use
        self._failed: dict[str, str] = {}             # a spec that couldn't be built: why
        self.store: Store = store if store is not None else MemoryStore()
        self._plans: dict[str, Plan] = {}          # each step's plan, kept until the workflow changes
        self._hashes: dict[tuple, str] = {}        # a file's contents' hash, by (path, size, change time)
        # a refusal found by running, by the run key it was found for: the step stays
        # invalid until something it depends on changes that key (cleanup.md X9)
        self._refused: dict[str, tuple[tuple[Problem, ...], tuple[str, ...], str]] = {}
        # undo (D44, piece 6): each step's chain of changes to its sheet, and the runs it
        # doesn't show (undone or cleared: hidden, kept until housekeeping), by identity
        if not (isinstance(undo_limit, int) and undo_limit >= 0):
            raise ValueError(f"undo_limit is how many changes each step can undo: a whole "
                             f"number, 0 or more, not {undo_limit!r}")
        #: how many changes each step can undo (D49): the oldest falls off, as in a spreadsheet
        self.undo_limit = undo_limit
        self._serial = 0
        self._hidden: dict[str, set[int]] = {}
        self._chains: dict[str, Chain] = {}         # (kind, before, after) per change
        self._memo: dict[str, tuple] = {}            # D58: per step, (what it runs, its memo)
        # D74: the folder it's kept in, as it goes (None: in memory only)
        self.folder = None
        if not (isinstance(inline, int) and inline >= 0):
            raise ValueError(f"inline is a size in bytes: a whole number, 0 or more, not {inline!r}")
        #: a cell over this many bytes, and every image and chart, goes to the folder on its own
        self.inline = inline
        self._known: dict[int, tuple] = {}           # each table in the folder: id → (table, its folder)
        self._unsaved, self._writing = False, False
        # phase 7 (owner, 2026-12-23): one lock for the kernel's state, let go only while a
        # tool is called; one run at a time (RN1); jobs run in the background by one worker
        self._lock = threading.RLock()
        self._idle = threading.Condition(self._lock)
        self._local = threading.local()               # per thread: the action it's in, its run
        self._run_by: int | None = None               # the thread running now
        self._running: Cancel | None = None           # that run's cancel
        from .jobs import Jobs
        self._jobs = Jobs(self)
        self._writer: _Writer | None = None          # writes in the background, in order (D74)
        self._lost: set = set()                      # outputs the writer couldn't keep: written again
        if folder is not None:
            from pathlib import Path
            folder = Path(folder).expanduser()
            if (folder / "workflow.json").exists():
                raise ValueError(f"{str(folder)!r} holds a workflow already: Kernel.open({str(folder)!r}, "
                                 f"tools=[…]) carries on with it")
            self._keep_in(folder)

    # ── kept on disk as it goes (D74) ──────────────────────────────────────
    @classmethod
    def open(cls, folder: Any, tools: Iterable[Tool | Callable] = (),
             resources: Iterable[type] = (), loaded: Any = None,
             live: Mapping[str, Any] | None = None, **settings: Any) -> "Kernel":
        """The kernel kept in *folder* (``Kernel(folder=…)``), as it was:
        nothing re-run; it carries on writing there. (``Kernel.load`` reads
        a saved folder and leaves it as it is.)"""
        from pathlib import Path
        from .saving import load
        folder = Path(folder).expanduser()
        k = load(folder, tools, live, resources, loaded)
        for key, value in settings.items():
            if key == "undo_limit":
                k.undo_limit = value
            elif key == "inline":
                k.inline = value
            elif key == "cell_types":
                from .cell_types import BUILT_IN
                k.cell_types = tuple(value) + BUILT_IN
            else:
                raise TypeError(f"Kernel.open takes undo_limit=, cell_types= and inline=, not {key}=")
        k._known = dict(getattr(k, "_read_from", {}))
        k._as_it_is_now()
        k._keep_in(folder)
        return k

    def _as_it_is_now(self) -> None:
        """Reloaded, a session is as it is now (owner, 2026-12-22: a
        spreadsheet's convention: undo doesn't survive a reload): each step
        keeps the run it shows and its latest; every other run, and the runs
        of removed steps, dropped (D76)."""
        here = {s.identity: n for n, s in self._steps.items()}
        keep: set = set()
        for identity, name in here.items():
            latest = self.store.latest(identity)
            if latest is not None:
                keep.add(latest.serial)
            if self._steps[name].expression is not None:
                current = self._current(name)
                if current is not None:
                    keep.add(current.serial)
        gone = {r.serial for r in self.store.all() if r.serial not in keep}
        if gone:
            self.store.forget(gone)
        self._hidden = {}

    def _keep_in(self, folder: Any) -> None:
        """Kept in *folder* from now on: written now, whole (anything left
        over from before removed), then as it goes, in the background."""
        from .saving import save
        self.folder = folder
        self._unsaved = False
        save(self, folder, known=self._known)

    def _scratch(self) -> Any:
        """This kernel's scratch folder, made when first needed: where a
        table that can't be written inline is kept while there's no folder
        (owner, 2026-12-22); removed when the kernel is."""
        if getattr(self, "_scratch_folder", None) is None:
            import shutil
            import tempfile
            import weakref
            from pathlib import Path
            self._scratch_folder = Path(tempfile.mkdtemp(prefix="simple-steps-"))
            weakref.finalize(self, shutil.rmtree, str(self._scratch_folder), True)
        return self._scratch_folder

    def _in_scratch(self, table: Any) -> str | None:
        """*table* written to the scratch folder: the file its step reads,
        or None if it can't be kept in a file either (RW1 then)."""
        import secrets
        from .saving import write_table
        where = self._scratch() / f"{table.id}-{secrets.token_hex(6)}"
        if write_table(table, where):
            return None
        return str(where / "table.parquet")

    def flush(self) -> None:
        """Wait until everything is on disk (D74: written in the background
        as it goes). Raises what the writer couldn't do."""
        if self._writer is not None:
            self._writer.wait()

    def _dirty(self) -> None:
        """Something changed: written now, or when what holds writes ends."""
        if self.folder is None:
            return
        self._unsaved = True
        if not self._held:
            self._write()

    def _write(self) -> None:
        if self.folder is None or not self._unsaved or self._writing:
            return
        from .saving import save
        self._writing = True
        try:
            self._unsaved = False
            job = save(self, self.folder, known=self._known, later=True, lost=self._lost)
        finally:
            self._writing = False
        if self._writer is None:
            self._writer = _Writer(self._lost)
        self._writer.put(job)

    @property
    def _held(self) -> int:
        """How deep this thread is in ``_writes_held`` (a run in the
        background holds its own)."""
        return getattr(self._local, "held", 0)

    @_held.setter
    def _held(self, value: int) -> None:
        self._local.held = value

    @property
    def _as_read(self) -> bool:
        """This thread is running a section: inputs outside it read as they are (D7)."""
        return getattr(self._local, "as_read", False)

    @_as_read.setter
    def _as_read(self, value: bool) -> None:
        self._local.as_read = value

    @property
    def _action(self) -> int | None:
        return getattr(self._local, "action", None)

    @_action.setter
    def _action(self, value: int | None) -> None:
        self._local.action = value

    @contextmanager
    def _writes_held(self) -> Any:
        """Changes inside are written once, at the end (a message, a run),
        and nothing else changes the kernel meanwhile (its lock)."""
        with self._lock:
            self._held += 1
            if self._held == 1:
                self._action = None                      # one action: its changes share a stamp
            try:
                yield
            finally:
                self._held -= 1
                if not self._held:
                    self._write()

    @contextmanager
    def _one_run(self, cancel: Cancel | None = None) -> Any:
        """One run at a time in a kernel (RN1): a run started while another
        is going waits for it; within one run, nested runs are its own. Its
        cancel is what ``k.cancel()`` reaches."""
        me = threading.get_ident()
        with self._lock:
            outer = self._run_by != me
            if outer:
                while self._run_by is not None:
                    self._idle.wait()
                self._run_by, self._running = me, cancel or Cancel()
        try:
            yield self._running
        finally:
            if outer:
                with self._lock:
                    self._run_by, self._running = None, None
                    self._idle.notify_all()

    @contextmanager
    def _let_go(self) -> Any:
        """The lock let go while a tool is called, so edits never wait (RN4)
        and the app reads as cells fill; taken again after."""
        try:
            saved = self._lock._release_save()           # every level this thread holds
        except RuntimeError:                             # not held here: nothing to let go
            yield
            return
        try:
            yield
        finally:
            self._lock._acquire_restore(saved)

    def cancel(self, job: str | None = None) -> bool:
        """Stop a run between calls (owner, 2026-12-23): the job *job*, or
        with none, the run going now (in the background or not) and every
        job waiting. The cells done are kept; the step is stale, saying how
        many weren't reached; running it again calls only those. Whether
        anything was stopped."""
        return self._jobs.cancel(job)

    @property
    def jobs(self) -> tuple:
        """The runs in the background not yet ended, oldest first."""
        return self._jobs.open()

    def subscribe(self, listener: Callable[[Any], None], *, json: bool = False) -> Callable[[], None]:
        """*listener* is told each job's events (owner, 2026-12-23: pushed):
        ``JobStarted``, ``CellsFilled`` (at most ten a second a step, and its
        last), ``StatusChanged`` (a step landed: its status and every
        step's), ``JobEnded``; as JSON with *json*. Called on the kernel's
        worker thread: hand the event on, don't wait there. Gives the
        function that unsubscribes."""
        return self._jobs.subscribe(listener, as_json=json)

    # ── resources: built from the workflow's specs, on first use ───────────
    def resource(self, name: str) -> Any:
        """The live object of resource *name*: one given, or built from the
        workflow's spec the first time it's needed and kept (one per
        kernel, D6), its ``env`` settings read now (D30)."""
        import os
        if name in self.resources:
            return self.resources[name]
        if name in self._live:
            return self._live[name]
        spec = self.workflow.spec(name)
        if spec is None:
            raise KeyError(f"no resource {name!r}: the resources are "
                           f"{', '.join([*self.resources, *self.workflow.resources]) or 'none'}")
        rt = self.workflow.resource_types.get(spec.type_name)
        if rt is None:
            raise KeyError(f"its type {spec.type_name!r} isn't given")
        ld = self.workflow.loaded.get(name)
        if ld is not None and ld.shared and name not in self.workflow._changes and ld.live is not None:
            return ld.live                            # shared: one for every kernel (D24)
        from .resources import Env
        settings = {}
        for k, v in spec.settings:
            if isinstance(v, Env):
                if v.name not in os.environ:
                    raise KeyError(f"the environment variable {v.name!r} isn't set")
                v = os.environ[v.name]
            settings[k] = v
        try:
            obj = rt.cls(**settings)
        except Exception as e:                        # its constructor's own failure, said
            self._failed[name] = f"{type(e).__name__}: {e}"
            raise RuntimeError(self._failed[name]) from None
        self._failed.pop(name, None)
        if ld is not None and ld.shared and name not in self.workflow._changes:
            ld.live = obj                             # held by the deployment's Loaded
            return obj
        self._live[name] = obj
        return obj

    def resource_state(self, name: str) -> tuple[str, str | None]:
        """("ready" | "not loaded" | "failed", why)."""
        ld = self.workflow.loaded.get(name)
        if name in self.resources or name in self._live or (
                ld is not None and ld.shared and ld.live is not None and name not in self.workflow._changes):
            return ("ready", None)
        if name in self._failed:
            return ("failed", self._failed[name])
        problem = self._resource_problem(name)
        return ("failed", problem.message) if problem else ("not loaded", None)

    def _resource_problem(self, name: str) -> Problem | None:
        """What stops resource *name* being built, known without building it."""
        if name in self.resources or name in self._live:
            return None
        spec = self.workflow.spec(name)
        if spec is None:
            return Problem("RN1", f"no resource {name!r}",
                           f"define it: w.define({name!r}, <type>, …); the resources: "
                           f"{', '.join([*self.resources, *self.workflow.resources]) or 'none'}")
        if spec.type_name not in self.workflow.resource_types:
            return Problem("RN2", f"res[{name!r}]'s type {spec.type_name!r} isn't given",
                           f"give it: Workflow(resources=[{spec.type_name}, …])")
        missing = spec.missing()
        if missing:
            return Problem("RN2", f"res[{name!r}] needs the environment variable {missing[0]!r}, "
                                  f"which isn't set", f"set {missing[0]} where the kernel runs")
        if name in self._failed:
            return Problem("RN3", f"res[{name!r}] couldn't be built: {self._failed[name]}",
                           "check its settings: w.define(…)")
        return None

    def _resource_keys(self, step: Any) -> list:
        """What a step's run key holds of the resources it reads: a spec, by
        its type and settings (env by name: a new secret isn't new work); a
        live object given, by its type."""
        out = []
        for r in _resources_read(step.expression):
            spec = self.workflow.spec(r)
            out.append((r, spec.key() if spec is not None else
                        type(self.resources[r]).__qualname__ if r in self.resources else None))
        return out

    @classmethod
    def _viewing(cls, workflow: Workflow) -> "Kernel":
        """A kernel that only reads a workflow (no outputs, not told of
        changes): its plans, for opening a step no kernel runs yet."""
        return cls(workflow, attach=False)

    # ── the workflow it runs ────────────────────────────────────────────────
    @property
    def tools(self) -> dict[str, Tool]:
        return self.workflow.tools

    @property
    def _steps(self) -> dict[str, _Step]:
        return self.workflow._steps

    @property
    def _next_table(self) -> int:
        return self.workflow._next_table

    @_next_table.setter
    def _next_table(self, value: int) -> None:
        self.workflow._next_table = value

    @property
    def _step_names(self) -> tuple[str, ...]:
        return self.workflow.steps

    def _table_id(self) -> str:
        return self.workflow._table_id()

    def _table(self, name: str) -> Table | None:
        """A step's table now: its data, or its current output (else its
        latest, stale; else None)."""
        step = self._step(name)
        if step.data is not None:
            return step.data
        record = self._current(name) or self._latest(step.identity)
        return record.output if record is not None else None

    def _expression(self, name: str) -> Expression | None:
        """A step's expression, its picks at their rows' numbers now."""
        step = self._step(name)
        if step.expression is None:
            return None
        resolved, _ = self._resolved(step)
        return resolved or step.expression

    def _text(self, name: str) -> str | None:
        """The step's canonical text; a step waiting for its input (D17), what
        was written."""
        step = self._step(name)
        if step.refused is not None:                     # D52: kept as written, no canonical text
            return None
        if step.waits_for is not None:
            from .surface import surface_text
            return surface_text(step.provisional)
        if step.data is not None and not step.empty:     # a data step: loading it (D0, D14)
            if step.source == "inline":
                return to_text(_load(data=inline_json(step.data.frame())))
            return None if step.source is None else to_text(_load(path=step.source))
        e = self._expression(name)
        return None if e is None else to_text(e)

    # ── states ──────────────────────────────────────────────────────────────
    def _planned(self, name: str) -> Plan:
        """The step's plan. Planning a step plans the earlier ones it may read,
        so plans are kept until the workflow or its outputs change (else it
        grows exponentially with steps declared and not yet run)."""
        if name not in self._plans:
            self._plans[name] = self._plan(name)
        return self._plans[name]

    def _changed(self, step: str | None = None) -> None:
        """The workflow or its outputs changed at *step*: its plan and every
        later step's are worked out again (a plan reads only earlier steps);
        with no step, every plan."""
        self._dirty()
        if step is None or step not in self._steps:
            if step is None:
                self._plans = {}
            return
        names = list(self._steps)
        after = set(names[names.index(step):])
        self._plans = {n: p for n, p in self._plans.items() if n not in after}

    def _plan(self, name: str) -> Plan:
        step = self._step(name)
        if step.refused is not None:                     # D52: refused, kept: invalid, saying why
            return Plan(None, step.refused[1])
        if step.waits_for is not None:                   # opened once its input has run (D17)
            problems = self._reopen(step)
            if problems:
                return Plan(None, problems)
            if step.waits_for is not None:
                return Plan(None, (), (f"waits for {step.waits_for!r} to run: its columns aren't "
                                       f"known yet",))
        if step.expression is None:
            return Plan(schema_of(step.data.frame()))
        if step.provisional is not None:                 # bound before its input's columns were
            problems = self._reopen(step)                # known: opened again, now they may be
            if problems:
                return Plan(None, problems)
        e, problems = self._resolved(step)
        if problems:
            return Plan(None, problems)
        return plan(e, self._schemas(name), name)

    def _state(self, name: str) -> Status:
        step = self._step(name)
        if step.refused is not None:                     # D52: kept as written, invalid
            return Status(name, "invalid", problems=step.refused[1])
        if step.empty:
            return Status(name, "staged", "an empty step: give it an expression")
        if step.data is not None:
            if step.source is None:                      # D16: only literals or resources start a workflow
                return Status(name, "invalid", problems=(_in_memory(name),))
            return Status(name, "completed")
        # an input that can't run: this step can't either, and says which (cleanup.md X20)
        for r in self._reads(step):
            if self._state(r) == "invalid":
                return Status(name, "invalid", f"input {r!r} is invalid", problems=(Problem(
                    "RI1", f"reads {r!r}, which is invalid", f"see why: w[{r!r}].status"),))
        pl = self._planned(name)
        if step.waits_for is not None and not pl.problems:      # D17: staged until its input runs
            return Status(name, "staged", pl.warnings[0] if pl.warnings else None)
        if not pl.valid:
            return Status(name, "invalid", problems=pl.problems, warnings=pl.warnings)
        wanting = [p for r in _resources_read(step.expression) if (p := self._resource_problem(r))]
        if wanting:                                       # D26: refused, named, before anything runs
            return Status(name, "invalid", problems=tuple(wanting), warnings=pl.warnings)
        memory = [r for r in self._reads(step) if self._steps[r].data is not None
                  and not self._steps[r].empty and self._steps[r].source is None]
        if memory:
            return Status(name, "invalid", problems=(Problem(
                "RW1", f"reads {memory[0]!r}, which holds a table only in memory: a workflow starts "
                       f"only from literals or resources", "save the session: k.save(folder) writes it "
                                                           "to a file the step then reads"),),
                warnings=pl.warnings)
        key = self._run_key(name)
        if key is not None and key in self._refused:
            problems, warnings, _ = self._refused[key]
            return Status(name, "invalid", problems=problems, warnings=warnings)
        current = self._current(name) if key is not None else None
        if current is not None:
            # read off its cells (cleanup.md X10, Q3): a cell that failed, or is blocked
            # because an input cell failed, makes the step failed; the commonest reason said
            from collections import Counter
            states = list(current.output.states.values())
            failed = [s for s in states if s.state == "failed"]
            blocked = [s for s in states if s.state == "blocked"]
            cells = len(current.output) * len(current.output.names)
            of = f"of {cells} cell{'s' if cells != 1 else ''}"
            reason, caught = None, None
            e = self._expression(name)
            catches = e is not None and any(m.word == "on_failure" and m.arg("catch") is True
                                            for m in e.of_class("run"))
            if failed and catches:                      # D72: its own calls' errors caught, kept
                why, _ = Counter(s.reason for s in failed).most_common(1)[0]
                caught = f"{len(failed)} {of} failed (caught): {why}"
                failed = []
            if failed:                                  # the cells' errors, summarised (the app's M12)
                why, _ = Counter(s.reason for s in failed).most_common(1)[0]
                reason = f"{len(failed)} {of} failed: {why}"
                if blocked:
                    reason += f"; {len(blocked)} blocked"
            elif blocked:
                why, _ = Counter(s.reason for s in blocked).most_common(1)[0]
                reason = f"{len(blocked)} {of} blocked: {why}"
            warnings = tuple(current.warnings) + ((caught,) if caught else ())
            return Status(name, "failed" if reason else "completed", reason,
                             warnings=warnings, problems=current.problems)
        latest = self._latest(self._steps[name].identity)
        if latest is None:
            return Status(name, "staged", warnings=pl.warnings)
        return Status(name, "stale", self._why_stale(name, latest), warnings=pl.warnings)

    # ── running ─────────────────────────────────────────────────────────────
    def _clear(self, name: str, record: bool = True) -> None:
        """Every output kept for step *name*, and any refusal kept from running
        it, dropped (step.md): nothing runs; the step is staged again and its
        readers stale. A data step's values are its recipe: there is nothing
        to clear."""
        step = self._step(name)
        if step.data is not None and not step.empty:
            raise ValueError(f"{name!r} is a data step: its values are its recipe, there is nothing "
                             f"to clear; assign new data instead, w[{name!r}] = …")
        before = self._sheet(name)
        shown = self._current(name) if step.expression is not None else None
        self._hidden.setdefault(step.identity, set()).update(
            {r.serial for r in self.store.all() if r.identity == step.identity}
            | ({shown.serial} if shown is not None else set()))   # hidden, not dropped (D44)
        self._refused = {k: v for k, v in self._refused.items() if v[2] != name}
        self._memo.pop(step.identity, None)             # cleared: the tool is called again (D58)
        self._changed(name)
        if record:
            self._sheet_changed(name, "clear", before)
            self.workflow._record("clear", name, f"w[{name!r}].clear()")

    def restart(self) -> None:
        """The kernel started again (owner, 2026-12-22: "flushing the pipe and
        everything is staged… restarting the kernel with all of the current
        expressions and meta data"): every output, the memory of each call,
        the live resources (built again when next used) and the steps' undo
        dropped; the steps, their expressions, data, sections, notes and
        resource settings kept; every computed step staged. Not undone (D76).
        In a folder, its outputs leave the folder too. A run going is
        cancelled first, and every job waiting."""
        self._jobs.cancel(None)
        with self._one_run(), self._writes_held():
            self._restart()

    def _restart(self) -> None:
        for identity in {r.identity for r in self.store.all()}:
            self.store.drop(identity)
        self._memo, self._hidden, self._chains = {}, {}, {}
        self._redo_actions = []
        self._refused, self._plans, self._hashes = {}, {}, {}
        self._live, self._failed = {}, {}
        self.workflow._record("restart", "", "k.restart()")
        self._changed()

    def _run_section(self, name: str) -> dict[str, Status]:
        """Section *name*'s steps, in order, and only them (the app's C54):
        an input outside it is read as it is, a stale one said; one that
        never ran stops its reader, named (owner, 2026-12-01, D7)."""
        members = self.workflow._ordered_sections()[name]
        with self._one_run(), self._writes_held():
            return self._run_members(members)

    def _run_members(self, members: list[str]) -> dict[str, Status]:
        self._as_read = True                             # every input read as it is, its version kept
        try:
            out = {}
            for m in members:
                if self._cancelled():
                    break
                out[m] = self._run(m, only=frozenset(members))
            return {m: out[m] if m in out else self._state(m) for m in members}
        finally:
            self._as_read = False

    def _run(self, name: str, *, on_event: Callable[[Event], None] | None = None,
            cancel: Cancel | None = None, only: frozenset | None = None,
            fresh: str | None = None) -> Status:
        """Make *name* current: first whatever it reads that isn't, then it,
        unless the store already holds its output (model.md §8.1)."""
        step = self._step(name)
        if step.data is not None or self._cancelled():   # cancelled: no more steps started
            return self._state(name)
        said: list[str] = []
        for upstream in self._reads(step):
            if only is not None and upstream not in only:      # outside the section: as it is (D7)
                as_read, self._as_read = getattr(self, "_as_read", False), False
                try:
                    up_state = self._state(upstream)               # judged strictly: is it stale?
                finally:
                    self._as_read = as_read
                if self._table(upstream) is None:
                    return Status(name, "staged", f"its input {upstream!r} never ran: run it, or "
                                                     f"the section that holds it")
                if up_state == "stale":
                    said.append(f"{name!r} read {upstream!r}, which is stale")
                continue
            if self._state(upstream) in ("stale", "staged"):
                up = self._run(upstream, only=only)
                if up not in ("completed", "failed"):
                    return Status(name, "stale", f"its input {upstream!r} is {up}")
        again = dict(reuse=False, record=False) if fresh == name else {}   # a refresh: called again
        if said:
            st = self._run_once(name, on_event=on_event, cancel=cancel, **again)
            return Status(name, st, st.why, st.problems, tuple(st.warnings) + tuple(said))
        return self._run_once(name, on_event=on_event, cancel=cancel, **again)

    def _has_failed(self, name: str) -> bool:
        """Its sheet holds a failed cell, caught or not, or a blocked one
        (plan.md piece 10): what ``run(only="failed")`` calls again."""
        step = self._steps[name]
        if step.expression is None:
            return False
        shown = self._current(name) or self._latest(step.identity)
        return shown is not None and shown.output is not None and any(
            s.state in ("failed", "blocked") for s in shown.output.states.values())

    def _run_failed(self, name: str) -> Status:
        """``run(only="failed")`` (plan.md piece 10; owner, 2026-12-22): its
        failed cells, caught ones too, and blocked ones called again, every
        other cell kept (the memo, D58). A step without one is left as it
        is; a stale one runs first what it reads. Its readers turn stale,
        as any change makes them; one change, undone as a run."""
        if not self._has_failed(name):
            return self._state(name)
        if self._state(name) in ("stale", "staged"):
            return self._run(name)
        return self._run_once(name, reuse=False, again=True)

    def _run_once(self, name: str, *, on_event: Callable[[Event], None] | None = None,
                  cancel: Cancel | None = None, reuse: bool = True,
                  record: bool = True, again: bool = False) -> Status:
        """Run *name* itself, its inputs as they are now; *again*: though its
        output is current (its failed cells, plan.md piece 10)."""
        step = self._step(name)
        st = self._state(name)
        if again:
            pass
        elif getattr(self, "_as_read", False) and st == "stale":
            key = self._run_key(name)                      # as read: done already under this key?
            if key is not None and self._current(name) is not None:
                return st
        elif st != "stale" and st != "staged":
            return st
        if reuse:                                          # a run undone or cleared for this very
            key = self._run_key(name)                      # work: shown again, not run again
            hidden = self._hidden.get(step.identity, set())
            found = [r for r in self.store.all() if r.run_key == key and r.serial in hidden
                     and not r.cancelled] if key is not None and hidden else []
            if found:
                before = self._sheet(name)
                hidden.discard(found[-1].serial)
                self._changed(name)
                self._sheet_changed(name, "run", before)
                return self._state(name)
        e, _ = self._resolved(step)
        inputs = {s: self._table(s) for s in self._reads(step)}
        # every earlier table, so a row condition can trace lineage through steps it
        # doesn't read (not in the run key: what it reads is)
        context = {s: self._table(s) for s in self._earlier(name)
                   if s not in inputs and not self._steps[s].empty and self._table(s) is not None}
        inputs = {**context, **inputs}
        previous = self._latest(step.identity)
        live = {}
        for r in _resources_read(e):                      # built now, on first use (D6, G5)
            try:
                live[r] = self.resource(r)
            except (KeyError, RuntimeError) as why:
                return Status(name, "invalid", problems=(Problem(
                    "RN3", f"res[{r!r}] couldn't be built: {why}",
                    "check its settings: w.define(…)"),))
        import time
        started = time.time()
        what = self._memo_spec(e)                         # D58: reused only for the same work
        kept = self._memo.get(step.identity)
        identity = step.identity                          # what it ran on, as it was when it started:
        run_key, spec_id = self._run_key(name), self._spec_id(name)     # an edit while it runs
        versions, code = self._input_versions(name), tool_code(e.tool)  # leaves it stale (RN4)
        cancel = cancel or self._running
        on_event = on_event or self._jobs.listening(identity)
        with self._let_go():                              # edits and reads go on meanwhile
            result = run(e, inputs, name, resources={**self.resources, **live}, on_event=on_event,
                         cancel=cancel, table_id=step.table_id,
                         previous=previous.output if previous is not None else None,
                         memo=kept[1] if kept is not None and kept[0] == what else None)
        now = {s.identity: n for n, s in self._steps.items()}
        if identity not in now:                           # removed while it ran: nothing lands
            return Status(name, "staged", "removed while it ran")
        started_as = name
        name, step = now[identity], self._steps[now[identity]]       # renamed meanwhile: its name now
        output, memo = result.output, result.memo
        if self.folder is not None and output is not None:  # big cells to disk, a handle kept (D74)
            from .run import _Outcome
            from .stored import spill
            from .cell_types import summary_of
            output, made = spill(output, self.inline, lambda v: summary_of(v, self.cell_types), self.folder)
            if made:                                     # the memo keeps the handles, not the values
                memo = {k: (_Outcome(made[id(o.value)], o.state) if id(o.value) in made else o)
                        for k, o in memo.items()}
        self._memo[step.identity] = (what, memo)
        if result.output is None:
            if run_key is not None:
                self._refused[run_key] = (tuple(result.problems), tuple(result.warnings), name)
            st = Status(name, "invalid", problems=result.problems, warnings=result.warnings)
            self._jobs.landed(identity)
            return st
        before = self._sheet(name)
        landed = self._put(Record(run_key, step.identity, spec_id, code, versions, output,
                              result.warnings, result.problems, result.cancelled,
                              self.workflow.version, at=started, took=time.time() - started,
                              calls=result.calls))
        if name != started_as and versions is not None:  # renamed while it ran: filed as a rename
            again = self._input_versions(name)           # files a current output (D46), if what it
            if again is not None and [v for _, v in again] == [v for _, v in versions]:  # read is
                self._renamed(started_as, name, {identity: landed})                       # unchanged
        self._changed(name)
        if record:
            self._sheet_changed(name, "run", before)
        self._jobs.landed(identity)
        if result.cancelled:
            return Status(name, "stale", cancelled_why(self._latest(step.identity)), warnings=result.warnings)
        return self._state(name)

    def _name_of(self, identity: str) -> str | None:
        """The name of the step whose identity is *identity* now (None: gone)."""
        for n, st in self._steps.items():
            if st.identity == identity:
                return n
        return None

    def _cancelled(self) -> bool:
        """The run going on this thread was cancelled: start no more steps."""
        return self._running is not None and self._run_by == threading.get_ident() \
            and self._running.cancelled

    def _memo_spec(self, e: Any) -> tuple:
        """What a step's memo is for (D58): its tool's code, its modifiers,
        its arguments that aren't picks, the settings of the resources it
        reads, and the contents of the files it reads. Any of them changed,
        the memo starts fresh; so does a clear or a refresh (a world the
        kernel can't see, a database or an API, is refreshed by hand). Where a pick points
        isn't part of it: each call's own key holds the values it read, so a
        pick rewritten to follow its cell (D51) reuses what it already has."""
        from .text import _modifier_text
        settings = tuple((r, repr(self.workflow.spec(r))) for r in sorted(_resources_read(e)))
        settings += tuple(_files_read(e, self._hashes))   # a file read: its contents (D22)
        fixed = tuple((k, repr(v)) for k, v in e.bindings if not isinstance(v, Pick))
        # its code, and the function itself: two closures share their source (the memo
        # lives in this kernel only, so the function's identity is safe to hold)
        return ((tool_code(e.tool), id(e.tool.fn)), tuple(_modifier_text(m) for m in e.modifiers),
                fixed, settings)

    # ── saving ──────────────────────────────────────────────────────────────
    def save(self, path: Any) -> list[dict]:
        """This kernel into a folder (saving.py); the report of what couldn't
        be kept exactly. Runs nothing."""
        from .saving import save
        return save(self, path)

    @classmethod
    def load(cls, path: Any, tools: Iterable[Tool | Callable] = (),
             resources: Iterable[type] = (), loaded: Any = None,
             live: Mapping[str, Any] | None = None) -> "Kernel":
        """The kernel saved in *path*, its tools and resource types from the
        catalog given; runs nothing, imports nothing, unpickles nothing. A
        resource it can't rebuild leaves only its readers invalid (D26)."""
        from .saving import load
        return load(path, tools, live, resources, loaded)

    # ── inside ──────────────────────────────────────────────────────────────
    def _step(self, name: str) -> _Step:
        if name not in self._steps:
            raise KeyError(f"no step {name!r}: the steps are {', '.join(self._steps) or 'none'}")
        return self._steps[name]

    def _reopen(self, step: _Step) -> tuple[Problem, ...]:
        """A step bound by name before its input had run (owner, 2026-12-01):
        its shorthand opened again on the schemas there are now; once its
        inputs' columns are known it is exact, and a missing column (R5) or a
        clash (R6) is a problem on the step."""
        from .surface import open_
        opened = open_(step.provisional, self._schemas(step.name), step.name)
        if opened.expression is None:
            return () if opened.waits_for is not None else opened.problems
        step.waits_for = None
        if not opened.provisional:
            step.provisional = None
        if opened.expression != step.expression:
            step.expression, step.held = opened.expression, {}
            self._hold(step)
        step.said = opened.said
        return ()

    def _earlier(self, name: str) -> list[str]:
        names = list(self._steps)
        return names[:names.index(name)]

    def _reads(self, step: _Step) -> list[str]:
        """The steps an expression reads, in workflow order: its picks', and
        those its row conditions trace rows to (``row["s"]``)."""
        from .rows import Condition, steps_of
        if step.refused is not None:                     # D52: what it reads isn't known
            return []
        if step.expression is None and step.provisional is not None:     # waiting: what it was written on
            from .surface import _written_picks
            found = set(_written_picks(step.provisional))
            return [s for s in self._earlier(step.name) if s in found]
        found = {p.step for p in _picks(step.expression)}
        for p in _picks(step.expression):
            if isinstance(p.rows, Condition):
                found |= set(steps_of(p.rows))
        e = step.expression
        if e is not None and e.tool.core and e.tool.name == "take":     # copy: lineage made data
            lineage = e.binding("lineage")
            value = lineage.value if isinstance(lineage, Literal) else None
            found |= {value} if isinstance(value, str) else set(value or ())
        return [s for s in self._earlier(step.name) if s in found]

    def _schemas_before(self, name: str) -> dict[str, Schema]:
        """The schemas of the steps a new step *name* may read: every step
        before it (all of them, for a step not there yet)."""
        if name in self._steps:
            return self._schemas(name)
        return self._schemas_of(list(self._steps))

    def _schemas(self, name: str) -> dict[str, Schema]:
        """The schema of each earlier step that can be read: its data's, its
        current output's, or, not run yet, its plan's (model.md §8.1: an input
        is checked as what its expression will produce)."""
        return self._schemas_of(self._earlier(name))

    def _schemas_of(self, names: Iterable[str]) -> dict[str, Schema]:
        """Each step's schema: a table's (its data, or its current output),
        with the rows its lineage says it shares (R17, a); else its plan's."""
        from .run import schemas_of
        tables, planned_ = {}, {}
        for s in names:
            st = self._steps[s]
            if st.empty:
                continue                                   # nothing reads an empty step
            if st.data is not None:
                tables[s] = st.data
                continue
            current = self._current(s)
            if current is not None:
                tables[s] = current.output
            else:
                pl = self._planned(s)
                if pl.schema is not None:
                    planned_[s] = pl.schema
        from_tables = schemas_of(tables)
        return {s: from_tables[s] if s in from_tables else planned_[s]
                for s in names if s in from_tables or s in planned_}

    def _hold(self, step: _Step) -> None:
        """The expression's picks held by identity, in the tables there are now."""
        for where, pick in _pick_places(step.expression):
            table = self._table_of(pick.step, step.name)
            if table is not None:
                try:
                    step.held[where] = hold(pick, table)
                except (IndexError, KeyError):
                    pass                                    # refused when planned (C2)

    def _table_of(self, name: str, reader: str) -> Table | None:
        if name not in self._steps or name not in self._earlier(reader) or self._steps[name].empty:
            return None
        return self._table(name)

    def _resolved(self, step: _Step) -> tuple[Expression | None, tuple[Problem, ...]]:
        """The expression, each held pick found in its table as it is now."""
        e, problems, found = step.expression, [], {}
        for where, held in step.held.items():
            table = self._table_of(held.pick.step, step.name)
            if table is None:
                continue
            r = resolve(held, table)
            if r.problems:
                problems += r.problems
            else:
                found[where] = (r.pick, r.held)
        if problems:
            return None, tuple(problems)
        for where, (_, again) in found.items():
            step.held[where] = again
        # a pick not held yet (its step had no table when it was written): hold it now
        for where, pick in _pick_places(e):
            if where not in step.held:
                table = self._table_of(pick.step, step.name)
                if table is not None:
                    try:
                        step.held[where] = hold(pick, table)
                    except (IndexError, KeyError):
                        pass
        return _with_picks(e, {w: p for w, (p, _) in found.items()}), ()

    def _spec_id(self, name: str) -> str:
        step = self._step(name)
        if step.data is not None:
            # a data step's spec is its identity; its data is in the run key, as a
            # data version, so an edit says "input p's data changed"
            return _sha("data", step.table_id)
        held = sorted((w, h.row_ids, h.column_ids) for w, h in step.held.items())
        # the text with each held pick's rows by id, not number: a sort upstream
        # leaves the step's spec as it was
        spec_e = _with_picks(step.expression, {w: replace(h.pick, rows=None)
                                               for w, h in step.held.items()
                                               if h.row_ids is not None})
        upstream = [self._spec_id(s) for s in self._reads(step)]
        # the name too: a step's output column is named after it (two steps never share an output)
        return _sha("expression", name, to_text(spec_e), held, tool_code(step.expression.tool),
                    self._resource_keys(step), upstream)

    def _input_versions(self, name: str) -> tuple[tuple[str, str], ...] | None:
        step = self._step(name)
        # a file read: its contents' hash, an input like a step's data (owner, 2026-12-01, D22)
        out = ([(f"file:{f}", h) for f, h in _files_read(step.expression, self._hashes)]
               if step.expression else [])
        for s in self._reads(step):
            st = self._steps[s]
            if st.data is not None:
                out.append((s, data_version(st.data)))
                continue
            current = self._current(s)
            if current is None and getattr(self, "_as_read", False):
                latest = self._latest(st.identity)         # as it is, stale (D7): the version read
                if latest is not None:
                    out.append((s, data_version(latest.output)))
                    continue
            if current is None:
                return None                                 # an input isn't current
            out.append((s, data_version(current.output)))
        return tuple(out)

    def _run_key(self, name: str) -> str | None:
        versions = self._input_versions(name)
        return None if versions is None else _sha(self._spec_id(name), versions)

    def _renamed(self, old: str, new: str, records: dict[str, Record | None]) -> None:
        """Step *old* is now *new* (D46): what each step showed, current then
        (*records*, by identity), is filed again under its run key now, in
        order, a column named after the step renamed with it: the step and
        every step reading it, directly or not, stay completed (the app's
        A2); nothing runs."""
        if not any(records.values()):
            return
        for st in self._steps.values():                   # a key reads what a step holds: every
            if st.expression is not None and not st.held:  # step is held again (a rename cleared them)
                self._hold(st)
        for name, st in self._steps.items():
            record = records.get(st.identity)
            if record is None or st.expression is None:
                continue
            key = self._run_key(name)
            if key is None or key == record.run_key:
                continue
            out = record.output
            if old in out.names and new not in out.names:
                out = out.rename_column(old, new)
            self._put(replace(record, run_key=key, spec_id=self._spec_id(name),
                                   inputs=self._input_versions(name), output=out,
                                   version=self.workflow.version + 1,
                                   copy_of=record.copy_of or record.run_key))
            self._changed(name)

    def _current(self, name: str) -> Record | None:
        """The kept run for what the step is and reads now, unless it was
        undone or cleared (hidden): what the sheet shows, current."""
        step = self._steps[name]
        if step.expression is None:
            return None
        key = self._run_key(name)
        if key is None:
            return None
        found = self.store.get(key)
        hidden = self._hidden.get(step.identity)
        if found is None or not hidden or found.serial not in hidden:
            return found
        older = [r for r in self.store.all() if r.run_key == key and not r.cancelled
                 and r.serial not in hidden]
        return older[-1] if older else None

    def _latest(self, identity: str) -> Record | None:
        """A step's latest run it doesn't hide: what its sheet shows while stale."""
        found = self.store.latest(identity)
        hidden = self._hidden.get(identity)
        if found is None or not hidden or found.serial not in hidden:
            return found
        shown = [r for r in self.store.all() if r.identity == identity and r.serial not in hidden]
        return shown[-1] if shown else None

    def _put(self, record: Record) -> Record:
        self._serial += 1
        record = replace(record, serial=self._serial)
        self.store.put(record)
        self._keep_recent(record.identity)
        self._dirty()
        return record

    def _keep_recent(self, identity: str) -> None:
        """A step keeps its current run and its latest ``undo_limit`` runs;
        older ones drop out, oldest first (D74: "not keep every"; the
        data manager's ``depth``). Undo reaching further back runs again."""
        mine = sorted((r for r in self.store.all() if r.identity == identity), key=lambda r: r.serial)
        if len(mine) <= self.undo_limit + 1:
            return
        shown = {r.serial for r in (self.store.latest(identity),) if r is not None}
        name = next((n for n, s in self._steps.items() if s.identity == identity), None)
        if name is not None and self._steps[name].expression is not None:
            current = self._current(name)
            if current is not None:
                shown.add(current.serial)
        keep = {r.serial for r in mine[-(self.undo_limit + 1):]} | shown
        gone = {r.serial for r in mine if r.serial not in keep}
        if gone:
            self.store.forget(gone)
            hidden = self._hidden.get(identity)
            if hidden:
                hidden -= gone

    # ── undo and redo (D44, D56; direction.md piece 6) ──────────────────────
    _SHEET = ("expression", "provisional", "waits_for", "refused", "written", "said", "held", "data", "empty",
              "source", "table_id")

    def _sheet(self, name: str) -> tuple:
        """What a step's sheet rests on now: its fields, the runs it hides,
        and the last run kept by then (a later one is hidden on restoring)."""
        step = self._steps[name]
        fields = {f: getattr(step, f) for f in self._SHEET}
        fields["held"] = dict(step.held)
        return fields, frozenset(self._hidden.get(step.identity, ())), self._serial

    def _sheet_changed(self, name: str, kind: str, before: tuple) -> None:
        """A change to step *name*'s sheet: kept in its chain, with what its
        sheet rested on before and after; a new change ends any redo."""
        identity = self._steps[name].identity
        chain = self._chains.setdefault(identity, Chain())
        if chain.add((kind, before, self._sheet(name)), self.undo_limit, self._stamp()):
            self._forget_unreachable(identity)

    def _forget_unreachable(self, identity: str) -> None:
        """A step's hidden runs no change left in its chain can show again:
        deleted. What it shows now is never hidden, so never deleted."""
        hidden = self._hidden.get(identity)
        if not hidden:
            return
        sheets = [s for _, before, after in self._chains.get(identity, ()) for s in (before, after)]
        gone = {r.serial for r in self.store.all()
                if r.identity == identity and r.serial in hidden
                and not any(r.serial <= upto and r.serial not in was for _, was, upto in sheets)}
        if gone:
            self.store.forget(gone)
            hidden -= gone

    def _restore(self, name: str, sheet: tuple) -> None:
        fields, hidden, upto = sheet
        step = self._steps[name]
        for f, v in fields.items():
            setattr(step, f, dict(v) if f == "held" else v)
        later = {r.serial for r in self.store.all() if r.serial > upto}
        self._hidden[step.identity] = set(hidden) | later
        self.workflow._tell(name)

    def _stamp(self) -> int:
        """The action a change is part of: one per message, run or Python
        call (everything inside one ``_writes_held``); a new one ends what
        ``k.redo()`` could do again."""
        if self._held and getattr(self, "_action", None) is not None:
            return self._action
        self._stamps_made = getattr(self, "_stamps_made", 0) + 1
        self._redo_actions = []
        if self._held:
            self._action = self._stamps_made
        return self._stamps_made

    def _chains_now(self) -> list[tuple[str | None, Any]]:
        """Every undo chain of a step that exists, and the workflow's (None)."""
        here = {s.identity: n for n, s in self._steps.items()}
        return [(None, self.workflow._chain)] + [(here[i], c) for i, c in self._chains.items() if i in here]

    def undo(self) -> bool:
        """The last thing done, anywhere, taken back, as a spreadsheet's
        Ctrl-Z (owner, 2026-12-22): a cell typed, a run, a step added or
        renamed; everything one message or call did, together. Nothing,
        quietly, when there is none (D56). ``f.undo()`` and ``w.undo()``
        stay as they are (D57). Whether it did."""
        tops = [c.top() for _, c in self._chains_now()]
        latest = max((t for t in tops if t is not None), default=None)
        if latest is None:
            return False
        done: list = []
        with self._writes_held():
            self._action = -1                            # undoing records no new action
            for name, chain in sorted(self._chains_now(), key=lambda nc: nc[0] is None):
                while chain.top() == latest:            # the steps' first, then the workflow's
                    ok = self.workflow._undo_one() if name is None else self._undo(name)
                    if not ok:
                        break
                    done.append(name if name is None else self._steps[name].identity)
        if done:
            self._redo_actions = getattr(self, "_redo_actions", []) + [done]
        return bool(done)

    def redo(self) -> bool:
        """What ``k.undo()`` took back last, done again, until a new change;
        nothing, quietly, when there is none. Whether it did."""
        actions = getattr(self, "_redo_actions", [])
        if not actions:
            return False
        done = actions.pop()
        here = {s.identity: n for n, s in self._steps.items()}
        with self._writes_held():
            self._action = -1
            for target in reversed(done):
                if target is None:
                    self.workflow._redo_one()
                elif target in here:
                    self._redo(here[target])
        self._redo_actions = actions
        return True

    def _undo(self, name: str) -> bool:
        """Step *name*'s sheet as it was before its latest change not yet
        undone; nothing (quietly, D56) when there is none. Whether it did."""
        def back(change: tuple) -> bool:
            kind, before, _ = change
            self._restore(name, before)
            self.workflow._record("undo", name, f"w[{name!r}].undo()  # {kind}")
            return True
        return self._chains.setdefault(self._steps[name].identity, Chain()).undo(back)

    def _redo(self, name: str) -> bool:
        """The latest change undone, applied again; nothing (quietly) when
        there is none, or a new change came since."""
        def again(change: tuple) -> bool:
            kind, _, after = change
            self._restore(name, after)
            self.workflow._record("redo", name, f"w[{name!r}].redo()  # {kind}")
            return True
        return self._chains.setdefault(self._steps[name].identity, Chain()).redo(again)

    def _refresh(self, name: str) -> Status:
        """Clear, then run, the tool called again: one change (D44)."""
        before = self._sheet(name)
        self._clear(name, record=False)
        st = self._run(name, fresh=name)
        self._sheet_changed(name, "refresh", before)
        self.workflow._record("refresh", name, f"w[{name!r}].refresh()")
        return st

    def _why_stale(self, name: str, latest: Record) -> str:
        step = self._step(name)
        if latest.cancelled:
            return cancelled_why(latest)
        if tool_code(step.expression.tool) != latest.tool:
            return "its tool changed"
        if self._spec_id(name) != latest.spec_id:
            reads = self._reads(step)
            changed = [s for s in reads if self._steps[s].expression is not None
                       and self._state(s) != "completed"]
            return "the step changed" if not changed else f"input {changed[0]!r} changed"
        now = dict(self._input_versions(name) or ())
        was = dict(latest.inputs)
        for key in now:
            if key.startswith("file:") and now[key] != was.get(key):
                return f"the file {key[5:]!r} changed"
        for s in self._reads(step):
            if s not in now:
                return f"input {s!r} isn't current"
            if now.get(s) != was.get(s):
                return f"input {s!r}'s data changed"
        return "its inputs changed"


# ── picks inside an expression ──────────────────────────────────────────────

def cancelled_why(record: Record | None) -> str:
    """Why a cancelled run's step is stale (owner, 2026-12-23: the cells
    done are kept): how many cells it didn't reach."""
    if record is None or record.output is None:
        return "the last run was cancelled"
    left = sum(1 for s in record.output.states.values() if s.state == "pending")
    cells = len(record.output) * len(record.output.names)
    return (f"the last run was cancelled, {left} of {cells} cells not reached: run it again "
            f"for those, the rest kept")


def _pick_places(e: Expression | None) -> list[tuple[tuple, Pick]]:
    """Each pick in *e*, with where it is: a binding, or a modifier's argument
    (or a scope's ``by``)."""
    if e is None:
        return []
    out = [(("binding", n), s) for n, s in e.bindings if isinstance(s, Pick)]
    for n, s in e.bindings:                     # a list of picks: append's tables=[…]
        if isinstance(s, Literal) and isinstance(s.value, (list, tuple)):
            out += [(("binding", n, i), v) for i, v in enumerate(s.value) if isinstance(v, Pick)]
    for i, m in enumerate(e.modifiers):
        for k, v in m.args:
            if isinstance(v, Pick):
                out.append((("modifier", i, k), v))
            elif isinstance(v, Group):
                out.append((("modifier", i, k, "by"), v.by))
    return out


def _picks(e: Expression | None) -> list[Pick]:
    return [p for _, p in _pick_places(e)]


def _with_picks(e: Expression, picks: Mapping[tuple, Pick]) -> Expression:
    """*e* with the picks at those places replaced."""
    if not picks:
        return e
    def rebound(n: str, s: Any) -> Any:
        if isinstance(s, Literal) and isinstance(s.value, (list, tuple)):
            items = [picks.get(("binding", n, i), v) for i, v in enumerate(s.value)]
            return Literal(type(s.value)(items))
        return picks.get(("binding", n), s)
    bindings = tuple((n, rebound(n, s)) for n, s in e.bindings)
    modifiers = []
    for i, m in enumerate(e.modifiers):
        args = []
        for k, v in m.args:
            if ("modifier", i, k) in picks:
                v = picks[("modifier", i, k)]
            elif ("modifier", i, k, "by") in picks:
                v = Group(picks[("modifier", i, k, "by")])
            args.append((k, v))
        modifiers.append(Modifier(m.cls, m.word, tuple(args)))
    return Expression(e.tool, tuple(modifiers), bindings)


def _files_read(e: Expression, hashes: dict | None = None) -> tuple:
    """The files ``core.load_table`` reads, each with its contents' hash: an
    input version in the run key, so a file whose contents change makes its
    step stale, and the spec stays as written (owner, 2026-12-01, D22)."""
    import glob
    if not (e.tool.core and e.tool.name == "load_table"):
        return ()
    path = e.binding("path")
    path = path.value if isinstance(path, Literal) else None
    if not isinstance(path, str):
        return ()
    import os
    out = []
    for f in sorted(glob.glob(path)) or [path]:
        try:
            st = os.stat(f)
        except OSError:
            out.append((f, "missing"))
            continue
        seen = (f, st.st_size, st.st_mtime_ns)            # hashed again only when touched
        if hashes is None or seen not in hashes:
            h = hashlib.sha256()
            with open(f, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            if hashes is None:
                out.append((f, h.hexdigest()))
                continue
            hashes[seen] = h.hexdigest()
        out.append((f, hashes[seen]))
    return tuple(out)


def _in_memory(name: str) -> Problem:
    return Problem("RW1", f"{name!r} holds a table only in memory: a workflow starts only from "
                          f"literals or resources",
                   "save the session: k.save(folder) writes it to a file the step then reads")


def _without_decorators(source: str) -> str:
    """A function's source without its decorators: changing ``ui=`` or a
    panel (extras, never hashed) doesn't make its steps stale."""
    import ast
    import textwrap
    try:
        tree = ast.parse(textwrap.dedent(source))
    except SyntaxError:
        return source
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            node.decorator_list = []
    return ast.unparse(tree)


def _resources_read(e: Any) -> list[str]:
    """The resources an expression reads, by name."""
    from .components import Resource
    if e is None:
        return []
    named = {s.name for _, s in e.bindings if isinstance(s, Resource)}
    if e.tool.resource is not None:                       # a resource's method runs on it (M3)
        named.add(e.tool.resource)
    return sorted(named)
