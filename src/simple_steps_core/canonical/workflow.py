"""The workflow: the recipe (owner, 2026-12-01, D28). The named steps in
order, each a canonical expression or data (D0), what was written for each,
and (later) sections and resource specs. Assigning a step stages it
(D10): ``w["f"] = …``. A kernel runs a workflow (``Kernel(w)``) and keeps
the outputs; several kernels may run one workflow, each told of every
change. Nothing here runs a tool or reads an output."""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Iterable

from .components import Expression, Literal, Pick, Tool, core, mod
from .conditions import Problem
from .ledger import Chain
from .step import Step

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
    written: str | None = None                 # what was written for it last: its text, or a
                                               # shorthand printed; an undo puts it back with the rest
    refused: tuple | None = None               # D52: (what was written, its problems): kept,
                                               # invalid, as a spreadsheet keeps #NAME?
    source: str | None = None                  # a data step's values: "inline" (its text), a
                                               # file it was saved to, or None (only in memory: D16)
    notes: str = ""                            # the owner's markdown; never part of a run key
    identity: str = ""                         # the step itself (D44): given once, never reused;
                                               # its name is a label. Its log and runs are filed by it



def _locked(method: Callable) -> Callable:
    """A change to the workflow made under its kernel's lock (phase 7): a
    run in the background lands between changes, never inside one."""
    import functools

    @functools.wraps(method)
    def inner(self: "Workflow", *args: Any, **kwargs: Any) -> Any:
        with self._lock_now():
            return method(self, *args, **kwargs)
    return inner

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
        self._next_identity = 0
        self._notes = ""
        # w.undo() (D44, D57): the workflow's own actions, each with how to undo and redo it
        self._chain = Chain()                      # (kind, label, back, again) per action
        self._replaying = False
        self._kernels: list[Any] = []              # the kernels running it, told of each change
        self._own: Any = None                      # its own kernel, built on first use (D31)
        self._viewer: Any = None                   # plans from the types alone: the staged state (D34)
        self.version = 0                           # one per change, each logged (D35)
        self._log: list[LogEntry] = []
        self._by = "python"                        # who makes changes now (D36)
        self._sections: dict[str, list[str]] = {}  # each section's steps (sections.md)

    @property
    def steps(self) -> tuple[str, ...]:
        return tuple(self._steps)

    def __getitem__(self, name: str) -> Step:
        """``w["d"]``: a step handle (owner, 2026-12-01, D31, D32): run it,
        read its state, table and text; and a pick of it, as ``wf["d"]`` is,
        within this workflow only."""
        if not isinstance(name, str):
            raise TypeError(f'w[…] takes a step\'s name as text: w["p"], not {name!r}')
        return Step(name, of=self)

    def _lock_now(self) -> Any:
        """Its kernel's lock, or nothing to hold while it has no kernel."""
        import contextlib
        k = self._own if self._own is not None else (self._kernels[0] if self._kernels else None)
        return k._lock if k is not None else contextlib.nullcontext()

    @property
    def kernel(self) -> Any:
        """The workflow's own kernel, built on first use (D31): what
        ``w["d"].run()`` runs on. A server runs others: ``Kernel(w)``."""
        if self._own is None:
            from .kernel import Kernel
            self._own = Kernel(self)
        return self._own

    # ── resources (owner, 2026-12-01: D6, D30; the app's M4) ───────────────
    @_locked
    def define(self, name: str, rtype: Any = None, **settings: Any) -> None:
        """A resource by its settings: ``w.define("db", ClinicalDB,
        url="…", api_key=env("DB_KEY"))``, read in a step as ``res["db"]``.
        Its settings are checked against the type's; the live object is
        built by a kernel when a step first needs it."""
        was = ({**self._specs}, {k: dict(v) for k, v in self._changes.items()})
        self._define(name, rtype, **settings)
        now = ({**self._specs}, {k: dict(v) for k, v in self._changes.items()})
        self._did("define", name, lambda: self._back(lambda: self._resources_as(*was)),
                  lambda: self._back(lambda: self._resources_as(*now)))

    def _resources_as(self, specs: dict, changes: dict) -> None:
        self._specs, self._changes = dict(specs), {k: dict(v) for k, v in changes.items()}
        if self.steps:
            self._tell(self.steps[0])
        for k in self._kernels:
            k._live.clear()

    def _define(self, name: str, rtype: Any = None, **settings: Any) -> None:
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

    # ── editing (the app's M7; owner, 2026-12-01: methods of the workflow) ──
    @_locked
    def insert(self, index: int, name: str, value: Any) -> None:
        """A new step *name* at position *index* (negative from the end),
        never before a step it reads."""
        if name in self._steps:
            raise ValueError(f"{name!r} already exists: assign to replace it, or move it")
        position = index if index >= 0 else len(self._steps) + 1 + index
        if not 0 <= position <= len(self._steps):
            raise IndexError(f"no position {index}: the workflow has {len(self._steps)} steps")
        parsed = value
        if isinstance(value, str):
            from .surface import read
            from .text import NotPython, TextError
            try:
                parsed = read(value, {**self.tools, **self.resource_tools()})
            except NotPython:
                raise
            except TextError:                    # refused: kept, invalid, reading nothing known (D52)
                parsed = None
        before = set(list(self._steps)[:position])
        later = [s for s in _steps_read(parsed) if s in self._steps and s not in before]
        if later:
            raise ValueError(f"cannot insert {name!r} at position {index}: it reads {later[0]!r}, "
                             f"which would come after it")
        shape = self._structure()
        self._kind = "insert"
        try:
            self[name] = value
        finally:
            del self._kind
        names = [n for n in self._steps if n != name]
        names.insert(position, name)
        self._steps = {n: self._steps[n] for n in names}
        self._join_if_inside(name)
        self._tell(names[0])
        self._did_structure("insert", name, shape)

    @_locked
    def move(self, name: str, index: int) -> None:
        """Step *name* to position *index*, never before a step it reads,
        never after one that reads it."""
        self._step(name)
        shape = self._structure()
        names = list(self._steps)
        if not -len(names) <= index < len(names):
            raise IndexError(f"no position {index}: the workflow has {len(names)} steps")
        was = names.index(name)
        names.remove(name)
        names.insert(index % (len(names) + 1), name)
        at = {n: i for i, n in enumerate(names)}
        for n in names:
            for r in _steps_read(self._steps[n]):
                if r in at and at[r] > at[n]:
                    raise ValueError(f"cannot move {name!r} to position {index}: {n!r} reads {r!r}, "
                                     f"which would come after it")
        self._steps = {n: self._steps[n] for n in names}
        if names.index(name) != was:                  # the same place keeps it (owner, 2026-11-30)
            self._leave_section(name)
            self._join_if_inside(name)
        self._tell(names[0])
        self._record("move", name, f"w.move({name!r}, {index})")
        self._did_structure("move", name, shape)

    @_locked
    def remove(self, name: str, *, force: bool = False) -> None:
        """Step *name* removed; refused while other steps read it, naming
        them. ``force=True`` removes it anyway: each reader is then invalid,
        naming it."""
        self._step(name)
        readers = [n for n, st in self._steps.items() if n != name and name in _steps_read(st)]
        if readers and not force:
            raise ValueError(f"cannot remove {name!r}: {', '.join(map(repr, readers))} "
                             f"read{'s' if len(readers) == 1 else ''} it. Remove or rename "
                             f"{'it' if len(readers) == 1 else 'them'} first, or force=True")
        shape = self._structure()
        first = next(iter(self._steps))
        identity = self._steps[name].identity       # its log and runs stay filed under it
        del self._steps[name]
        said = self._leave_section(name)
        if self._steps:
            self._tell(first)
        for k in self._kernels:
            k._plans = {}
        self._record("remove", name, f"w.remove({name!r}{', force=True' if force else ''})", said,
                     identity=identity)
        self._did_structure("remove", name, shape)

    def __delitem__(self, name: str) -> None:
        self.remove(name)

    @_locked
    def rename(self, old: str, new: str) -> None:
        """Step *old* is now *new*: every pick that reads it is rewritten
        (``wf["old"]["old"]``, its column named after it, becomes
        ``wf["new"]["new"]``). Its output column is named after it, so it
        runs again."""
        step = self._step(old)
        if not (isinstance(new, str) and new.isidentifier()):
            raise ValueError(f"a step's name is a Python name, not {new!r}")
        if new in self._steps:
            raise ValueError(f"{new!r} already exists")
        # what every step shows, current: kept through (D46; its readers too, the app's A2)
        kept = [(k, {st.identity: k._current(n) for n, st in self._steps.items()})
                for k in self._kernels]
        for st in self._steps.values():
            if st.expression is not None:
                st.expression = _renamed(st.expression, old, new)
            if st.provisional is not None:
                st.provisional = _renamed(st.provisional, old, new)
            if st.waits_for == old:
                st.waits_for = new
            st.written = _renamed_text(st.written, old, new)     # what the user reads says it too (A2)
            if st.refused is not None:
                st.refused = (_renamed_text(st.refused[0], old, new), st.refused[1])
            st.held = {}                             # held again in its tables, by the kernel
        step.name = new
        self._steps = {(new if n == old else n): st for n, st in self._steps.items()}
        self._sections = {s: [new if m == old else m for m in ms] for s, ms in self._sections.items()}
        self._tell(next(iter(self._steps)))
        for k, record in kept:
            k._renamed(old, new, record)
        self._record("rename", new, f"w.rename({old!r}, {new!r})")
        self._did("rename", new, lambda: self._back(lambda: self.rename(new, old)),
                  lambda: self._back(lambda: self.rename(old, new)))

    # ── sections (sections.md; the app's M6) ────────────────────────────────
    @property
    def sections(self) -> dict[str, Any]:
        """Each section (view.Section: ``.steps``, ``.status``, ``.run()``), in
        the order they start."""
        from .view import Section
        return {name: Section(self, name) for name in self._ordered_sections()}

    def _ordered_sections(self) -> dict[str, list[str]]:
        """Each section's steps, in order; the sections in the order they start."""
        at = {n: i for i, n in enumerate(self._steps)}
        ordered = {s: sorted(ms, key=at.__getitem__) for s, ms in self._sections.items() if ms}
        return dict(sorted(ordered.items(), key=lambda kv: at[kv[1][0]]))

    @_locked
    def section(self, name: str, *, first: str, last: str) -> None:
        """Steps *first* to *last* as one section, *name* (a name again
        replaces it); a step is in one section only."""
        names = list(self._steps)
        for s in (first, last):
            self._step(s)
        i, j = names.index(first), names.index(last)
        if i > j:
            raise ValueError(f"section {name!r}: {first!r} comes after {last!r} (first after last)")
        members = names[i:j + 1]
        for m in members:
            other = self.section_of(m)
            if other is not None and other != name:
                raise ValueError(f"{m!r} is already in section {other!r}; a step is in one section")
        shape = self._structure()
        self._sections[name] = members
        self._record("section", name, f"w.section({name!r}, first={first!r}, last={last!r})")
        self._did_structure("section", name, shape)

    @_locked
    def unsection(self, name: str) -> None:
        """Section *name* removed; its steps stay."""
        if name not in self._sections:
            raise KeyError(f"no section {name!r}: the sections are {', '.join(self._sections) or 'none'}")
        shape = self._structure()
        del self._sections[name]
        self._record("unsection", name, f"w.unsection({name!r})")
        self._did_structure("unsection", name, shape)

    @_locked
    def rename_section(self, old: str, new: str) -> None:
        if old not in self._sections:
            raise KeyError(f"no section {old!r}")
        if new in self._sections:
            raise ValueError(f"section {new!r} already exists")
        shape = self._structure()
        self._sections = {(new if s == old else s): ms for s, ms in self._sections.items()}
        self._record("rename_section", new, f"w.rename_section({old!r}, {new!r})")
        self._did_structure("rename_section", new, shape)

    def section_of(self, step: str) -> str | None:
        return next((s for s, ms in self._sections.items() if step in ms), None)

    def _leave_section(self, step: str) -> tuple[str, ...]:
        s = self.section_of(step)
        if s is None:
            return ()
        self._sections[s] = [m for m in self._sections[s] if m != step]
        if not self._sections[s]:                    # its last step: the section goes, said
            del self._sections[s]
            return (f"section {s!r} removed with its last step, {step!r}",)
        return ()

    def _join_if_inside(self, step: str) -> None:
        names = list(self._steps)
        i = names.index(step)
        if 0 < i < len(names) - 1:
            before, after = self.section_of(names[i - 1]), self.section_of(names[i + 1])
            if before is not None and before == after:
                self._sections[before].append(step)

    def clear(self) -> Any:
        """Every computed step cleared, as each one's ``clear``: its outputs
        hidden (each step's undo shows them again), staged; data steps as
        they are (D76). What each step is after (view.Ran)."""
        from .step import Status
        from .view import Ran
        with self.kernel._writes_held():
            for name, st in self._steps.items():
                if st.expression is not None:
                    self.kernel._clear(name)
        reader = self._reader()
        return Ran(tuple(Status.of(reader, n) for n in self.steps))

    def run(self, only: str | None = None, *, wait: bool = True) -> Any:
        """Every step, in order, on the workflow's own kernel; carries on past
        a failure (D50): a step reading a failed one runs on the cells that
        worked, one reading an invalid one can't run. What came of each,
        and why for each that didn't complete (view.Ran). ``only="failed"``:
        each step with a failed, caught or blocked cell, in order, those
        cells called again (plan.md piece 10); every other step as it is.
        ``wait=False``: in the background (phase 7), a job at once
        (``.wait()``, ``.cancel()``, ``.progress``), its events to
        ``k.subscribe``'s listeners."""
        from .step import Status
        from .view import Ran
        if only not in (None, "failed"):
            raise ValueError(f'run(only=…) takes "failed", not {only!r}')
        if not wait:
            return self.kernel._jobs.submit(lambda: self.run(only), None)
        go = self.kernel._run if only is None else self.kernel._run_failed
        with self.kernel._one_run(), self.kernel._writes_held():     # the whole run, one write (D74)
            for name in self.steps:
                if self.kernel._cancelled():             # cancelled: no more steps started
                    break
                go(name)
        reader = self._reader()
        return Ran(tuple(Status.of(reader, n) for n in self.steps))

    def at(self, position: int) -> Step:
        """The step at *position* in the workflow's order: ``w.at(0)``."""
        names = self.steps
        if not isinstance(position, int) or not -len(names) <= position < len(names):
            raise IndexError(f"no step at {position!r}: the workflow has {len(names)} "
                             f"step{'s' if len(names) != 1 else ''}, {', '.join(names) or 'none'}")
        return self[names[position]]

    @property
    def history(self) -> Any:
        """What happened to the workflow, in order (a DataFrame): every change
        (to a step, or to the workflow itself) and every run, each with the
        step's name now (its identity's), what was written, what was said,
        who, when; a run, its key and whether a step shows it now."""
        from .ledger import workflow_history
        return workflow_history(self)

    @property
    def notes(self) -> str:
        """The workflow's own markdown: saved with it; setting it is a change."""
        return self._notes

    @notes.setter
    def notes(self, text: str) -> None:
        if not isinstance(text, str):
            raise TypeError(f"a workflow's notes are text (markdown), not {type(text).__name__}")
        was, self._notes = self._notes, text
        self._record("notes", "", f"w.notes = {text!r}")
        self._did("notes", "", lambda: self._back(lambda: setattr(self, "_notes", was)),
                  lambda: self._back(lambda: setattr(self, "_notes", text)))

    def check_proposal(self, steps: Any = (), remove: Any = ()) -> Any:
        """What a proposal would give, nothing kept (owner, 2026-12-22: the
        agent's need): *steps*, each a name and its text (a dict, or pairs),
        and the steps to *remove*. A step that exists changes in place; a
        new one goes after the step listed before it, or at the end. Each is
        read in that final order, so it may read the proposal's own earlier
        steps. ``.order``, ``.steps`` (each a ``Check``, by name),
        ``.problems`` (what's wrong with the proposal as a whole: a name
        twice, a removal of no step, a step still reading a removed one),
        ``.ok``. Nothing is recorded, nothing runs."""
        from .step import Status
        from .text import NotPython
        from .view import Check, ProposalCheck
        pairs = [(str(n), t) for n, t in (steps.items() if isinstance(steps, Mapping) else steps)]
        remove = [str(r) for r in remove]
        problems: list = []
        seen: set = set()
        for n, _ in pairs:
            if n in seen:
                problems.append(Problem("CP1", f"the proposal lists {n!r} twice", "list each step once"))
            elif not n.isidentifier():
                problems.append(Problem("CP2", f"{n!r} isn't a step name: a Python name",
                                        "letters, digits and _, not starting with a digit"))
            elif n in remove:
                problems.append(Problem("CP3", f"the proposal both changes and removes {n!r}",
                                        "change it or remove it"))
            seen.add(n)
        for r in remove:
            if r not in self._steps:
                problems.append(Problem("CP4", f"there's no step {r!r} to remove",
                                        f"the steps are {', '.join(self._steps) or 'none'}"))
        if problems:
            return ProposalCheck(tuple(self._steps), {}, tuple(problems))
        order = [n for n in self._steps if n not in remove]          # the app's _final_order
        anchor = order[-1] if order else None
        for n, _ in pairs:
            if n not in order:
                order.insert(order.index(anchor) + 1 if anchor in order else len(order), n)
            anchor = n
        text = dict(pairs)
        checks: dict = {}
        with self._trial():
            for r in remove:
                self.remove(r, force=True)
            for n in order:
                if n not in text:
                    continue
                try:
                    if n in self._steps:
                        self[n] = text[n]
                    else:
                        self.insert(order.index(n), n, text[n])
                except NotPython as e:                   # Python's own error: said, for this step
                    checks[n] = Check(None, Status(n, "invalid", problems=(
                        Problem("RT0", str(e), "write it as Python"),)), None)
            for n in order:
                if n in text and n not in checks:
                    step = self[n]
                    checks[n] = Check(step.expression, step.status, step.data.sheet)
            for n in order:
                if n in text:
                    continue
                gone = [r for r in remove if r in _steps_read(self._steps[n])]
                if gone:
                    problems.append(Problem("CP5", f"removing {gone[0]!r} leaves {n!r} reading it",
                                            f"change {n!r} in the proposal, or remove it too"))
        return ProposalCheck(tuple(order), {n: checks[n] for n, _ in pairs}, tuple(problems))

    @contextmanager
    def _trial(self) -> Any:
        """Changes made inside are undone after, as if never made: the steps
        (each as it was, the same object), the log, version, sections, undo
        chains, and each kernel's plans, chains, memo and hidden runs."""
        import copy as _copy
        objects = dict(self._steps)
        fields = {n: {**_copy.copy(st).__dict__, "held": dict(st.held)} for n, st in objects.items()}
        saved = (list(self._log), self.version, self._next_table, self._next_identity,
                 {n: list(m) for n, m in self._sections.items()}, self._chain.copy())
        kept = [(k, {i: c.copy() for i, c in k._chains.items()}, dict(k._memo),
                 {i: set(s) for i, s in k._hidden.items()}, dict(k._refused)) for k in self._kernels]
        try:
            with self._quiet():
                yield
        finally:
            for n, st in objects.items():
                st.__dict__.update(fields[n])
            self._steps = objects
            (self._log, self.version, self._next_table, self._next_identity, self._sections,
             self._chain) = saved
            for k, chains, memo, hidden, refused in kept:
                k._chains, k._memo, k._hidden, k._refused, k._plans = chains, memo, hidden, refused, {}
            with self._quiet():
                if self._steps:
                    self._tell(next(iter(self._steps)))

    @contextmanager
    def _quiet(self) -> Any:
        """Nothing done inside reaches disk (D74): what's tried and taken
        back. A change waiting to be written before still is."""
        waiting = [(k, k._unsaved, k._writing) for k in self._kernels]
        for k in self._kernels:
            k._writing = True
        try:
            yield
        finally:
            for k, unsaved, writing in waiting:
                k._unsaved, k._writing = unsaved, writing

    def check(self, expression: Any) -> Any:
        """What assigning *expression* would give, without assigning it:
        ``.expression``, ``.status`` and ``.sheet`` (its staged sheet), read
        as a step after the last. Nothing is recorded, nothing runs."""
        from .view import Check
        name = "_check"
        while name in self._steps:
            name += "_"
        saved = (list(self._log), self.version, self._next_table, self._next_identity,
                 {n: list(m) for n, m in self._sections.items()}, self._chain.copy())
        quiet = self._quiet()
        quiet.__enter__()
        try:
            self[name] = expression
            step = self[name]
            return Check(step.expression, step.status, step.data.sheet)
        finally:
            if name in self._steps:
                identity = self._steps[name].identity
                del self._steps[name]
                for k in self._kernels:
                    k._chains.pop(identity, None)
                    k._plans = {}
            (self._log, self.version, self._next_table, self._next_identity, self._sections,
             self._chain) = saved
            if self._steps:
                self._tell(next(iter(self._steps)))
            quiet.__exit__(None, None, None)

    @_locked
    def _set_notes(self, name: str, text: str) -> None:
        """Step *name*'s notes are *text*: a change, recorded; the sheet is
        untouched, so the workflow's undo is what takes it back (D44)."""
        if not isinstance(text, str):
            raise TypeError(f"a step's notes are text (markdown), not {type(text).__name__}")
        step = self._step(name)
        was, step.notes = step.notes, text
        self._record("notes", name, f"w[{name!r}].notes = {text!r}")
        self._did("notes", name, lambda: self._back(lambda: setattr(step, "notes", was)),
                  lambda: self._back(lambda: setattr(step, "notes", text)))

    @_locked
    def __setitem__(self, name: str, value: Any) -> None:
        """A step given: data (a DataFrame, a Table, one value), None (the
        empty step), an expression, or its canonical text. Data given to a
        data step that exists replaces its table, keeping its identity
        (identity.md §2). Runs nothing."""
        if not isinstance(name, str) or not name.isidentifier():
            raise ValueError(f"a step's name is a Python name, not {name!r}")
        from .step import Expression
        if isinstance(value, Expression):          # a copy of another step's: its canonical text
            value = value.text
        written = _written(value)
        value = self._resolve_resource_tool(value)
        foreign = _foreign_pick(value, self)
        if foreign is not None:                    # workflows are isolated (owner, 2026-12-01, D32)
            raise ValueError(f"{name!r} reads step {foreign.step!r} of another workflow: workflows are "
                             f"isolated; read this workflow's own, wf[{foreign.step!r}]")
        # a step that exists: its sheet changes, so its undo can take it back (D44);
        # a new one: the workflow's action, w.undo() takes it back (D57)
        added = None if name in self._steps or getattr(self, "_kind", None) == "insert" \
            else self._structure()
        before = [(k, k._sheet(name)) for k in self._kernels] if name in self._steps else []
        self._tell(name)
        try:
            self._set(name, value)
        finally:
            self._tell(name)
        if name in self._steps:                    # what the step holds as written (not the log's
            self._steps[name].written = written    # latest line: notes and moves are logged too)
        self._record(getattr(self, "_kind", "set"), name, written)
        for k, sheet in before:
            k._sheet_changed(name, "set", sheet)
        if added is not None:
            self._did_structure("add", name, added)

    def _set(self, name: str, value: Any) -> None:
        import pandas as pd

        from .table import Table
        from .surface import Computed, Packed, TableWritten, Written, open_, read, surface_text
        if isinstance(value, str):                         # text: read as Python builds it (shorthand
            from .text import NotPython, TextError
            text = value
            try:
                value = read(value, {**self.tools, **self.resource_tools()})   # or longhand: §8)
            except NotPython:                              # Python's own error: raised (D52)
                raise
            except TextError as e:                         # any other refusal: kept, invalid (D52)
                self._keep_refused(name, text, str(e))
                return
            value = self._resolve_resource_tool(value)
            from .components import reads_workflow
            if getattr(getattr(value, "tool", None), "run_at_declaration", False) \
                    and not reads_workflow(value):
                value = value.run()                        # D27: what Python does with the line
        if isinstance(value, Pick):                       # a pick as a step: a linked copy (blocks.md §1)
            from .text import _pick_text
            address = Pick(value.step, value.rows, value.columns)
            value = core.take[mod.calls.once()].declare(table=address)
            linked = (f"{name} ← the cells of {_pick_text(address)}: a linked copy (core.take), "
                      f"following them; to copy its expression instead: w[{address.step!r}].expression",)
        else:
            linked = ()
        if isinstance(value, Packed):
            raise ValueError(f"{value.written} packs an argument's cells: it goes in a tool's call, "
                             f"f[mod.map()](xs={value.written}), not as a step")
        if isinstance(value, (Written, TableWritten, Computed)):     # a shorthand: opened, its choices said
            schemas = self._schemas_before(name)
            opened = open_(value, schemas, name)
            if opened.expression is None and opened.waits_for is not None:
                step = self._steps.get(name) or self._new_step(name)
                step.data, step.empty, step.expression, step.held = None, False, None, {}
                step.provisional, step.waits_for, step.said = value, opened.waits_for, opened.said
                self._steps[name] = step
                return
            if opened.expression is None:                # refused opening it: kept, invalid (D52)
                self._keep_refused(name, surface_text(value), opened.problems)
                return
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
            said, provisional = linked, None
        step = self._steps.get(name) or self._new_step(name)
        step.said = tuple(said)
        step.provisional, step.waits_for, step.refused = provisional, None, None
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
            from .components import OneCell
            if isinstance(value, OneCell):               # cell(v): v kept whole, one cell (owner, 2026-12-22)
                frame = pd.DataFrame({name: pd.Series([value.value], dtype=object)})
            elif isinstance(value, pd.Series):           # a column: a one-column table, by its name
                column = value.name if isinstance(value.name, str) and value.name else name
                frame = value.to_frame(name=column).reset_index(drop=True)
            else:
                frame = value if isinstance(value, pd.DataFrame) else pd.DataFrame({name: [value]})
            if step.data is not None and not step.empty:
                step.data = step.data.replace(frame)
            else:
                step.data = Table.of(frame, id=step.table_id)
            step.empty = False
        step.source = self._source_of(step.data) if step.data is not None and not step.empty else None
        self._steps[name] = step

    def _source_of(self, table: Any) -> str | None:
        """Where a data step's values are read from (D16): ``"inline"``, in
        its text, when JSON keeps them exactly; else a file. In a kernel kept
        in a folder, the folder's (written as it goes, D74); without one, the
        kernel's scratch folder, as an unsaved spreadsheet works (owner,
        2026-12-22): ``k.save(folder)`` moves it into the folder saved."""
        if inline_json(table.frame()) is not None:
            return "inline"
        if any(k.folder is not None for k in self._kernels) or not self._kernels:
            return None                                  # the folder's writer gives it one
        return self._kernels[0]._in_scratch(table)

    def _keep_refused(self, name: str, written: str, problems: Any) -> None:
        """D52: a step core can't accept, kept as written, invalid, with the
        problem and its fix; it never runs, and a step reading it is invalid
        too, saying which (RI1)."""
        if isinstance(problems, str):
            problems = (Problem("RT1", problems, "correct the text: the step keeps it as written"),)
        step = self._steps.get(name) or self._new_step(name)
        step.data, step.empty, step.expression, step.held = None, False, None, {}
        step.provisional, step.waits_for, step.said = None, None, ()
        step.source = None
        step.refused = (written, tuple(problems))
        self._steps[name] = step

    @_locked
    def edit(self, name: str, change: Callable[[Table], Table]) -> None:
        """A data step's table edited in place, by *change* (a Table's own
        edits keep every id they can: identity.md §2)."""
        from .table import Table
        step = self._data_step(name)
        out = change(step.data)
        if not isinstance(out, Table) or out.id != step.table_id:
            raise ValueError("an edit gives the step's table, edited (Table.insert_rows, "
                             "set_value, …)")
        before = [(k, k._sheet(name)) for k in self._kernels]      # its undo takes it back (D44)
        step.data = out
        text = inline_json(out.frame())
        step.source = "inline" if text is not None else self._source_of(out)   # edited: in step
        if step.written is not None:                     # what it shows as written says the edit too
            step.written = None if text is None else f"load_table(data={text!r})"   # (the app's 135 E2)
        self._tell(name)
        self._record("edit", name, None)
        for k, sheet in before:
            k._sheet_changed(name, "edit", sheet)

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

    def _new_step(self, name: str) -> _Step:
        """A new step: a new identity, even under a name used before (D44)."""
        self._next_identity += 1
        return _Step(name, self._table_id(), identity=f"s{self._next_identity}")

    def _step(self, name: str) -> _Step:
        if name not in self._steps:
            raise KeyError(f"no step {name!r}: the steps are {', '.join(self._steps) or 'none'}")
        return self._steps[name]

    @_locked
    def set_cell(self, name: str, row: int, column: str, value: Any) -> None:
        """One cell of data step *name* set (``w["p"][row]["column"] = value``;
        owner, 2026-12-22; the app's 135 E1): typed values only where the
        step's expression is its values. A computed step's cells are its
        expression's: refused, saying how to change it or to edit a copy."""
        step = self._step(name)
        if step.data is None or step.empty:
            what = "is empty: write its first value or expression" if step.empty else \
                "is computed: its cells are made by its expression"
            raise ValueError(f"{name!r} {what}. Change the expression, or copy what it shows as "
                             f"values and edit the copy: w[\"{name}_values\"] = w[\"{name}\"].data.sheet")
        if not (isinstance(row, int) and not isinstance(row, bool)) or not 0 <= row < len(step.data.row_ids):
            raise IndexError(f"{name!r} has no row {row!r}: its rows are 0 to {len(step.data.row_ids) - 1}")
        if column not in step.data.names:
            raise KeyError(f"{name!r} has no column {column!r}: its columns are {', '.join(step.data.names)}")
        self.edit(name, lambda t: t.set_value(row, column, value))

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
    def _reader(self) -> Any:
        """What a step's handle reads through: the workflow's own kernel once
        it has one (its outputs); else the viewer, which reads the staged
        state from the types alone and makes no kernel (D34)."""
        if self._own is not None:
            return self._own
        if self._viewer is None:
            from .kernel import Kernel
            self._viewer = Kernel._viewing(self)
        return self._viewer

    def _planned(self, name: str) -> Any:
        """Step *name*'s plan from the types alone: what assigning it gives,
        before anything runs."""
        if self._viewer is None:
            from .kernel import Kernel
            self._viewer = Kernel._viewing(self)
        return self._viewer._planned(name)

    def _problems(self, name: str) -> tuple:
        step = self._step(name)
        if step.data is not None and not step.empty and step.source is None:
            from .kernel import _in_memory
            return (_in_memory(name),)
        return tuple(self._planned(name).problems) if step.expression is not None else ()

    def _said(self, name: str) -> tuple[str, ...]:
        return tuple(self._step(name).said)

    def _text(self, name: str) -> str | None:
        """Step *name*'s canonical text, as staged (its picks as written); a
        refused step has none (D52: its written text is what it holds)."""
        from .text import to_text
        step = self._step(name)
        if step.refused is not None:
            return None
        if step.waits_for is not None:
            from .surface import surface_text
            return surface_text(step.provisional)
        if step.data is not None and not step.empty:
            if step.source == "inline":
                return to_text(_load(data=inline_json(step.data.frame())))
            return None if step.source is None else to_text(_load(path=step.source))
        return None if step.expression is None else to_text(step.expression)

    # ── the log (D35, D36): read as w.history ────────────────────────────────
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

    # ── the workflow's undo (D44, D57) ──────────────────────────────────────
    @_locked
    def undo(self) -> None:
        """The workflow's latest action not yet undone, taken back: adding,
        inserting, removing, renaming or moving a step; notes; sections;
        resources. Never a step's own changes (``f.undo()``). Nothing
        happens when there is none, or when it would take away a step
        other steps now read: undo them first (D56, D57)."""
        self._undo_one()

    def _undo_one(self) -> bool:
        def apply(action: tuple) -> bool:
            kind, label, back, _ = action
            if not back():
                return False
            self._record("undo", label, f"w.undo()  # {kind}")
            return True
        return self._chain.undo(apply)

    @_locked
    def redo(self) -> None:
        """The latest action undone, done again, until a new action; nothing
        happens when there is none."""
        self._redo_one()

    def _redo_one(self) -> bool:
        def apply(action: tuple) -> bool:
            kind, label, _, again = action
            if not again():
                return False
            self._record("redo", label, f"w.redo()  # {kind}")
            return True
        return self._chain.redo(apply)

    def _did(self, kind: str, label: str, back: Callable[[], bool],
             again: Callable[[], bool]) -> None:
        """An action of the workflow's, kept with how to undo and redo it; a
        new one ends redo; the oldest falls off past the kernel's undo_limit."""
        if self._replaying:
            return
        self._chain.add((kind, label, back, again),
                        self._kernels[0].undo_limit if self._kernels else 100,
                        self._kernels[0]._stamp() if self._kernels else 0)

    def _back(self, act: Callable[[], Any]) -> bool:
        """*act* done as an undo or redo: recorded once, by the caller."""
        self._replaying = True
        try:
            act()
        finally:
            self._replaying = False
        return True

    def _structure(self) -> tuple:
        """Which steps there are, in order, and the sections: the step
        objects themselves, so restoring never touches what they hold."""
        return tuple(self._steps.items()), {s: list(ms) for s, ms in self._sections.items()}

    def _did_structure(self, kind: str, label: str, before: tuple) -> None:
        after = self._structure()
        self._did(kind, label, lambda: self._restore_structure(before),
                  lambda: self._restore_structure(after))

    def _restore_structure(self, target: tuple) -> bool:
        """The steps and sections as *target* had them; nothing (False) when
        that would take away a step a remaining step reads (D57)."""
        order, sections = target
        keep = dict(order)
        gone = [n for n in self._steps if n not in keep]
        for n, st in keep.items():
            if n in self._steps and any(g in _steps_read(st) for g in gone):
                return False
        for n, st in order:
            st.name = n
        self._steps, self._sections = keep, {s: list(ms) for s, ms in sections.items()}
        for k in self._kernels:
            k._plans = {}
        if self._steps:
            self._tell(next(iter(self._steps)))
        return True

    def _record(self, kind: str, name: str, written: str | None, said: tuple = (),
                identity: str | None = None) -> None:
        import time
        if self._replaying:                          # an undo or redo records itself, once
            for k in self._kernels:                  # kept on disk as it goes (D74)
                k._dirty()
            return
        self.version += 1
        staged = name in self._steps
        self._log.append(LogEntry(
            self.version, kind, name, written,
            self._text(name) if staged else None,
            (self._said(name) if staged else ()) + tuple(said),
            tuple((p.condition, p.message, p.fix) for p in self._problems(name)) if staged else (),
            self._by, time.time(),
            identity or (self._steps[name].identity if staged else None)))
        for k in self._kernels:                      # kept on disk as it goes (D74), once recorded
            k._dirty()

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
    identity: str | None = None                # the step's (D44); None for the workflow's own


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


