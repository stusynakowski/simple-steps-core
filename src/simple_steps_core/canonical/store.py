"""The data manager (direction.md §2, the tree's ``data manager`` box):
outputs kept by run key, each a ``Record``. A store is a part that can be
swapped (hook 6): anything with these methods (``Store``); ``MemoryStore``
keeps every one in memory. A kernel with a folder also writes each one
there as it lands (D74, ``Kernel(folder=…)``; saving.py)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from .conditions import Problem
    from .table import Table


# ── the store (hook 6) ──────────────────────────────────────────────────────

@dataclass(frozen=True)
class Record:
    """One output in the store: the step's output for one run key, and what
    the key was made of (so a stale step can say why)."""

    run_key: str
    identity: str                              # the step's (D44), not its name: kept through a rename
    spec_id: str
    tool: str                                  # the tool's code, hashed
    inputs: tuple[tuple[str, str], ...]        # (step, data version) of each read
    output: Table
    warnings: tuple[str, ...] = ()
    problems: tuple[Problem, ...] = ()
    cancelled: bool = False
    version: int = 0                           # the workflow's version when it was made
    copy_of: str | None = None                 # a rename's copy (D46): the run key it was filed from
    at: float | None = None                    # when it ran (seconds since the epoch)
    serial: int = 0                            # its place in the order runs were kept (the kernel's)
    took: float | None = None                  # how long it ran, in seconds
    calls: int | None = None                   # the tool calls it made (D58: a reused cell makes none)


class Store(Protocol):
    """Where outputs are kept: anything with these three."""

    def get(self, run_key: str) -> Record | None: ...
    def put(self, record: Record) -> None: ...
    def latest(self, identity: str) -> Record | None: ...
    def all(self) -> Iterable[Record]: ...              # every output kept, in the order put
    def drop(self, identity: str) -> None: ...          # every output kept for a step, gone
    def forget(self, serials: set[int]) -> None: ...    # those runs, gone (undo's limit)


class MemoryStore:
    """Results kept in memory, every one of them (how many to keep is K22's)."""

    def __init__(self) -> None:
        self._by_key: dict[str, Record] = {}
        self._by_step: dict[str, list[Record]] = {}

    def get(self, run_key: str) -> Record | None:
        r = self._by_key.get(run_key)
        return None if r is None or r.cancelled else r

    def put(self, record: Record) -> None:
        if not record.cancelled:
            self._by_key[record.run_key] = record
        self._by_step.setdefault(record.identity, []).append(record)

    def latest(self, identity: str) -> Record | None:
        found = self._by_step.get(identity)
        return found[-1] if found else None

    def all(self) -> list[Record]:
        return [r for records in self._by_step.values() for r in records]

    def forget(self, serials: set[int]) -> None:
        """The runs with these serials, gone; a key keeps its latest other run."""
        for identity, records in list(self._by_step.items()):
            self._by_step[identity] = [r for r in records if r.serial not in serials]
        for key, r in list(self._by_key.items()):
            if r.serial in serials:
                rest = [x for x in self.all() if x.run_key == key and not x.cancelled]
                if rest:
                    self._by_key[key] = rest[-1]
                else:
                    del self._by_key[key]

    def drop(self, identity: str) -> None:
        for r in self._by_step.pop(identity, []):
            if self._by_key.get(r.run_key) is r:
                del self._by_key[r.run_key]
