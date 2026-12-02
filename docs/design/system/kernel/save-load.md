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

## Rules

- On load, a run started and never ended is ended as cancelled, "interrupted".
- Secrets are saved by name only.

## Today

Built: `kernel.save`, `Kernel.load`, the report of what couldn't be kept.
