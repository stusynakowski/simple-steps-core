"""What the workflow shows of its steps together: what ``w.run()`` came to,
``w.check(…)``, and sections with their status."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

import pandas as pd

from .step import Status


class Ran:
    """What ``w.run()`` came to: each step's status, in order; a summary,
    and why for each that didn't complete (D50)."""

    def __init__(self, statuses: tuple) -> None:
        self.statuses = statuses

    def __getitem__(self, name: str) -> "Status":
        for s in self.statuses:
            if s.step == name:
                return s
        raise KeyError(f"no step {name!r} ran: the steps are {', '.join(s.step for s in self.statuses)}")

    @property
    def not_completed(self) -> tuple:
        return tuple(s for s in self.statuses if s != "completed")

    def __repr__(self) -> str:
        counts = Counter(str(s) for s in self.statuses)
        head = " · ".join(f"{n} {word}" for word, n in counts.items())
        return head + "".join(f"\n  {s.step}: {s}" + (f" — {s.why}" if s.why else "")
                              for s in self.not_completed)


@dataclass(frozen=True)
class Check:
    """``w.check(expression)``: what assigning it would give, nothing
    assigned: its expression, status and staged sheet."""

    expression: Any
    status: Any
    sheet: pd.DataFrame

    def __repr__(self) -> str:
        return f"{self.expression!r}\n{self.status!r}"


@dataclass(frozen=True)
class ProposalCheck:
    """``w.check_proposal(steps, remove)``: what the proposal would give,
    nothing kept: ``.order`` (the step names after it), ``.steps`` (each
    proposed step's ``Check``, by name), ``.problems`` (the proposal's own,
    as a whole), ``.ok`` (no problem, and no proposed step invalid)."""

    order: tuple
    steps: dict
    problems: tuple

    @property
    def ok(self) -> bool:
        return not self.problems and all(c.status != "invalid" for c in self.steps.values())

    def __repr__(self) -> str:
        lines = [f"{n}: {c.status!r}" for n, c in self.steps.items()]
        lines += [f"{p.condition}: {p.message}" for p in self.problems]
        return "\n".join(lines) or "an empty proposal"


class SectionStatus(Status):
    """A section read as one big step: its worst step's status (invalid,
    failed, stale, staged, completed), ``.needs_run`` (the steps that
    aren't completed), ``.ends_with`` (its last step, whose sheet is the
    section's)."""

    needs_run: tuple
    ends_with: str


class Section:
    """``w.sections["s"]``: consecutive steps run and shown as one (the
    app's M6): ``.steps``, ``.status``, ``.run()``."""

    _WORST = ("invalid", "failed", "stale", "staged", "completed")

    def __init__(self, workflow: Any, name: str) -> None:
        self._workflow, self.name = workflow, name

    @property
    def steps(self) -> tuple[str, ...]:
        sections = self._workflow._ordered_sections()
        if self.name not in sections:
            raise KeyError(f"no section {self.name!r}: the sections are "
                           f"{', '.join(sections) or 'none'}")
        return tuple(sections[self.name])

    @property
    def status(self) -> SectionStatus:
        reader = self._workflow._reader()
        members = self.steps
        each = {m: Status.of(reader, m) for m in members}
        word = next(s for s in self._WORST if s in {str(x) for x in each.values()})
        needs = tuple(m for m, s in each.items() if s != "completed")
        why = None if not needs else "; ".join(
            f"{m}: {each[m]}" + (f" — {each[m].why}" if each[m].why else "") for m in needs)
        out = SectionStatus(self.name, word, why)
        out.needs_run, out.ends_with = needs, members[-1]
        return out

    def run(self) -> "Ran":
        """Its steps, in order, and only them: an input outside it is read as
        it is, a stale one said; one that never ran stops its reader (D7).
        Carries on past a failure, as ``w.run()`` does (D50)."""
        states = self._workflow.kernel._run_section(self.name)      # what each run said
        return Ran(tuple(states.values()))

    def __repr__(self) -> str:
        return f"section {self.name!r}: {', '.join(self.steps)}"
