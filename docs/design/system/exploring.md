# Exploring

**Is:** a kind of action, not a component: trying things while building a
workflow, without being part of it. Computes; **never recorded.**

| Call | Uses |
|---|---|
| a tool with values, `scale(3)` | the function |
| `expr.run()` with values only | the runner |
| `wf.check(expr)` | [parse](kernel/parse.md), [plan](kernel/plan.md) |
| `wf.explore(expr, rows=…)` | parse, plan, [run](kernel/run.md) (unrecorded), the [data manager](managers/data-manager.md) (reading) |
| a [reference](objects/reference.md) in a variable, `top = wf["f"][0:5]`; its block; its trace | the referenced ledger, the data manager |
| a resource tried on its own | the [resource manager](managers/resource-manager.md) |

## Rules

E1–E6 (draft §14): never writes a ledger; may use the services; what it makes
isn't kept; reads the workflow as it is now; "add as a step" is a change;
can't break the workflow.

## Today

Built: a tool called with values (D1), `expr.run()` (D27). `check`: plan
piece 2. `explore`: proposed (D2).

## Open

OM40–OM47.
