# Section

**Is:** consecutive steps, run and shown as one. Not a reference; in no run key.
**Part of:** the [workflow](workflow.md); recorded in its ledger.

| Holds | Works out |
|---|---|
| name, first and last step | its steps; its status (the worst of them) |

## Interacts with

| With | Way | What |
|---|---|---|
| you | ← | `wf.section(…)`, `wf.sections["clean"].run()`, `.status` |
| [workflow](workflow.md) | ↔ | kept valid through insert, move, remove, rename |
| [run](../kernel/run.md) | → | one job for its steps; inputs outside it read as they are (D7) |
| its steps' [ledger](ledger.md)s | ← | their statuses |

## Today

Built: `w.section`, `k.run_section`, `k.section_state`. Proposed: a `Section` object.
