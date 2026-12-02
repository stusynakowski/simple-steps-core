# Reference and block

**A reference is** an address inside the workflow, of something that holds
content, looked up when used. It holds nothing; making or dropping one is
never recorded.

| Kind | Addresses | Written | Resolves to |
|---|---|---|---|
| **pick** | cells of an earlier step | `wf["p"][rows][columns]` | a **block** |
| **resource reference** | a live resource | `res["db"]` | the live resource |
| **storage reference** | a value in the data manager | (the ledger's, never typed) | the value |

**A block is** the cells at a pick, taken at one moment: a nested list of
cells, no axes. A reference is live; a block doesn't change.

**Part of:** neither is part of the workflow. A pick in an expression is
part of the expression; one held in a variable (`top = wf["f"][0:5]`) is yours.

## Interacts with

| With | Way | What |
|---|---|---|
| [expression](expression.md) | ← | an argument's source |
| the referenced step's [ledger](ledger.md) | → | resolve: its grid and the frame under the cursor |
| [data manager](../managers/data-manager.md) | → | the values, for a block |
| [lineage](lineage.md) | → | `pick.trace()` |
| the runner ([run](../kernel/run.md)) | → | what it delivers to a tool is a block |
| [exploring](../exploring.md) | → | held and used outside the workflow |

## Rules

- You can run a step, never a reference.
- Names a step by its identity: a rename doesn't break it; a removed step makes it say so.
- Never a value: iterating, `len`, arithmetic refused, naming the fix (built).

## Today

`Pick` (`canonical/components.py`); narrowing a step returns a `Step`
(checked 2026-12-01). Blocks: not a type of their own yet.

## Open

RI1–RI3, RQ-a, RQ-b, OM48 (positions or row ids), block: cells or values.
