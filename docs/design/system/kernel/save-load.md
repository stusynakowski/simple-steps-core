# Save / load (service)

**Does:** the workflow to a folder and back: the recipe, the ledgers, the
managers' parameters; the data manager's files stay where they are.
**Owns:** nothing.

## Interacts with

| With | Way | What |
|---|---|---|
| the [workflow](../objects/workflow.md) | ↔ | saved, loaded |
| [ledger](../objects/ledger.md)s | ↔ | histories and runs |
| [data manager](../managers/data-manager.md) | ↔ | its index and folder |
| you | ← | `k.save(path)`, `Kernel.load(path, …)` |

## Two exports (proposed, OM28)

| Export | Holds |
|---|---|
| **workflow file** (`.json`) | the recipe only, made from the ledgers: steps, expressions, notes, sections, resource definitions; readable alone, runs nothing |
| **workflow session** (a folder) | everything: the workflow file, the ledgers, saved plans with their plan keys, the data manager's folder |

## Rules

- On load, a run started and never ended is ended as cancelled, "interrupted".
- Secrets are saved by name only.
- A saved plan is used on load only if its plan key still matches; otherwise it's planned again, and said (OM26).

## Today

Built: `kernel.save`, `Kernel.load`, the report of what couldn't be kept.
