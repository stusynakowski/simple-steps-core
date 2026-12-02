# Notify (service)

**Does:** carries "I changed" from a ledger to the ledgers that read it, and
events out to whoever listens.
**Owns:** who reads whom; who's listening.

## Interacts with

| With | Way | What |
|---|---|---|
| [ledger](../objects/ledger.md)s | ← / → | "I changed", "my status changed" / "your input changed" |
| the [workflow](../objects/workflow.md) | ← | renames, removals, resource changes |
| [lineage](../objects/lineage.md) | → | who reads whom, for forward traces |
| you, the app | → | events: status changed, cells filled |
| [handle](handle.md) | ← | events to deliver to subscribers |
| [resource](../objects/resource.md)s | ← | "db changed": its readers become stale |

## Rules

- Carries messages; never decides what they mean.

## Today

`kernel._changed`, partly. Events to clients: phase 6.
