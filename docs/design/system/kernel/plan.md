# Plan (service)

**Does:** an [expression](../objects/expression.md) + its inputs' grids → the
plan: the grid it will make (each fact known or unknown, and why) and the
planned calls. Pure.
**Owns:** nothing.

## Interacts with

| With | Way | What |
|---|---|---|
| a [ledger](../objects/ledger.md) | ← / → | "plan me" / the plan, or problems |
| input ledgers | ← | their grids |
| [exploring](../exploring.md) | ← | `wf.check` |
| the browser | ← | the same functions, no kernel |
| [parse](parse.md) | ← | the expression to plan |
| [expression](../objects/expression.md) | ← | what it plans |

## Rules

- **The plan key** (OM26, proposed): a hash of the canonical text, the signatures of the tools used, and each input's plan key. A saved plan is reused while its key matches; otherwise it's made again, and said.
- Certainty per fact: declared, observed, unknown (OM13).

## Today

`plan.py`: the plan as a schema, not yet a grid of facts with planned calls.
X26–X28 (unknowns shown): plan piece 7.
