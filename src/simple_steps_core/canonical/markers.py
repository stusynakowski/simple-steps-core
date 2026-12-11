"""What a cell of a sheet shows when it has no value to show (reference.md
§Markers). Each is a small object, never text, so a value that happens to
be the word ``"pending"`` is never mistaken for one. Equal by kind and why."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Marker:
    """A cell with no value to show; ``why`` when there is one."""

    why: str | None = None

    def __repr__(self) -> str:                      # what the sheet shows
        return self._shown()

    def _shown(self) -> str:
        raise NotImplementedError


class Pending(Marker):
    """A value will be here when the step runs."""

    def _shown(self) -> str:
        return "· pending"


class Maybe(Marker):
    """This row may not exist."""

    def _shown(self) -> str:
        return "~ maybe"


class Failed(Marker):
    """The function failed for this cell."""

    def _shown(self) -> str:
        return f"✗ {self.why}" if self.why else "✗ failed"


class Blocked(Marker):
    """A cell this one needs failed."""

    def _shown(self) -> str:
        return "· blocked"


class Unknown(Marker):
    """Not known until the step runs (or, for an invalid cell, why not)."""

    def _shown(self) -> str:
        return "?"


class Gap(Marker):
    """No value at all."""

    def _shown(self) -> str:
        return ""


#: a cell's state (table.CELL_STATES) → the marker its sheet shows; known shows its value
FOR_STATE = {"pending": Pending, "maybe": Maybe, "failed": Failed, "blocked": Blocked,
             "absent": Gap, "invalid": Unknown}


def marker(state: str, why: str | None = None) -> Marker:
    return FOR_STATE[state](why)
