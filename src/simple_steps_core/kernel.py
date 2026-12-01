"""Kernel: one live workflow with what it runs with. The object you hold.

A kernel is a catalog, a workflow checked against it, and the resources it has
loaded (docs/design/object-model.md §4.12). Everything you do to a workflow in
a Python session goes through it: declare and edit steps, run them, read
values, save and load::

    k = Kernel(Catalog(tools=[patients, to_f]))
    k["p"] = patients[mod.source()]()
    k["f"] = to_f[mod.map()](wf["p"])
    k.run_all()
    k                      # a table: step, formula, state, shape, problem

Several kernels can live in one process and share nothing: each has its own
catalog, workflow and resources.
"""

from __future__ import annotations

import functools
import html
import json
from collections.abc import Callable, Iterator, Mapping
from typing import Any

from .catalog import Catalog
from .errors import ResourceNotLoaded
from .output import VALUE_COLUMN
from .specs import Naming, KernelSpec
from .references import ResRef, StepRef
from .step import NO_LITERAL, Step
from .workflow import Workflow


class Resources(Mapping):
    """A kernel's loaded resources, by name.

    Each declared resource is built from its spec the first time something
    needs it: ``ClinicalDB(**settings)``, using the type in the catalog. An
    object the host has already built (one with secrets, or a shared
    connection) can be handed over with :meth:`attach` instead.
    """

    def __init__(self, kernel: "Kernel"):
        self._kernel = kernel
        self._loaded: dict[str, Any] = {}

    def __getitem__(self, name: str) -> Any:
        if name not in self._loaded:
            decl = self._kernel.workflow.resources.get(name)
            if decl is None:
                raise KeyError(f"no resource {name!r}; define it with "
                               f"k.define({name!r}, <type>, …)")
            if decl.type is None:
                raise KeyError(f"resource {name!r} is a {decl.type_name}, which is "
                               "not in this kernel's catalog")
            missing = [s for s in decl.secrets if s not in decl.settings]
            if missing:
                raise ResourceNotLoaded(
                    f"resource {name!r} needs its secret {', '.join(map(repr, missing))}, "
                    "which is never saved: define it again with it "
                    f"(k.define({name!r}, {decl.type_name}, …)), or attach a built "
                    f"object (k.resources.attach({name!r}, obj))")
            self._loaded[name] = decl.type(**decl.settings)
        return self._loaded[name]

    def __contains__(self, name: object) -> bool:
        return name in self._loaded or name in self._kernel.workflow.resources

    def __iter__(self) -> Iterator[str]:
        return iter(self._kernel.workflow.resources)

    def __len__(self) -> int:
        return len(self._kernel.workflow.resources)

    @property
    def loaded(self) -> list[str]:
        """The resources built (or attached) so far."""
        return list(self._loaded)

    def attach(self, name: str, obj: Any) -> None:
        """Use *obj* as resource *name* instead of building it from its spec."""
        decl = self._kernel.workflow.resources.get(name)
        if decl is None:
            raise KeyError(f"no resource {name!r}; define it before attaching an object")
        if decl.type is not None and not isinstance(obj, decl.type):
            raise TypeError(f"resource {name!r} is a {decl.type_name}, got "
                            f"{type(obj).__name__}")
        self._loaded[name] = obj

    def _forget(self, name: str) -> None:
        self._loaded.pop(name, None)


def _notifies(action: str):
    """Tell the kernel's listeners what *action* changed, once it is done."""
    def wrap(method):
        @functools.wraps(method)
        def run(self, *args, **kwargs):
            if not self._listeners:
                return method(self, *args, **kwargs)
            before = self._snapshot()
            try:
                return method(self, *args, **kwargs)
            finally:
                self._tell(action, before)
        return run
    return wrap


def _formula(step: Step) -> str:
    """A step's formula for the table: ``step.formula``, a long literal cut short."""
    try:
        text = step.formula
    except Exception:                               # a step that can't print
        return step.operation.tool
    if step.literal is not NO_LITERAL and len(text) > 60:
        return text[:57] + "..."
    return text

