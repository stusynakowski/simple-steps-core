"""Everything recorded about a step (direction.md §2, the tree's ``ledger``
box): its changes and outputs in order (``history``), the workflow's
(``workflow_history``), the tables ``w["f"].data.ledger`` reads them as,
and the undo chains, a step's and the workflow's (D44, D49, D63).

Nothing here keeps a value: the store does (D44's commitment 4)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:                               # the language stays pandas-free:
    import pandas as pd                         # the tables import it when read


class Chain:
    """One undo chain: changes in the order made, the latest ones undone
    counted from the end. A new change ends any redo; past *limit* the
    oldest falls off, as in a spreadsheet (D49). What a change holds, and
    how it is undone, is the owner's: a step's sheets (the kernel), the
    workflow's actions (the workflow)."""

    def __init__(self) -> None:
        self._changes: list[Any] = []
        self._stamps: list[int] = []                 # the action each change was part of (k.undo)
        self._undone = 0

    def add(self, change: Any, limit: int, stamp: int = 0) -> bool:
        """*change* kept as the latest, part of action *stamp*; whether the
        oldest fell off."""
        if self._undone:
            del self._changes[len(self._changes) - self._undone:]
            del self._stamps[len(self._stamps) - self._undone:]
            self._undone = 0
        self._changes.append(change)
        self._stamps.append(stamp)
        if len(self._changes) <= limit:
            return False
        del self._changes[:len(self._changes) - limit]
        del self._stamps[:len(self._stamps) - limit]
        return True

    def top(self) -> int | None:
        """The action of the latest change not yet undone; None if none."""
        i = len(self._changes) - 1 - self._undone
        return self._stamps[i] if i >= 0 else None

    def undo(self, apply: Callable[[Any], bool]) -> bool:
        """The latest change not yet undone, given to *apply*; counted
        undone when *apply* says it was. Whether it was."""
        if self._undone >= len(self._changes):
            return False
        if not apply(self._changes[len(self._changes) - 1 - self._undone]):
            return False
        self._undone += 1
        return True

    def redo(self, apply: Callable[[Any], bool]) -> bool:
        """The latest change undone, given to *apply*; counted done again
        when *apply* says it was. Whether it was."""
        if not self._undone:
            return False
        if not apply(self._changes[len(self._changes) - self._undone]):
            return False
        self._undone -= 1
        return True

    def copy(self) -> "Chain":
        out = Chain()
        out._changes, out._stamps, out._undone = list(self._changes), list(self._stamps), self._undone
        return out

    def __iter__(self):
        return iter(self._changes)

    def __len__(self) -> int:
        return len(self._changes)



