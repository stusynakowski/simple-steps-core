# What we are building

`simple-steps-core` is the engine of Simple Steps: a spreadsheet where every
formula can be any Python function and every cell can hold any Python value.
**Everything the app can do to a workflow can be done in a plain Python
session**, with only core installed.

Two engines live in this repository until 2.0: **the new core** (2.0, being
built: everything below) and **the old engine** (1.x, released, what the app
runs today: [docs/old/1.x/](../old/1.x/)).

## Start here

| Page | For |
|---|---|
| [../guide.md](../guide.md) | **the user guide to 2.0**: workflows and steps, the sheet, how a function gets its cells, running, understanding a cell, undo |
| [../reference.md](../reference.md) | every object and method, each a change (recorded, undoable) or an access (read-only) |

## The new core's design

| Page | For |
|---|---|
| [expression-grammar/step.md](expression-grammar/step.md) | **the model, the authority**: §0 the concepts (value, cell, grid, block, sheet, reference, tool, expression, step, workflow), the architecture (kernel, workflow, each step's ledger and sheet, the data manager), the words, the step and its data |
| [expression-grammar/rules.md](expression-grammar/rules.md) | **the conventions** (§0): how a function meets the cells it's given, then the rules of the grid |
| [expression-grammar/decisions.md](expression-grammar/decisions.md) | every decision, D0–D45, with the owner's words |
| [expression-grammar/plan.md](expression-grammar/plan.md) | **the order of work** |
| [expression-grammar/cleanup.md](expression-grammar/cleanup.md) | the contradictions found by running, each with a probe (`scripts/contradictions.py`) |
| [expression-grammar/](expression-grammar/README.md) | the rest: the grammar, the primitives' exact conditions, the app's surface, sections, the UI's direction |
| [core-asks/](core-asks/) | what the app needs from core: its asks (012, 014, 015 for 1.x; 016 for the new core, with core's answers) and the probe that tests them |

**When pages disagree,** step.md wins and the other is a bug.
`scripts/model_check.py` runs every claim step.md and rules.md make.

## Rules for working on core

1. **One model.** The grid model is the only model.
2. **Verify by running**, never by reading docs (these included).
3. **No mutable state at module level.** Everything a workflow uses hangs off its kernel.
4. **An empty step** is a 1×1 frame with one cell `"empty"`.
5. **Extras live under a namespace and are never hashed.**
6. **Behaviour changes land in small, confirmed pieces**, each confirmed by the owner first.
7. **One word, one meaning,** as defined in [step.md §2](expression-grammar/step.md#2-the-words).

Superseded pages are in [docs/old/](../old/): the old engine's in
[1.x/](../old/1.x/), the new core's history in [new-core/](../old/new-core/).