class Kernel:
    """A workflow, the catalog it may use, and the resources it has loaded."""

    def __init__(self, catalog: Catalog, naming: "Naming | None" = None, *,
                 spill_over: int | None = None, store: Any = None):
        """*spill_over*: keep each array, image or figure of that many bytes
        or more on disk when its step runs, its cell holding a handle (P7d);
        None keeps every value in memory. *store*: the folder for them; by
        default a temporary one, removed with the kernel."""
        if not isinstance(catalog, Catalog):
            raise TypeError("Kernel(catalog): pass a Catalog, e.g. "
                            "Kernel(Catalog(tools=[...]))")
        if naming is not None and naming.case not in (None, "snake", "camel"):
            raise ValueError(f"Naming(case=…) is 'snake', 'camel' or None, got {naming.case!r}")
        self.catalog = catalog
        self.naming = naming
        self.workflow = Workflow(catalog=catalog, naming=naming)
        self.resources = Resources(self)
        self._listeners: list[Callable[[dict], Any]] = []
        self._spill = None
        if spill_over is not None:
            from .handles import Spill
            if store is None:
                import shutil
                import tempfile
                import weakref
                store = tempfile.mkdtemp(prefix="simple-steps-store-")
                weakref.finalize(self, shutil.rmtree, store, True)
            self._spill = Spill(store, spill_over)
        self.workflow.spill = self._spill

    # ── steps ────────────────────────────────────────────────────────────
    def _name(self, step: str | int) -> str:
        if isinstance(step, bool) or not isinstance(step, (str, int)):
            raise TypeError(f"a step is named by a str or an int position, got {step!r}")
        if isinstance(step, int):
            names = list(self.workflow.steps)
            try:
                return names[step]
            except IndexError:
                raise IndexError(f"no step at position {step}: the workflow has "
                                 f"{len(names)}") from None
        if step not in self.workflow.steps:
            raise KeyError(f"no step {step!r}")
        return step

    @_notifies("declare")
    def __setitem__(self, name: str, operation: Any) -> None:
        """Declare step *name*, or replace it. Checked and planned at once."""
        self.workflow[name] = operation

    def __getitem__(self, step: str | int) -> StepRef:
        """A reference to a step, by name or position, for use in another step."""
        return self.workflow[step]

    @_notifies("remove")
    def __delitem__(self, step: str | int) -> None:
        name = self._name(step)
        self.workflow.remove(name)
        self.workflow._stage_leave(name)

    @_notifies("remove")
    def remove(self, step: str | int, *, force: bool = False) -> None:
        """Delete a step. Refused while later steps read it, naming them;
        ``force=True`` deletes it anyway, and each reader is ``invalid``,
        naming the deleted step (SS7, core-asks L43d)."""
        name = self._name(step)
        self.workflow.remove(name, force=force)
        self.workflow._stage_leave(name)

    def __contains__(self, name: object) -> bool:
        return name in self.workflow.steps

    def __iter__(self) -> Iterator[str]:
        return iter(self.workflow.steps)

    def __len__(self) -> int:
        return len(self.workflow.steps)

    @property
    def steps(self) -> list[Step]:
        """The steps, in order."""
        ids = self.workflow.identity()
        for name, st in self.workflow.steps.items():
            st.id = ids[name]["id"]
        return list(self.workflow.steps.values())

    def step(self, step: str | int) -> Step:
        """The live step, by name or position."""
        name = self._name(step)
        st = self.workflow.step(name)
        st.id = self.workflow.identity()[name]["id"]
        return st

    def infer_verb(self, tool: str, input: str | None = None,
                   arguments: Mapping[str, Any] | None = None,
                   bound_to: str | None = None) -> tuple[str, str]:
        """The shape verb a step calling *tool* on step *input* would get, and
        why: what ``tool(wf[input])`` writes, without declaring anything. For
        an editor that shows the verb as the user picks a tool or an input.

        ``bound_to`` names a resource, for its bound tool *tool*. *arguments*
        are the literals given so far (references are left out). Advice only:
        a tool it can't find gives ``("map", <why>)``.
        """
        from .checks import infer_verb
        from .references import ResRef, StepRef
        if input is None:
            return "source", "it reads no step"
        if bound_to is not None:
            decl = self.workflow.resources.get(bound_to)
            if decl is None or decl.type is None:
                return "map", f'res["{bound_to}"] isn\'t declared yet, so applying it per row'
            fn = getattr(decl.type, tool, None)
        else:
            fn = self.catalog.functions.get(tool)
        if fn is None:
            return "map", f"no tool named {tool!r}"
        literals = {k: v for k, v in (arguments or {}).items()
                    if not isinstance(v, (StepRef, ResRef))}
        step = self.workflow.steps.get(input)
        return infer_verb(fn, step.output if step is not None else None, literals)

    # ── identity (K20) ───────────────────────────────────────────────────
    @property
    def id(self) -> str:
        """The recipe's id: its steps, resources and naming, and the code of the
        tools its steps use. Never extras, secrets or data: two kernels with
        the same id compute the same thing."""
        return self.workflow.recipe_id()

    @property
    def run_id(self) -> str:
        """The id of what this kernel holds now: :attr:`id`, plus each step's
        data version (or its state, when it holds no up-to-date data) and the
        resources' data versions."""
        held = {}
        for name, st in self.workflow.steps.items():
            state = st.state
            held[name] = self.workflow.version(name) if state == "completed" else state
        from .workflow import _short_hash
        return _short_hash({"id": self.id, "steps": held,
                            "resources": dict(sorted(self.workflow.data_versions.items()))})

    def diff(self, other: "Kernel") -> dict:
        """What differs between this kernel and *other*, by step name; empty
        when they are the same recipe holding the same data.

        ``steps``: ``{name: why}``, where why is ``added`` (only in *other*),
        ``removed``, ``recipe`` (its operation or literal), ``tool`` (its
        tool's code), ``resource <r>``, or ``input <s>`` (only something
        upstream differs). ``resources``: ``{name: added | removed | changed}``.
        ``naming``: when the conventions differ. ``data``: steps both have run
        to different data. Extras are never compared.
        """
        mine, theirs = self.workflow.identity(), other.workflow.identity()
        steps: dict[str, str] = {}
        for name in [*mine, *(n for n in theirs if n not in mine)]:
            a, b = mine.get(name), theirs.get(name)
            if a is None or b is None:
                steps[name] = "added" if a is None else "removed"
            elif a["id"] != b["id"]:
                if a["recipe"] != b["recipe"]:
                    steps[name] = "recipe"
                elif a["tool"] != b["tool"]:
                    steps[name] = "tool"
                elif a["resources"] != b["resources"]:
                    changed = [r for r in {**a["resources"], **b["resources"]}
                               if a["resources"].get(r) != b["resources"].get(r)]
                    steps[name] = f"resource {changed[0]}"
                else:
                    changed = [r for r in {**a["inputs"], **b["inputs"]}
                               if a["inputs"].get(r) != b["inputs"].get(r)]
                    steps[name] = f"input {changed[0]}"
        out: dict[str, Any] = {}
        if steps:
            out["steps"] = steps
        resources = {}
        for name in sorted({*self.workflow.resources, *other.workflow.resources}):
            a = self.workflow._resource_version(name, data=False)
            b = other.workflow._resource_version(name, data=False)
            if a != b:
                resources[name] = "added" if a is None else "removed" if b is None else "changed"
        if resources:
            out["resources"] = resources
        if self.naming != other.naming:
            out["naming"] = {"mine": self.naming, "theirs": other.naming}
        data = [name for name in mine if name in theirs
                and self.workflow.steps[name].state == "completed"
                and other.workflow.steps[name].state == "completed"
                and self.workflow.version(name) != other.workflow.version(name)]
        if data:
            out["data"] = data
        return out

    def _ask_data_versions(self) -> None:
        """K25: ask each built resource whose type defines ``data_version()``
        for it, so steps that used older data are stale before anything runs."""
        from .catalog import data_version
        changed = False
        for name in self.resources.loaded:
            version = data_version(self.resources._loaded[name])
            if version is not None and self.workflow.data_versions.get(name) != version:
                self.workflow.data_versions[name] = version
                changed = True
        if changed:
            self.workflow._refresh_staleness()

    @_notifies("rename")
    def rename(self, old: str, new: str) -> None:
        """Rename a step; later references follow, and so does its stage."""
        name = self._name(old)
        self.workflow.rename(name, new)
        self.workflow._stage_rename(name, new)

    @_notifies("insert")
    def insert(self, index: int, name: str, operation: Any) -> None:
        """Declare a new step *name* at position *index*. Refused when it would
        read a step that comes after that position. Inserted inside a stage,
        it joins it."""
        self.workflow.insert(index, name, operation)
        self.workflow._stage_join(name)

    @_notifies("move")
    def move(self, step: str | int, index: int) -> None:
        """Move a step to position *index*. Refused when a valid step would then
        read a step after it. Moved out of its stage, it leaves it; moved
        inside one, it joins it."""
        name = self._name(step)
        self.workflow.move(name, index)
        self.workflow._stage_leave(name)
        self.workflow._stage_join(name)

    # ── stages (P7a, decision SG) ───────────────────────────────────────
    def stage(self, name: str, *, first: str, last: str) -> list[str]:
        """Group the consecutive steps from *first* to *last* as stage *name*
        (loading, cleaning, analysis…): the steps it holds. Redefining a name
        replaces it; a step is in one stage. A stage changes no output, so it
        is saved but in no id; core keeps it valid through every edit."""
        return self.workflow.define_stage(name, first, last)

    def unstage(self, name: str) -> None:
        """Remove stage *name*; its steps stay as they are."""
        if name not in self.workflow.stages:
            raise KeyError(f"no stage {name!r}")
        del self.workflow.stages[name]

    @property
    def stages(self) -> dict[str, list[str]]:
        """Each stage and its steps, in workflow order."""
        return {name: list(steps) for name, steps in self.workflow.stages.items()}

    def stage_of(self, step: str | int) -> str | None:
        """The stage *step* is in, or None."""
        return self.workflow.stage_of(self._name(step))

    def stage_status(self, name: str) -> dict:
        """Stage *name* as one big step: its steps, one state (its worst
        step's: invalid, failed, stale, staged, else completed), what in it
        needs a run and why, and the step whose table it ends with."""
        steps = self._stage_steps(name)
        needs = {s: why for s, why in self.needs_run().items() if s in steps}
        states = {self.workflow.steps[s].state for s in steps}
        state = next((s for s in ("invalid", "failed", "stale", "staged") if s in states),
                     "completed")
        if state == "completed" and needs:
            state = "stale"                                   # a step read a stale one
        return {"name": name, "steps": list(steps), "state": state,
                "needs_run": needs, "output": steps[-1]}

    def rename_stage(self, old: str, new: str) -> None:
        """Rename stage *old* to *new*; its steps stay as they are."""
        self._stage_steps(old)
        if new in self.workflow.stages:
            raise ValueError(f"a stage {new!r} exists already")
        self.workflow.stages = {(new if n == old else n): s for n, s in self.workflow.stages.items()}

    def _stage_steps(self, name: str) -> list[str]:
        if name not in self.workflow.stages:
            known = ", ".join(map(repr, self.workflow.stages)) or "none"
            raise KeyError(f"no stage {name!r}; the stages are {known}")
        return self.workflow.stages[name]

    def run_stage(self, name: str, *, force: bool = False) -> list[Step]:
        """Bring stage *name*'s steps up to date, in order, each after what
        it needs (as :meth:`run`); ``force=True`` runs each again."""
        return [self.run(step, force=force) for step in list(self._stage_steps(name))]

    # ── resources ────────────────────────────────────────────────────────
    @_notifies("define")
    def define(self, name: str, type_: type, /, **settings: Any) -> ResRef:
        """Add resource *name*: a *type_* from the catalog, built from *settings*
        when a step first needs it."""
        ref = self.workflow.define(name, type_, **settings)
        self.resources._forget(name)          # new settings: build it afresh
        return ref

    # ── checking and running ─────────────────────────────────────────────
    def validate(self) -> dict[str, tuple[str, ...]]:
        """Every step's problems, by name; empty for the good ones."""
        return self.workflow.validate()

    def check(self, name: str, operation: Any) -> tuple:
        """The problems step *name* would have, without adding it or changing
        anything: what a proposal (from the agent, or a form) is checked with
        before it is accepted. Empty when it would be fine."""
        return self.workflow.check(name, operation)

    @_notifies("run")
    def run(self, step: str | int, *, fresh: bool = True, force: bool = False) -> Step:
        """Make one step current (C9): first every step it depends on that
        has never run or is stale, in workflow order, then the step itself,
        **if it isn't current already**: a completed or failed step whose
        inputs, tool and expression haven't changed is left as it is (owner,
        2026-11-16), so slow work isn't redone. ``force=True`` runs it anyway,
        a retry. A tool with no input (a source, a sweep) reads the outside
        world, so naming it always runs it again: a reload. ``run_all`` leaves
        it as it is unless forced.

        ``fresh=False`` runs it on what its inputs show now, on purpose:
        inputs that have never run still run first, since they have nothing
        to show; a stale input passes through as it is, and the step says it
        read it stale.
        """
        name = self._name(step)
        self._ask_data_versions()
        if fresh:
            # each asked when reached: a step turns stale only once a step
            # it reads re-runs with new data (staleness isn't passed down)
            for before in self.workflow.upstream(name):
                if self.workflow.steps[before].state in ("staged", "stale"):
                    self.workflow.run(before, resources=self.resources)
        else:
            for before in dict.fromkeys(self.workflow.pending(name)):
                self.workflow.run(before, resources=self.resources)
        current = self.workflow.steps[name]
        # A tool with no input (a source, a sweep) reads the outside world,
        # which core can't see change: naming it is asking it to read again.
        reads_outside = current.operation.input is None and current.literal is NO_LITERAL
        if not force and not reads_outside and current.valid \
                and current.state in ("completed", "failed"):
            return current
        return self.workflow.run(name, resources=self.resources)

    @_notifies("run_cell")
    def run_cell(self, step: str | int, row: int) -> dict:
        """Run one row of a staged ``map`` in place, from a click on its cell
        (P7r): that row's cells show their values, every other cell stays
        pending and the step stays ``staged``. *row* is a row number, as shown
        (``#``). The cell keeps to its row by id; it shows ``stale`` when a
        cell it read changes, and a full run replaces it. Returns the row."""
        name = self._name(step)
        self._ask_data_versions()
        return self.workflow.run_cell(name, row, resources=self.resources)

    @_notifies("clear")
    def clear(self, step: str | int) -> None:
        """Drop a step's output and keep its formula (015 C53): it is
        ``staged`` again, its readers ``stale``, and no result kept for it
        comes back, so the next run calls its tool again. ``k[name] = None``
        is the other move, to the empty step. A data step is refused."""
        self.workflow.clear(self._name(step))

    @_notifies("run_all")
    def run_all(self, *, force: bool = False) -> "Kernel":
        """Bring every valid step up to date, in order: run each that has
        never run or is stale when it is reached, and leave current ones as
        they are (owner, 2026-11-16). ``force=True`` runs every step again.
        Stops at a failure nothing handles."""
        self._ask_data_versions()
        self.workflow.run_all(resources=self.resources, only_needed=not force)
        return self

    # ── what needs running, and who to tell ──────────────────────────────
    def _read_stale(self, name: str) -> list[str]:
        """The inputs of a step that has run which are stale now."""
        steps = self.workflow.steps
        return [r for r in steps[name].operation.reads
                if r in steps and steps[r].state == "stale"]

    def needs_run(self) -> dict[str, str]:
        """Every step that isn't up to date, in run order, with why:
        ``staged``, ``stale: <reason>``, or ``read stale '<input>'`` for a step
        that ran on an input that is stale. Invalid steps can't run and aren't
        listed (see :meth:`validate`)."""
        self._ask_data_versions()
        out: dict[str, str] = {}
        for name, st in self.workflow.steps.items():
            state = st.state
            if state == "staged":
                out[name] = "staged"
            elif state == "stale":
                out[name] = f"stale: {st.output.stale_reason or 'an input changed'}"
            elif state in ("completed", "failed"):
                stale_inputs = self._read_stale(name)
                if stale_inputs:
                    out[name] = f"read stale {stale_inputs[0]!r}"
        return out

    def on_change(self, callback: Callable[[dict], Any]) -> Callable[[], None]:
        """Call *callback* after every edit or run that changes a step's formula,
        state, problems, plan or output.

        It receives ``{"action": …, "changed": [names in order], "removed":
        [names]}``. Returns a function that stops the calls.
        """
        self._listeners.append(callback)

        def stop() -> None:
            if callback in self._listeners:
                self._listeners.remove(callback)
        return stop

    def _snapshot(self) -> dict[str, tuple]:
        return {name: (json.dumps(st.operation.to_dict(), sort_keys=True, default=str),
                       st.state, tuple(map(str, st.problems)), repr(st.output.plan),
                       st.output.version, st.output.stale_reason,
                       tuple(self._read_stale(name)), len(st.cells_run))
                for name, st in self.workflow.steps.items()}

    def _tell(self, action: str, before: dict[str, tuple]) -> None:
        after = self._snapshot()
        changed = [n for n, v in after.items() if before.get(n) != v]
        removed = [n for n in before if n not in after]
        if action == "move":
            changed = changed or [n for n, o in zip(after, before) if n != o]
        if not changed and not removed:
            return
        change = {"action": action, "changed": changed, "removed": removed}
        for callback in list(self._listeners):
            callback(change)

    # ── reading ──────────────────────────────────────────────────────────
    #: The rows a page shows when none are asked for (K26, B-D1).
    PAGE = 50

    def view(self, step: str | int, rows: tuple[int, int] | None = None) -> dict:
        """A page of a step's rows, as a UI shows them: ``rows=(start, stop)``,
        the first 50 when not given. ``window`` says which, and how many in all."""
        return self.workflow.preview(self._name(step), rows if rows is not None else (0, self.PAGE))

    def cell(self, step: str | int, row: int, column: str | None = None) -> dict:
        """One cell: its value, type and state, its lineage, and the input
        cells it came from.

        *row* is a row number, as shown (``#``): ``k.cell("srt", 0)`` is the
        first row on screen, ``-1`` the last (S5a, CA-B1). *column* defaults
        to the one the step wrote, named after it (D9), else ``value``.
        """
        name = self._name(step)
        if column is None:
            column = self.workflow.steps[name].output.meta.get("value_column") or VALUE_COLUMN
        return self.workflow.cell(name, row, column)

    # ── saving ───────────────────────────────────────────────────────────
    @property
    def extras(self) -> dict:
        """The app's additions to this kernel's workflow, by namespace."""
        return self.workflow.extras

    @property
    def spec(self) -> KernelSpec:
        """Everything needed to reproduce this workflow with this set of tools:
        the workflow spec and the catalog spec. Never output data."""
        return KernelSpec(self.workflow.spec, self.catalog.spec, self.naming)

    def to_json(self) -> str:
        """The spec as JSON: steps, resources, extras and the catalog's names."""
        return json.dumps(self.spec.to_dict())

    @classmethod
    def from_spec(cls, spec: KernelSpec, catalog: Catalog) -> "Kernel":
        """A kernel built from *spec*, checked against *catalog*. The spec's
        catalog names say what it was saved with; *catalog* is what it runs with."""
        return cls._load(spec.workflow.to_dict(), catalog)

    @classmethod
    def from_json(cls, text: str, catalog: Catalog) -> "Kernel":
        """A kernel from :meth:`to_json`, checked against *catalog*."""
        return cls._load(json.loads(text), catalog)

    def save(self, folder, *, outputs: bool = False) -> dict:
        """Save this session as a folder (plan P1c, docs/old/1.x/saving.md):
        ``workflow.json``, and ``data/<step>.parquet`` for each step declared
        with data. With *outputs*, also each step's output, ``outputs/<step>/``
        (its table, a state per cell, its record), so the session reopens
        with its results and nothing re-runs. Every table is written the
        plainest way that reads back exactly, and checked; the report (also
        ``report.json``) lists what couldn't be kept exactly, and
        ``report["exact"]`` is True when nothing was. Saving again into the
        same folder replaces it."""
        from . import saving
        return saving.save(self, folder, outputs=outputs)

    @classmethod
    def load(cls, folder, catalog: Catalog, *, spill_over: int | None = None,
             store: Any = None) -> "Kernel":
        """A kernel from a session folder :meth:`save` wrote, checked against
        *catalog*. Runs no code: a step whose data is missing, changed since
        the save or wasn't saved loads ``invalid``, saying why. With
        *spill_over*, saved arrays, images and figures stay on disk, their
        cells holding handles to the session's files, loaded when read."""
        from . import saving
        return saving.load(cls, folder, catalog, spill_over=spill_over, store=store)

    @classmethod
    def _load(cls, blob: dict, catalog: Catalog, *, data: dict | None = None,
              data_problems: dict | None = None, data_ids: dict | None = None,
              outputs: dict | None = None, spill_over: int | None = None,
              store: Any = None) -> "Kernel":
        naming = Naming.from_dict(blob.get("naming"))
        kernel = cls(catalog, naming, spill_over=spill_over, store=store)
        blob = {k: v for k, v in blob.items() if k not in ("catalog", "naming")}
        kernel.workflow = Workflow.from_dict(blob, catalog=catalog, naming=naming,
                                             data=data, data_problems=data_problems,
                                             data_ids=data_ids, outputs=outputs)
        kernel.workflow.spill = kernel._spill
        if kernel._spill is not None:
            # what loaded as values (saved before handles) goes to disk too
            for name, step in kernel.workflow.steps.items():
                if not step.output.meta.get("staged"):
                    step.output.data = kernel._spill.spill(step.output.data, name)
        return kernel

    def value(self, step: str | int, row: int, column: str) -> Any:
        """The value in a cell, itself: one kept on disk is loaded (P7d).
        *row* is a row number, as the view shows it."""
        from .handles import values_of
        data = self.workflow.steps[self._name(step)].output.data
        if not -len(data) <= row < len(data):
            raise IndexError(f"{self._name(step)!r} has rows 0…{len(data) - 1}; no row {row}")
        return values_of(data[column].iloc[row])

    # ── display ──────────────────────────────────────────────────────────
    def _rows(self) -> list[tuple[str, ...]]:
        rows = []
        for index, (name, st) in enumerate(self.workflow.steps.items()):
            formula = _formula(st)
            data = st.output.data
            shape = "—" if st.output.staged else f"{data.shape[0]}×{data.shape[1]}"
            problem = st.problems[0] if st.problems else ""
            state = st.state
            stale_inputs = self._read_stale(name) if state in ("completed", "failed") else []
            if stale_inputs:
                state += f" · read stale {stale_inputs[0]!r}"
            rows.append((str(index), name, formula, state, shape, problem))
        return rows

    def __repr__(self) -> str:
        def count(n: int, word: str) -> str:
            return f"{n} {word}" + ("" if n == 1 else "s")
        head = (f"Kernel: {count(len(self), 'step')}, "
                f"{count(len(self.catalog.tools), 'tool')} (+ built-ins), "
                f"{count(len(self.workflow.resources), 'resource')}")
        rows = self._rows()
        if not rows:
            return head
        titles = ("#", "step", "formula", "state", "shape", "problem")
        widths = [max(len(t), *(len(r[i]) for r in rows)) for i, t in enumerate(titles)]
        widths[-1] = len(titles[-1])                # the last column isn't padded
        def line(cells: tuple[str, ...]) -> str:
            return "  ".join(c.ljust(w) for c, w in zip(cells, widths)).rstrip()
        return "\n".join([head, line(titles), *(line(r) for r in rows)])

    def _repr_html_(self) -> str:
        head = html.escape(repr(self).splitlines()[0])
        titles = ("#", "step", "formula", "state", "shape", "problem")
        cells = "".join(
            "<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>"
            for r in self._rows())
        return (f"<p>{head}</p><table><thead><tr>"
                + "".join(f"<th>{t}</th>" for t in titles)
                + f"</tr></thead><tbody>{cells}</tbody></table>")
