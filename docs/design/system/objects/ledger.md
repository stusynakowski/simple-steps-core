# Ledger

**Is:** a step's manager: it records every change, keeps the status,
presents the sheet, and asks the services to act. One per step.
**Part of:** a step's data.

| Owns (stored) | |
|---|---|
| history | every entry, in order, only added to: kind, content, who, when, where it left the cursor |
| runs | every [run](run.md) kept, by run key |
| frame stack | frames `(expression, run key or plan)`, newest on top; undone frames kept; bounded |
| status | the step's, kept current by every message it gets |

**Works out:** the pointer (= the cursor into the frame stack); the plan
(from [plan](../kernel/plan.md)); the sheet ([view](sheet.md)).
**Never knows:** values (only addresses); other steps' insides (only what its
runs read, pinned).

## Interacts with

| With | Way | What |
|---|---|---|
| its [step](step.md) | ← | every request |
| [parse](../kernel/parse.md), [plan](../kernel/plan.md) | → | open and plan an expression |
| [run](../kernel/run.md) | → / ← | "run me", "cancel me" / queued, started, each call's outcome, ended |
| [notify](../kernel/notify.md) | → / ← | "I changed", "my status changed" / "your input changed" |
| other ledgers (through the workflow) | ← | "your version? your grid?" |
| [data manager](../managers/data-manager.md) | → / ← | fetch values to present; pin what a run reads / "I moved or dropped this" |
| [sheet](sheet.md) | → | makes it: the frame under the cursor, laid out |
| [lineage](lineage.md) | → | its runs' reads, row facts and hashes, for `trace` |
| [save/load](../kernel/save-load.md) | ↔ | its history and runs, saved and loaded |
| [reference](reference.md)s | ← | resolved against its grid and the frame under its cursor |
| its [run](run.md)s | ↔ | kept by key; pointed to by frames |
| [section](section.md)s | → | its status, for the section's |
| the [workflow](workflow.md) | ↔ | the name it reports; other ledgers reached through it |

## How it keeps the status

| It gets | Status |
|---|---|
| expression set: no problems / problems | staged / invalid |
| an input changed (one its shown run read) | stale |
| queued, started | queued, running |
| ended: completed (any cell failed or blocked → failed) | completed / failed |
| ended: cancelled / refused | stale / invalid |
| clear / undo / redo | from the frame under the cursor |

Apart from queued and running, the kept status always equals what history
and runs give from scratch: a test.

## The frame stack

| Action | Stack | Cursor |
|---|---|---|
| set expression, run, refresh, clear | push a frame | top |
| undo / redo | unchanged | down / up |
| a push past the limit | drop the least recently used frame | — |

Never dropped: the frame under the cursor; values that can't be re-made.

## Today

**Split**: the workflow's `_steps` and `_log`, the kernel's `store`, `_plans`,
`_refused`. One ledger per step, the stack, undo: target (plan piece 1).

## Open

OM25–OM28, OM53, SQ1–SQ3, OM54 (its methods).
