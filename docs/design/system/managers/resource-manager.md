# Resource manager

**Is:** keeps the live objects for the workflow's resources: built from a
definition on first use, handed to tools.
**Part of:** the [workflow](../objects/workflow.md) (to confirm, OM24).

| Owns | |
|---|---|
| live resources | one per resource per kernel; shared ones (`Loaded(…, shared=True)`) built once for every kernel |

**Never knows:** which steps use them; secrets beyond building (read from `env` then).

## Interacts with

| With | Way | What |
|---|---|---|
| the runner ([run](../kernel/run.md)) | ← | "the live object for db" |
| a [resource](../objects/resource.md) | ← / → | its definition / "built", "failed: why" (to the workflow's ledger) |
| [exploring](../exploring.md) | ← | check it connects; browse it |

## Today

Built: `resources.py`, `kernel.resource`, built on first use (D6, D26).
