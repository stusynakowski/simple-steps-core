# Resource

**Is:** something tools use (a database, a model, a folder), as the
workflow defines it. Outside the steps; many steps may refer to one.
**Part of:** the [workflow](workflow.md); its definition is an entry in the
workflow's ledger.

| Holds | |
|---|---|
| definition | name, type (`@simple_step_resource`), settings, secrets by `env` name |
| status | defined · ready · failed (and why), kept by the workflow's ledger |

**Never holds:** the live object (the [resource manager](../managers/resource-manager.md)'s); a secret's value.

## Interacts with

| With | Way | What |
|---|---|---|
| you | ← | `wf.define("db", ClinicalDB, url=…, api_key=env("DB_KEY"))` |
| [resource manager](../managers/resource-manager.md) | → / ← | built from its definition / "built", "failed: why" |
| [notify](../kernel/notify.md) | → | "db changed": steps reading it become stale |
| [expression](expression.md)s | ← | referred to as `res["db"]` |

## Kinds

resource **type**, resource **definition**, **live** resource, **ready-made**
resource (`Loaded(…)`, shared, locked: D24–D29).

## Today

Built: `w.define`, `env()`, `Loaded`, built on first use, saved by name.

## Open

OM12 (define further), OM31 (status).
