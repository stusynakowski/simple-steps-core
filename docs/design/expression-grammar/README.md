# The new core's design

*Owner, 2026-11-23: "I think this has been the key problem in this project,
and it impacts everything else, so if I get this right everything else will
be much easier."*

**The goal:** a user writes a really simple expression. Core converges, from
what's written and the tool's types, on **exactly** what will run, writes
down every part it filled in, and shows it. Where there's more than one
reading, it's refused, naming each and the lightest fix (D41). The system is
**closed**: every expression is a sentence of the grammar, or refused when
written, naming the rule it breaks. And a step's sheet is known before it
runs (reactive staging, closure.md CL8).

**The principle:** the same primitives, tried and true; different spellings,
each opening into a valid combination of them. All behaviour lives in the
primitives; a spelling has none of its own. Where a convention could go either
way, a reasonable default and an argument for the other. An error handled
within the system is better than not knowing: never silence.

## The pages, by what they're for

**The model and the rules** (read these first)

| Page | |
|---|---|
| [step.md](step.md) | **the model, the authority**: the concepts, the architecture, the words, the step, its data |
| [components.md](components.md) | the object model as isolated components: each one's job, what it owns, what it never knows, and how they meet |
| [rules.md](rules.md) | **the conventions** (§0) and the rules of the grid |
| [decisions.md](decisions.md) | D0–D45, the owner's decisions |
| [plan.md](plan.md) | the order of work |
| [cleanup.md](cleanup.md) | the contradictions found by running, open and closed |

**The grammar** (the foundation for expressions)

| Page | |
|---|---|
| [canonical.md](canonical.md) | the canonical form, `tool[input…, calls, run…, output…](param=source, …)`, and the words of each class |
| [grammar.md](grammar.md) | background: what the user sees, the components every expression resolves, the heuristics H1–H9 |
| [conditions.md](conditions.md) | the conditions between components, R1–R26 and the rest |
| [primitives.md](primitives.md) | one primitive, three places: as a step, on a tool's input, on its output |
| [names.md](names.md) | the names, and what makes a good one (NM1–NM8) |
| [closure.md](closure.md) | closed within the tool's goals: the criteria, the coverage of each kind of cell |
| [tidy.md](tidy.md) | tidy tables, enforced (T1–T9) |
| [identity.md](identity.md) | every cell's identity, held with its state and lineage |

**The primitives' exact conditions**

| Page | |
|---|---|
| [take.md](take.md) | choosing and ordering rows and columns (TK1–TK28) |
| [nest.md](nest.md) | many cells into one |
| [expand.md](expand.md) | unnesting into rows (V1–V20) |
| [widen.md](widen.md) | unnesting into columns (U1–U29) |
| [convert.md](convert.md) | changing a value's type (CV1–CV18) |
| [joins.md](joins.md) | combining: stack, zip, join, cross, lookup (JN1–JN22) |
| [pivot-fill-columns.md](pivot-fill-columns.md) | pivot, fill, one call per column |

Their run evidence is in [../grid-probes/](../grid-probes/).

**The app, and what's next for it**

| Page | |
|---|---|
| [app-surface.md](app-surface.md) | the app on the new core: three layers, many kernels, what's sent and computed where (§1–§8, to rework for phase 6) |
| [sections.md](sections.md) | sections: the app's groups of steps |
| [ui-requirements.md](ui-requirements.md), [ui-components.md](ui-components.md) | what the UI must let someone do, and the interactive components' direction (placeholders only, for now) |

The history behind these pages (blocks.md, the roadmap's build log, the
shorthands' review, the retired names) is in
[docs/old/new-core/](../../old/new-core/).
