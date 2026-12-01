# Old docs

Pages the design has moved past. Each is kept as it was, apart from a
banner saying what replaced it and links fixed for the moves. Read them for the
reasoning behind a decision, not for the rules. **The new core's rules are in
[design/expression-grammar/step.md](../design/expression-grammar/step.md) (the
model) and [rules.md](../design/expression-grammar/rules.md) (the conventions);
the user docs are [guide.md](../guide.md) and [reference.md](../reference.md).**

Moved 2026-12-01 (consolidation, owner: "I'm in consolidation mode"):

| Folder | What | Why |
|---|---|---|
| [1.x/](1.x/) | the old engine's pages: model, model-map, grid, rules, plan, decisions, kernel-session, saving (and its probes), app-update-1.0.3, observations | the app runs 1.x until 2.0; the new core's design replaces them. 1.x's decisions use their own D-numbers, separate from the new core's ([decisions.md](../design/expression-grammar/decisions.md)) |
| [new-core/](new-core/) | the new core's history: blocks.md (its rules carried into step.md §0), roadmap.md (its build log; the order of work is plan.md), influences.md, shorthands.md (rules.md §8 has the shorthands opened), spellings/ (retired names) | absorbed into the current pages |

Moved here 2026-11-15 (from `docs/design/history/`, and two pages from
`docs/design/`):

| Page | What it was | Replaced by |
|---|---|---|
| [plan-phase4.md](plan-phase4.md) | Phase 4's plan, steps S0–S12, with its record of done work. Its step letters (S3, S11, D, E, L1–L8, …) are still the ids decisions.md uses | [plan.md](1.x/plan.md), whose §6 maps each open item to its new place |
| [app-migration.md](app-migration.md) | Step G: what the app changes to run on this core, and §3.8, every change the app saw, step by step | The app moved onto core 1.0.1 and 1.0.2 on 2026-11-09 (its `docs/dev_plan/core_migration.md`). From now on, changes the app sees are listed in plan.md §5 |
| the rest | The design pages consolidated into model.md on 2026-11-03: object-model, grid-model, reshaping, row-ids, session-states, … | each says so in its banner |
| [pre-redesign/](pre-redesign/) | The docs from before the `core-handover` redesign. They use retired words throughout | — |
