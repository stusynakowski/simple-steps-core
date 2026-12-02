# Lineage

**Is:** where cells came from (and went), link by link, back to the
sources. **What `trace` builds; never stored.**
**Part of:** nothing: made on request from ledgers, like a view.

**Made from:**

| Source | Gives |
|---|---|
| each step's [expression](expression.md) | the rule of each component (1 : 1, reduction, expansion, filter, combine, reorder) |
| each [run](run.md)'s row facts | the specifics the tool (and the inputs) decided |
| each run's read | the exact version of each input, so a link never follows an input as it is now |
| hashes | whether the value at each link is still the one used |

| A lineage row | |
|---|---|
| cell → from step, row, column | the link |
| value then, version | what it was |
| component, rule | how it was made |
| check | verified · differs · can't be checked |

## Interacts with

| With | Way | What |
|---|---|---|
| a [reference](reference.md) | ← | `wf["f"][3]["z"].trace()`, `depth=`, `forward=True` |
| [ledger](ledger.md)s | → | runs, reads, row facts, frames |
| [data manager](../managers/data-manager.md) | → | values and their hashes, to show and check |
| [notify](../kernel/notify.md) | → | who reads whom, for forward traces |
| [expression](expression.md)s | ← | each component's rule |
| [run](run.md)s | ← | read, row facts |

## Rules

TR1–TR7, H1–H5 (draft §17): a run's record stays while anything kept read
it; every link names a version; a stale step traces to what it came from;
traces end at a source; tracing is access; forward is the same rules
inverted; a tool never changes a value it's given.

## Today

`Lineage.came_from` (`canonical/table.py`): row facts and column scopes,
backward only. Forward, hash checks, a lineage table: target.

## Open

TQ1–TQ4, HQ1–HQ4.
