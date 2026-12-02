# Kernel

**Is:** the engine of one workflow: the services that do the work, and keep
no record of the objects. `k`; one per workflow (D33, D44).
**Part of:** nothing above it; the app's kernel manager may hold many.

| Owns | |
|---|---|
| the services | [parse](parse.md), [plan](plan.md), [run](run.md), [notify](notify.md), [save/load](save-load.md) |
| its workflow | made by it: `wf = Kernel(catalog).workflow` |

**Never knows:** what a step means; history; status (ledgers do).

## Interacts with

| With | Way | What |
|---|---|---|
| ledgers | ← / → | requests (open, plan, run, cancel) / reports |
| the [workflow](../objects/workflow.md) | → | made by it; holds it |
| the catalog | ← | tools, resource types, ready-made resources (shared, read-only, beside it) |
| the app's kernel manager | ← | made by it; given its share of memory and disk |
| you | ← | `k.jobs`, `k.save(…)`, `Kernel.load(…)` |
| [handle](handle.md) | ↔ | its one entry point: every message between components goes through it |

## Rules

- Services report; ledgers record (I6).
- Kernels are isolated: a run in one never waits for another.

## Today

`Kernel` (`canonical/kernel.py`): it holds the store, the live resources,
plans, refusals and running together. The split into services and managers: target.
