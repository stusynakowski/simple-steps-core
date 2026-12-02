# Parse (service)

**Does:** written text (or Python) → the canonical [expression](../objects/expression.md),
what was said, problems with spans. Pure: no data, no pandas.
**Owns:** nothing.

## Interacts with

| With | Way | What |
|---|---|---|
| a [ledger](../objects/ledger.md) | ← | "open this" |
| the catalog | ← | the tools' declared signatures |
| [plan](plan.md) | → | the expression to plan |
| the [workflow](../objects/workflow.md) | ← | rewrite references on a rename |
| [exploring](../exploring.md) | ← | `wf.check(expr)` |
| the browser | ← | the same functions, no kernel (I8) |
| [expression](../objects/expression.md) | → | what it makes |

## Rules

- Decides only from what's known when written: the text, the tools' declared types, each pick's shape; never the data's values (D38).
- Every choice is said.

## Today

Built: `surface.open_`, the reader and printer. Spans on problems: phase 6.
