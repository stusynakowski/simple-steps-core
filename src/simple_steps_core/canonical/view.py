"""What a step's handle shows besides its data (data.py) and its ledger
(ledger.py): its expression and status, and the workflow's sections and runs."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

import pandas as pd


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
        st = kernel._state(step)
        return cls(step, st.state, st.reason, st.problems, st.warnings)

    def __repr__(self) -> str:
        head = f"{self.step}: {str(self)}" + (f" — {self.why}" if self.why else "")
        return head + "".join(f"\n  {p}" for p in self.problems)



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
        return Ran(tuple(Status(m, st.state, st.reason, st.problems, st.warnings)
                         for m, st in states.items()))

    def __repr__(self) -> str:
        return f"section {self.name!r}: {', '.join(self.steps)}"
