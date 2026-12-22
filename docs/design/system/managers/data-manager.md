# Data manager

**Is:** the workflow's memory for values. Addresses point to cells:
`(run, cell)`. A small value sits in its slot; a big one is written to disk
in the workflow's folder and the slot points to it.
**Part of:** the [workflow](../objects/workflow.md) (to confirm, OM24).

| Owns | |
|---|---|
| slots | per run, per column: each a small value, or a pointer to disk |
| on disk | big values by content hash; columns of old frames moved out of memory; your files only referred to (path + hash) |
| the counter | the size of everything in memory, per frame, step and workflow |
| parameters | `memory`, `disk`, `depth`, `inline`, `measure`, `memory_only_below`, `disk_above` |

**Never knows:** what a value means: steps, history, lineage.

## Interacts with

| With | Way | What |
|---|---|---|
| the runner ([run](../kernel/run.md)) | ↔ | stores results, gives addresses; serves inputs at pinned versions |
| [ledger](../objects/ledger.md)s | ↔ | fetch for the sheet; pin what a run reads / "I moved or dropped this" |
| [lineage](../objects/lineage.md) | → | values and hashes, to show and check |
| [save/load](../kernel/save-load.md) | ↔ | its index and folder |
| the app's kernel manager, env vars | ← | its budgets |
| [reference](../objects/reference.md)s | ← | a pick resolved to a block reads values |
| [run](../objects/run.md) records | ← | hold the addresses of their values |
| the [sheet](../objects/sheet.md) | → | values for the cells shown |
| the [workflow](../objects/workflow.md) | ← | its parameters, set on the workflow |

## Three tiers, per frame (object-model.md §18.8, measured)

| Tier | A frame is | Where it lives |
|---|---|---|
| **memory** | under `memory_only_below` (~10 MB) | memory only; to disk only on a session save |
| **memory, backed by disk** | up to `disk_above` × the memory budget (0.1) | memory while used, written to disk in the background after its run: dropped from memory for free |
| **disk** | above that | written in chunks as made, never whole in memory; read by page (~3 ms per 1,000 rows at any size) |

Evidence: `docs/design/grid-probes/disk_tiers.py`.

## Rules

- Small in place, big on disk (`inline`).
- Past `memory`: oldest frames' values to disk. Past `disk`: least recently used re-makeable frames dropped. `depth`: a backstop.
- Never drops: what's shown, what a run is reading, what can't be re-made.
- Budgets in bytes, from: the workflow → the kernel manager's share → env vars → measured (the container's cgroup first).
- Big values handed out read-only; uncompressed arrays memory-mapped.

## Today

D74 (2026-12-22): `Kernel(folder=…)` writes each output and the workflow to
the folder as it goes, only what's new, and `Kernel.open` carries on with it
(built: in the background, a writer per kernel, `k.flush()` waits). Big cells (built):
in a folder, every image and chart and any keepable value over `inline`
(1 MB) is written once to `media/` by its content and the slot holds a
`Stored` handle (`canonical/stored.py`), read when a call needs it. Still in
memory: each run's table of small values and handles (`MemoryStore`).
`depth` (built): each step keeps its current run and its latest `undo_limit` runs. The byte budgets (`memory`, `disk`) are still to come. Content hash today
only for files (`kernel.py`) and arrays when saving.

## Open

DM1–DM5, MQ1–MQ7, OS1–OS8, OQ1–OQ3, HQ1–HQ2.
