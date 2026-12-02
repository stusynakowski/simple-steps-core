# Step

**Is:** an expression, its metadata (notes, status), and its data. The front
door for one step: `wf["f"]`. Only a step is run.
**Part of:** the [workflow](workflow.md).

| Owns | |
|---|---|
| identity | never shown, never changes; what everything refers to |
| nothing else | it's a facade: every answer comes from its [ledger](ledger.md) |

**Exposes:** `name` (from the workflow's ledger), `notes`, `status`,
`expression`, `data` (`ledger`, `sheet`).
**Never knows:** anything its ledger doesn't say.

## Interacts with

| With | Way | What |
|---|---|---|
| you | ← | set the expression or notes; `run()`, `cancel()`, `clear()`, `refresh()`, `undo()`, `redo()`; read `status`, `data.sheet`, history |
| its [ledger](ledger.md) | → | passes every request on; returns its answers |
| [workflow](workflow.md) | ← | created by it; its name kept there |

## Rules

- **A step is an instance; narrowing it gives a [reference](reference.md)**: `wf["f"][0:5]` is a pick, not the step, and isn't run.
- Inside an expression, `wf["f"]` is a reference to all its cells.
- Never used as a value: iterating, `len`, arithmetic are refused, naming the fix.

## Today

`Step` in `canonical/workflow.py`: `.recipe`, `.state`, `.data`, `.history`,
`.run()`, `.clear()`, `.refresh()`: built. **Narrowing returns a `Step` with
`.run()` (checked 2026-12-01)**: the model makes it a reference (§15 of the draft).
`.name`, `.notes`, `.status`, `.expression`, `.cancel()`, `.undo()`: target.

## Open

OM53 (refusals kept on the step), RQ-c (re-running part of a step).