class Ledger:
    """``w["f"].data.ledger``: everything about a step's data, as tables
    (reference.md §Ledger), each a DataFrame, narrowed as the data is. Read
    from where each thing is kept today: the workflow's log, the kernel's
    runs and the output's cells (direction.md piece 5; one object owning
    them is piece 9)."""

    def __init__(self, data: Any) -> None:  # a data.Data
        self._data = data

    # ── where it reads from ─────────────────────────────────────────────────
    @property
    def _name(self) -> str:
        return self._data._step.step

    @property
    def _kernel(self) -> Any:
        return self._data._step.of._reader()

    def _records(self) -> list:
        """This step's runs, by its identity, a rename's copy folded into the
        run it was filed from (D46), in the order they were made."""
        identity = self._data._step.of._step(self._name).identity
        return [r for r in self._kernel.store.all() if r.identity == identity and r.copy_of is None]

    def _shown(self) -> Any:
        """The run the step shows now, if any (a rename's copy is shown as
        the run it was filed from)."""
        current = self._kernel._current(self._name) \
            if self._kernel._steps[self._name].expression is not None else None
        return current

    def _is_current(self, r: Any, shown: Any) -> bool:
        return shown is not None and (r.run_key == shown.run_key or r.run_key == shown.copy_of)

    # ── the tables ──────────────────────────────────────────────────────────
    @property
    def runs(self) -> pd.DataFrame:
        """One row per run, and the staged plan when nothing current is shown:
        run, current, stale because, when, took, rows, known, failed, blocked."""
        import pandas as pd
        import datetime
        k, name, shown = self._kernel, self._name, self._shown()
        records = self._records()
        rows = []
        for i, r in enumerate(records):
            states = Counter(s.state for s in r.output.states.values())
            cells = len(r.output) * len(r.output.names)
            current = self._is_current(r, shown)
            if current:
                because = None
            elif i == len(records) - 1:
                because = "the last run was cancelled" if r.cancelled else k._why_stale(name, r)
            else:
                because = "a later run replaced it"
            rows.append((r.run_key[:12], current, because,
                         None if r.at is None else datetime.datetime.fromtimestamp(r.at),
                         r.took, r.calls, len(r.output),
                         cells - sum(n for s, n in states.items() if s != "known"),
                         states.get("failed", 0), states.get("blocked", 0)))
        if shown is None:
            status = self._data._step.status
            rows.append(("plan", False, status.why if status == "stale" else None,
                         None, None, None, None, None, None, None))
        out = pd.DataFrame(rows, columns=["run", "current", "stale because", "when", "took", "calls",
                                          "rows", "known", "failed", "blocked"])
        return out.astype({c: "Int64" for c in ("calls", "rows", "known", "failed", "blocked")})

    @property
    def read(self) -> pd.DataFrame:
        """One row per step a run read: run, step, version, changed since
        (whether that step's data is different now)."""
        import pandas as pd
        k = self._kernel
        now = dict(k._input_versions(self._name) or ()) \
            if k._steps[self._name].expression is not None else {}
        rows = [(r.run_key[:12], s, v[:12], (now[s] != v) if s in now else None)
                for r in self._records() for s, v in r.inputs]
        return pd.DataFrame(rows, columns=["run", "step", "version", "changed since"])

    @property
    def columns(self) -> pd.DataFrame:
        """One row per column: column, type, certainty (declared, observed,
        unknown), why, made (by the step, or kept from an input), from (the
        input columns its cells came from)."""
        import pandas as pd
        from .table import CellId
        v = self._data._view()
        t = v._table if v._has_output else None
        rows = []
        for c in v.columns:
            sources: list[str] = []
            if t is not None and c.name in t.names:
                cid = t.column_id(c.name)
                seen = set()
                for r in v._ids:
                    for src in t.came_from(CellId(t.id, r, cid)):
                        label = v._input(src)[0]
                        step_col = label.split("[")[0] + "." + label.rsplit(".", 1)[-1]
                        if step_col not in seen:
                            seen.add(step_col)
                            sources.append(step_col)
            made = None if t is None else (
                "kept" if sources and all(s.rsplit(".", 1)[-1] == c.name for s in sources)
                and c.name != self._name else "made")
            rows.append((c.name, getattr(c.type, "__name__", None if c.type is None else str(c.type)),
                         c.certainty, "not known until it runs" if c.type is None else None,
                         made, tuple(sources)))
        return pd.DataFrame(rows, columns=["column", "type", "certainty", "why", "made", "from"])

    @property
    def rows(self) -> pd.DataFrame:
        """One row per row of the selection: row, exists (yes, maybe), from
        (the input rows its cells came from)."""
        import pandas as pd
        from .table import CellId
        v = self._data._view()
        if not v._has_output:
            planned = v._planned_positions() or []
            return pd.DataFrame([(i, "yes", ()) for i in range(len(planned))],
                                columns=["row", "exists", "from"])
        t, out = v._table, []
        for i, r in enumerate(v._ids):
            states, sources = [], []
            for n in v._names:
                cid = CellId(t.id, r, t.column_id(n))
                states.append(t.state(cid).state)
                for src in t.came_from(cid):
                    row = v._input(src)[0].rsplit(".", 1)[0]
                    if row not in sources:
                        sources.append(row)
            out.append((i, "maybe" if "maybe" in states else "yes", tuple(sources)))
        return pd.DataFrame(out, columns=["row", "exists", "from"])

    @property
    def calls(self) -> pd.DataFrame:
        """One row per call of the tool, in the selection: call, reads (the
        input cells), outcome, why. A step called once per row has a call
        per row; a step called once, one. Attempts and time per call aren't
        recorded yet (None)."""
        import pandas as pd
        from .table import CellId
        v = self._data._view()
        if not v._has_output:
            return pd.DataFrame([], columns=["call", "reads", "outcome", "why", "attempts", "took"])
        e = self._kernel._expression(self._name)
        once = e is None or any(m.cls == "calls" and m.word != "each_row" for m in e.modifiers)
        t, groups = v._table, []
        for i, r in enumerate(v._ids):
            cells = [CellId(t.id, r, t.column_id(n)) for n in v._names]
            groups.append((i, cells))
        if once:
            groups = [(0, [c for _, cs in groups for c in cs])]
        rank = {"failed": 4, "blocked": 3, "maybe": 2, "pending": 1, "known": 0, "absent": 0}
        out = []
        for i, cells in groups:
            states = [t.state(c) for c in cells]
            worst = max(states, key=lambda s: rank.get(s.state, 5), default=None)
            reads: list[str] = []
            for c in cells:
                for src in t.came_from(c):
                    label = v._input(src)[0]
                    if label not in reads:
                        reads.append(label)
            outcome = None if worst is None else ("ok" if worst.state in ("known", "absent")
                                                  else worst.state)
            out.append((i, tuple(reads), outcome, None if worst is None else worst.reason,
                        None, None))
        return pd.DataFrame(out, columns=["call", "reads", "outcome", "why", "attempts", "took"])

    @property
    def cells(self) -> pd.DataFrame:
        """One row per cell of the selection that isn't simply known: row,
        column, state, why."""
        import pandas as pd
        grid = self._data._view().grid
        out = []
        if grid is not None:
            for c in grid.columns:
                for i, s in enumerate(grid[c].tolist()):
                    if s != "known":
                        out.append((i, c, s, self._data.cell(i, c).why))
        return pd.DataFrame(out, columns=["row", "column", "state", "why"])

    @property
    def history(self) -> pd.DataFrame:
        """What happened to the step, in order (``f.history`` as a table):
        kind, version, detail, run, current."""
        import pandas as pd
        events = history(self._data._step.of, self._name)
        out = pd.DataFrame([(e.kind, e.version, e.detail, e.run_key, e.current) for e in events],
                           columns=["kind", "version", "detail", "run", "current"])
        return out.astype({"version": "Int64"})

    def __repr__(self) -> str:
        return (f"{self._name}'s ledger: runs, read, columns, rows, calls, cells, history "
                f"(each a DataFrame)")