def _all_picks(value: Any, depth: int = 0):
    """Every pick in *value* (an expression, a shorthand, a step), and the
    steps its row conditions read, as picks."""
    import dataclasses
    from .rows import RowOf
    if depth > 60 or value is None or isinstance(value, (str, bytes, int, float, bool)):
        return
    if isinstance(value, Pick):
        yield value
        if value.rows is not None:
            yield from _all_picks(value.rows, depth + 1)
        return
    if isinstance(value, RowOf):
        yield Pick(value.step)
        return
    if isinstance(value, Tool) or isinstance(value, type):
        return
    if isinstance(value, _Step):
        yield from _all_picks(value.expression if value.expression is not None else value.provisional,
                              depth + 1)
        return
    if isinstance(value, dict):
        for v in value.values():
            yield from _all_picks(v, depth + 1)
        return
    if isinstance(value, (list, tuple, set, frozenset)):
        for v in value:
            yield from _all_picks(v, depth + 1)
        return
    if dataclasses.is_dataclass(value):
        for f in dataclasses.fields(value):
            yield from _all_picks(getattr(value, f.name), depth + 1)


def _steps_read(value: Any) -> set[str]:
    return {p.step for p in _all_picks(value)}


def _renamed(value: Any, old: str, new: str, depth: int = 0) -> Any:
    """*value* with every read of step *old* made a read of *new*; a pick's
    column named after the step (its output) renamed with it."""
    import dataclasses
    from .rows import RowOf
    if depth > 60 or value is None or isinstance(value, (str, bytes, int, float, bool)):
        return value
    if isinstance(value, Pick):
        if value.step != old:
            rows = _renamed(value.rows, old, new, depth + 1)
            return value if rows is value.rows else dataclasses.replace(value, rows=rows)
        cols = value.columns
        cols = new if cols == old else tuple(new if c == old else c for c in cols) \
            if isinstance(cols, tuple) else cols
        return Pick(new, _renamed(value.rows, old, new, depth + 1), cols, value.of)
    if isinstance(value, RowOf):
        return RowOf(new) if value.step == old else value
    if isinstance(value, (Tool, type)):
        return value
    if isinstance(value, dict):
        return {k: _renamed(v, old, new, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(_renamed(v, old, new, depth + 1) for v in value)
    if dataclasses.is_dataclass(value):
        changes = {f.name: _renamed(getattr(value, f.name), old, new, depth + 1)
                   for f in dataclasses.fields(value) if f.init}
        if all(changes[k] is getattr(value, k) for k in changes):
            return value
        return dataclasses.replace(value, **changes)
    return value


def _renamed_text(text: str | None, old: str, new: str) -> str | None:
    """*text* as written, with every read of step *old* made a read of *new*
    (the app's A2): ``wf["old"]``, a column picked after it (``wf["old"][…]
    ["old"]``), ``row["old"]``; nothing else in it touched, its spelling kept.
    Text that isn't Python is returned as it is."""
    import ast
    if not text or old not in text:
        return text
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return text
    spots: set[tuple] = set()

    def mark(node: ast.AST) -> None:
        if isinstance(node, ast.Constant) and node.value == old:
            spots.add((node.lineno, node.col_offset, node.end_lineno, node.end_col_offset))
        elif isinstance(node, (ast.List, ast.Tuple)):
            for e in node.elts:
                mark(e)

    for node in ast.walk(tree):
        if not isinstance(node, ast.Subscript):
            continue
        chain = [node]
        while isinstance(chain[-1].value, ast.Subscript):
            chain.append(chain[-1].value)
        root, first = chain[-1].value, chain[-1].slice
        if not (isinstance(root, ast.Name) and isinstance(first, ast.Constant) and first.value == old):
            continue
        if root.id == "row" and len(chain) == 1:
            mark(first)
        elif root.id == "wf":
            mark(first)
            for outer in chain[:-1]:
                mark(outer.slice)
    if not spots:
        return text
    lines = [ln.encode() for ln in text.splitlines(keepends=True)]
    for line, start, end_line, end in sorted(spots, reverse=True):
        if line != end_line:
            continue
        raw = lines[line - 1]
        lit = raw[start:end].decode()
        quote = lit[-1]
        lines[line - 1] = raw[:start] + (quote + new + quote).encode() + raw[end:]
    return b"".join(lines).decode()
