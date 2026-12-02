# Workflow

**Is:** the steps in order, each reading only the steps before it (a DAG), with
their sections and resources. The front door for structure. Written `wf`.
**Part of:** its kernel (one kernel per workflow).

| Owns | |
|---|---|
| steps | name → identity, in order |
| sections | [section](section.md) |
| resources | [resource](resource.md) definitions, outside the steps |
| its ledger | the history of structure: add, remove, rename, move a step; sections; resources |
| the managers | the [data manager](../managers/data-manager.md) and the [resource manager](../managers/resource-manager.md) (to confirm, OM24) |

**Works out:** its status (the worst of its steps: invalid › failed › running ›
queued › stale › staged › completed); the recipe (each step's latest
expression and notes, in order).
**Never knows:** values; how a step runs.

## Interacts with

| With | Way | What |
|---|---|---|
| you | ← | `wf["f"] = …`, insert, remove, rename, move, section, define; `wf.undo()`, `wf.redo()`; `wf.status`, `wf.memory` |
| its ledger | → | records each structure change |
| [step](step.md) | → | creates one (a new identity); hands you `wf["f"]` |
| [ledger](ledger.md)s | ← | each step's status, to work out its own |
| [notify](../kernel/notify.md) | → | "p was renamed / removed", "db changed" |
| [parse](../kernel/parse.md) | → | rewriting references in expressions on a rename |
| [save/load](../kernel/save-load.md) | ↔ | saved and loaded whole: recipe, ledgers, managers' parameters |
| [data manager](../managers/data-manager.md) | → | its parameters (budgets), set on the workflow |
| [kernel](../kernel/kernel.md) | ← | made by it; one kernel per workflow |
| [section](section.md)s | ↔ | kept valid through insert, move, remove, rename |

## Rules

- A step reads only steps before it.
- Everything refers to a step's identity; a name is a label, rewritten in text on a rename.
- Its own undo never touches a step's data; a step's undo never touches the structure.

## Today

`Workflow` in `canonical/workflow.py`: steps, sections, insert, move, remove,
rename, define, `w.log`: built. Its own ledger as a stack with undo: target.
The managers are in the kernel today (`MemoryStore`, `kernel.resource`).

## Open

OM24 (managers in the workflow), OM27 (names in its ledger), OM28 (the recipe), OM29 (worst order), SQ3 (its own stack).
