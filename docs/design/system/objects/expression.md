# Expression

**Is:** what a step does: `tool[modifiers](arguments)`, stored in its
canonical form, fully explicit (D42).
*Explained from the ground up, with Excel beside it: [expression-explained.md](../expression-explained.md).*

**Part of:** a [step](step.md), recorded as an entry in its [ledger](ledger.md).

| Holds | |
|---|---|
| written | as you typed it |
| text | the canonical form |
| said | each choice made opening a shorthand |
| tool | the Python function: name, parameters, code version (hash) |
| modifiers | input · calls · execution (or run: OM3) · output |
| arguments | each `parameter = source`: a [reference](reference.md), a literal, a resource reference |

**Works out:** the steps it reads.
**Never knows:** data; runs; whether it's valid for a workflow (the plan says).

## Interacts with

| With | Way | What |
|---|---|---|
| [parse](../kernel/parse.md) | ← | made by it from what was written |
| [plan](../kernel/plan.md) | → | planned against its inputs' grids |
| the runner ([run](../kernel/run.md)) | → | its components tell the runner how to deliver, call and land |
| [lineage](lineage.md) | → | each component is a rule `trace` walks backwards |
| [reference](reference.md)s | ← | its arguments' sources |
| [resource](resource.md)s | ← | referred to as `res["db"]` |

## Rules

- Every way of writing it maps to one canonical form, deterministically (D38).
- Its components are rules for how input cells become output cells: 1 : 1, reduction, expansion, filter, combine, reorder.

## Today

`Expression`, `Modifier`, `Pick` in `canonical/components.py`; the reader and
printer: built. Open contradictions X1–X7 (the grid conventions, plan piece 3).

## Open

OM3 (`mod.run` → `mod.execution`?), OM14, OM15 (argument and binding).
