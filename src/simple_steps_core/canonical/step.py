"""A step (direction.md §2, the tree's ``steps`` box): ``w["f"]``, an
identity with a name as its label, notes, an expression (what it does) and
a status (how it is now); its data and ledger are data.py's and ledger.py's.
Each member is read off the workflow and its kernel when asked, never kept."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .components import Pick


class Expression:
    """``w["f"].expression``: what a step does. ``.written`` what you wrote,
    ``.text`` the canonical form (what printing it shows), ``.said`` how one
    became the other, ``.tool``, ``.modifiers``, ``.arguments`` (each
    parameter and what it is given) and ``.reads`` (the steps it reads).
    Assign it to copy it: ``w["g"] = w["f"].expression``."""

    def __init__(self, step: str, canonical: Any, text: str | None, written: str | None,
                 said: tuple[str, ...], reads: tuple[str, ...]) -> None:
        self.step, self._canonical = step, canonical
        self.text, self.written, self.said, self.reads = text, written, tuple(said), tuple(reads)

    @property
    def tool(self) -> Any:
        return getattr(self._canonical, "tool", None)

    @property
    def modifiers(self) -> tuple:
        return tuple(getattr(self._canonical, "modifiers", ()))

    @property
    def arguments(self) -> dict:
        return dict(getattr(self._canonical, "bindings", ()))

    def __str__(self) -> str:
        return self.text or ""

    def __repr__(self) -> str:
        return self.text if self.text is not None else f"{self.step}: no expression (an empty step)"


class Status(str):
    """``w["f"].status``: how a step is, one word (staged, completed, failed,
    stale, invalid) that compares equal to itself, with ``.why``,
    ``.problems`` (why it can't run) and ``.warnings`` (what to look at)."""

    step: str
    why: str | None
    problems: tuple
    warnings: tuple

    def __new__(cls, step: str, word: str, why: str | None = None,
                problems: tuple = (), warnings: tuple = ()) -> "Status":
        s = super().__new__(cls, word)
        s.step, s.why, s.problems, s.warnings = step, why, tuple(problems), tuple(warnings)
        return s

    @classmethod
    def of(cls, kernel: Any, step: str) -> "Status":
        return kernel._state(step)

    def __repr__(self) -> str:
        head = f"{self.step}: {str(self)}" + (f" — {self.why}" if self.why else "")
        return head + "".join(f"\n  {p}" for p in self.problems)



@dataclass(frozen=True)
class Step(Pick):
    """``w["f"]``: a step of its workflow (D31, D39; step.md), and a pick of
    it (D32): inside an expression, the reference to its cells; asked
    anything, the step. One member per concern, each read when asked:
    ``.expression`` what it does, ``.status`` how it is now, ``.data``
    the values it made, ``.history`` what happened to it, and ``.run()``.
    Narrowed, ``w["f"][0:2]["x"]``, it is still the step, for those cells."""

    def __setitem__(self, part: Any, value: Any) -> None:
        """``w["p"][row]["column"] = value``: one cell of a data step set, as
        a step reads it (owner, 2026-12-22); its undo takes it back. A
        computed step's cells are refused, saying how to change them."""
        rows = self.rows
        if not (isinstance(part, str) and isinstance(rows, int) and not isinstance(rows, bool)
                and self.columns is None):
            raise TypeError(f'one cell is set as w["{self.step}"][row]["column"] = value')
        self.of.set_cell(self.step, rows, part, value)

    def run(self, only: str | None = None, *, wait: bool = True) -> Any:
        """Run what it reads that isn't current, then it (unless its current
        output is kept already); its status after. ``only="failed"``: its
        failed cells, caught or blocked ones too, called again, every other
        cell kept; nothing if it has none (plan.md piece 10). ``wait=False``:
        in the background, a job at once (phase 7; ``w.run`` says more)."""
        if only not in (None, "failed"):
            raise ValueError(f'run(only=…) takes "failed", not {only!r}')
        k = self.of.kernel
        if not wait:                                     # in the background (phase 7): a job
            identity, w = self.identity, self.of        # by identity: a rename while queued is fine

            def work() -> Any:
                name = k._name_of(identity)
                if name is None:
                    raise KeyError(f"step {identity} was removed before its job started")
                return w[name].run(only)
            return k._jobs.submit(work, identity)
        identity = self.identity
        with k._one_run(), k._writes_held():             # one action, what it reads too (k.undo)
            if only is None:
                st = k._run(self.step)
            else:
                st = k._run_failed(self.step)
        name = k._name_of(identity)                      # renamed or removed while it ran (phase 7)
        return st if name is None else self.of[name].status

    def clear(self) -> Any:
        """Hide every output kept for it, and drop any refusal kept from
        running it; run nothing. It is staged again, its readers stale; undo
        shows what it hid (D44). The whole step's, whatever the selection.
        Its status after."""
        with self.of.kernel._writes_held():
            self.of.kernel._clear(self.step)
        return self.status

    def refresh(self) -> Any:
        """Clear it, then run it: the tool is called again even though nothing
        in its recipe changed (a source whose world changed: a database, an
        API, a file replaced in place; a tool that isn't deterministic).
        Its status after."""
        with self.of.kernel._one_run(), self.of.kernel._writes_held():
            self.of.kernel._refresh(self.step)
        return self.status

    def undo(self) -> Any:
        """The sheet as it was before its latest change not yet undone (D44):
        an expression set, data edited, a run, a refresh, a clear. A run
        undone stays kept: redo shows it again, nothing re-run. With nothing
        to undo, nothing happens (D56). Its status after."""
        with self.of.kernel._lock:
            self.of.kernel._undo(self.step)
        return self.status

    def redo(self) -> Any:
        """The latest change undone, applied again, until a new change; with
        nothing to redo, nothing happens. Its status after."""
        with self.of.kernel._lock:
            self.of.kernel._redo(self.step)
        return self.status

    @property
    def name(self) -> str:
        """The step's name: the label its identity goes by (D44); ``wf[name]``
        in an expression, the key in the workflow. Changed by ``w.rename``."""
        return self.step

    @property
    def identity(self) -> str:
        """The step itself (D44): given when it was added, never reused, the
        same through every rename. Its history and runs are filed by it."""
        return self.of._step(self.step).identity

    @property
    def notes(self) -> str:
        """Your markdown about the step: saved with it, followed through a
        rename, never part of what it runs. Setting it is a recorded change."""
        return self.of._step(self.step).notes

    @property
    def expression(self) -> Any:
        """What the step does (step.Expression): as written, its canonical
        text, what was said opening it, its tool, modifiers and arguments,
        the steps it reads."""
        w, reader = self.of, self.of._reader()
        step = w._step(self.step)
        written = step.written                           # what it holds: an undo puts it back
        if step.refused is not None:                     # D52: what it holds is what was written
            written = step.refused[0]
        return Expression(self.step, reader._expression(self.step), reader._text(self.step),
                          written, w._said(self.step), tuple(reader._reads(step)))

    @property
    def status(self) -> Any:
        """How the step is now (step.Status): one word that compares equal to
        itself, with ``.why``, ``.problems`` and ``.warnings``."""
        with self.of._lock_now():                          # never read half-landed (phase 7)
            return Status.of(self.of._reader(), self.step)

    @property
    def data(self) -> Any:
        """What the step made, for this selection (data.Data): ``.sheet``,
        ``.block``, ``.cell(row, column)``, ``.where(state=…)``."""
        from .data import Data
        return Data(self)

    @property
    def history(self) -> tuple:
        """What happened to this step, in order: each change to it (the
        workflow's log) and each output kept for it (the kernel's store)."""
        from .ledger import history
        return history(self.of, self.step)


def _step_setattr(self: Step, attr: str, value: Any, _frozen=Step.__setattr__) -> None:
    """``w["f"].notes = …`` is a change to the step; every other attribute
    of a step handle stays read-only (it's an address)."""
    if attr == "notes":
        self.of._set_notes(self.step, value)
    else:
        _frozen(self, attr, value)


Step.__setattr__ = _step_setattr       # a frozen dataclass can't define its own
