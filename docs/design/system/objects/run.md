# Run

**Is:** one running of a step: what it read and what it made. Never changes
once it has ended.
**Part of:** a [ledger](ledger.md)'s runs, by run key.

| Holds | |
|---|---|
| key | a hash of what the step is and what it read |
| expression | which expression entry it ran |
| read | each input step → its version, and the hashes of the chunks it read |
| grid | rows (ids), columns (ids, names, types) |
| statuses | only the exceptions (failed, blocked, …); the rest known |
| row facts | for each output row, the input row(s), group or item it came from: what the tool decided, and what the inputs decided (for speed) |
| addresses | where its values are in the [data manager](../managers/data-manager.md) |
| outcome | completed · cancelled · refused |

**Never knows:** the values; what's presented.

## Interacts with

| With | Way | What |
|---|---|---|
| the runner ([run](../kernel/run.md)) | ← | filled in as calls finish |
| its [ledger](ledger.md) | ↔ | kept by key; pointed to by frames |
| [data manager](../managers/data-manager.md) | → | addresses of its values |
| [lineage](lineage.md) | → | read and row facts, for `trace` |

## Rules

- Stores rules and exceptions, never one entry per cell.
- Its record stays while anything kept read it, even when its values are dropped (TR1).

## Today

The store's `Record` (`canonical/kernel.py`): key, input versions, the output
table, warnings, problems, cancelled: built. Grid and values are merged in
`Table`; lineage holds row facts and column scopes together.

## Open

TQ1 (record input-decided facts?), HQ1–HQ4.