@dataclass(frozen=True)
class Event:
    """One thing that happened to a step: an edit (``kind`` set, edit,
    rename, …, from the log) or an output kept (``kind`` "output", from
    the store: its run key, what it read, whether it is the current one)."""

    kind: str
    version: int | None
    detail: str
    run_key: str | None = None
    current: bool = False


#: changes shown as the call that made them, not the step's text then
_ACTIONS = ("rename", "remove", "move", "notes", "undo", "redo", "clear", "refresh")


def history(workflow: Any, name: str) -> tuple[Event, ...]:
    """What happened to a step, in order: each change to it and each output
    its kernel keeps for it, by its identity, so under every name it had
    (D44, D46). An output comes after the change it was made at."""
    identity = workflow._step(name).identity
    events = [((e.version, 0), Event(e.kind, e.version,
                                     e.written if e.kind in _ACTIONS else (e.canonical or e.written or "")))
              for e in workflow._log if e.identity == identity]
    own = workflow._own
    if own is not None:
        key = own._run_key(name) if own._steps[name].expression is not None else None
        records = [r for r in own.store.all() if r.identity == identity]
        # a rename's copy is the run it was filed from, under its new name: one output
        shows = {r.copy_of for r in records if r.copy_of is not None and r.run_key == key}
        for i, r in enumerate(records):
            if r.copy_of is None:
                read = ", ".join(f"{s}@{v[:8]}" for s, v in r.inputs)
                events.append(((r.version, 1, i), Event(
                    "output", None, f"{len(r.output)} rows; read {read or 'nothing'}"
                    + (" (cancelled)" if r.cancelled else ""), r.run_key[:12],
                    r.run_key == key or r.run_key in shows)))
        reused = own._current(name) if key is not None else None
        if reused is not None and reused.identity != identity:   # the same work, done by another step
            read = ", ".join(f"{s}@{v[:8]}" for s, v in reused.inputs)
            events.append(((workflow.version, 2), Event(
                "output", None, f"{len(reused.output)} rows; read {read or 'nothing'} "
                f"(reused: made by {reused.identity}, the same expression and inputs)",
                reused.run_key[:12], True)))
    out = [e for _, e in sorted(events, key=lambda kv: kv[0])]
    return tuple(out)


def workflow_history(workflow: Any) -> pd.DataFrame:
    """``w.history``: every change and every run, in order, as a table."""
    import pandas as pd
    import datetime
    named = {s.identity: n for n, s in workflow._steps.items()}
    rows = []
    for e in workflow._log:
        detail = e.written if e.kind in _ACTIONS else (e.canonical or e.written or "")
        rows.append(((e.version, 0), (e.version, e.kind, named.get(e.identity, e.step) or None,
                                      detail, e.written, e.said, e.by,
                                      datetime.datetime.fromtimestamp(e.at), None, None)))
    own = workflow._own
    if own is not None:
        shown = {}
        for n, st in workflow._steps.items():
            cur = own._current(n) if st.expression is not None else None
            if cur is not None:
                shown[st.identity] = {cur.run_key, cur.copy_of}
        for i, r in enumerate(own.store.all()):
            if r.copy_of is not None:
                continue
            read = ", ".join(f"{s}@{v[:8]}" for s, v in r.inputs)
            rows.append(((r.version, 1, i), (
                None, "output", named.get(r.identity, r.identity),
                f"{len(r.output)} rows; read {read or 'nothing'}"
                + (" (cancelled)" if r.cancelled else ""), None, (), None,
                None if r.at is None else datetime.datetime.fromtimestamp(r.at),
                r.run_key[:12], r.run_key in shown.get(r.identity, ()))))
    out = pd.DataFrame([row for _, row in sorted(rows, key=lambda kv: kv[0])],
                       columns=["version", "kind", "step", "detail", "written", "said", "by",
                                "when", "run", "current"])
    return out.astype({"version": "Int64"})
