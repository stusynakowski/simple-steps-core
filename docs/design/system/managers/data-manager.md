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
| parameters | `memory`, `disk`, `depth`, `inline`, `measure` |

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

## Rules

- Small in place, big on disk (`inline`).
- Past `memory`: oldest frames' values to disk. Past `disk`: least recently used re-makeable frames dropped. `depth`: a backstop.
- Never drops: what's shown, what a run is reading, what can't be re-made.
- Budgets in bytes, from: the workflow → the kernel manager's share → env vars → measured (the container's cgroup first).
- Big values handed out read-only; uncompressed arrays memory-mapped.

## Today

None: `MemoryStore` holds each run's whole table in memory. Content hash only
for files (`kernel.py`) and arrays when saving.

## Open

DM1–DM5, MQ1–MQ7, OS1–OS8, OQ1–OQ3, HQ1–HQ2.
