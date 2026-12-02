# Glossary: every term, by layer

*Draft, 2026-12-01, for the owner: "start with every possible term that needs
defining, in an organized way." Collected from every page in
[docs/design/](../README.md), [../../guide.md](../../guide.md) and
[../../reference.md](../../reference.md). **[step.md](step.md) is the
authority:** where this page and step.md differ, step.md wins and this page
is a bug. Nothing here is a new decision.*

Each term is marked:

- **✓** settled: one meaning, written down (the source given)
- **⚠** overloaded or contradicted: used for more than one thing, or two pages disagree. Listed again in §9 for a decision
- **?** used but never defined

## 0. The step, as one hierarchy (proposed)

*Owner, 2026-12-01: "a step is the object we defined, basically containing
the expression, metadata related to the step (notes, status) and objects to
contain and manage the data it produces. This definition could be
hierarchical, but the terms need to be aligned."*

A step has three parts: **what it does** (its expression), **what's said
about it** (metadata), and **what it made** (data). Each word below is used
for one thing only, everywhere. The answers in §9 are what make that true.

```
step                      w["f"]         the object: holds nothing itself, every part read when asked
├── identity              never shown, never changes: what everything refers to
├── name                  a label on the identity                                    ┐
├── notes                 your markdown                                              │ metadata
├── status                staged · completed · failed · stale · invalid, and why:    │
│                         worked out from the ledger, never stored                   ┘
├── expression            WHAT IT DOES
│   ├── written           as you typed it
│   ├── text              the canonical form
│   ├── said              each choice core made to get from written to text
│   ├── tool              the Python function
│   ├── modifiers         input · calls · run · output
│   ├── arguments         each parameter = a reference, a literal or a resource
│   └── reads             the steps it reads (worked out)
└── data                  WHAT IT MADE, and the objects that manage it
    ├── ledger            the record, never values
    │   ├── history       its entries, in order: each change (expression set, data edited,
    │   │                 notes, run, refresh, clear, undo, redo), who, when
    │   ├── runs          by run key; each run: what it read · its grid · its calls ·
    │   │                 its cells' states · where its values are stored
    │   ├── plan          the run not yet made
    │   └── pointer       which run the sheet shows
    └── sheet             what you see: the grid (outline) + the block (contents);
                          each cell holds a value, a stored value (not loaded), or a marker
```

The workflow uses the same words: `w` has **steps**, **sections**,
**resources** (their definitions) and its own **ledger** with its
**history** (add, remove, rename, move a step; sections; resources).

## 1. The concepts (step.md §0)

The closed set: each defined from the others, every operation gives back one of them.

| Term | Means | | Source |
|---|---|---|---|
| **value** | any Python object: a number, an image, a video, a table | ✓ | step.md §0 |
| **cell** | the unit at one crossing of a grid: holds one value or none; has an identity, a state, where it came from, where its value is | ✓ | §0, §2 |
| **grid** | the outline: ordered rows × ordered columns; row labels and ids, column names, ids and types, each fact known or unknown and why | ✓ | §0 |
| **block** | the contents: a rectangle of cells with no index or header | ⚠ | §0; grammar.md C2 uses "the block" for the pick's rows, columns *and types* (an outline) |
| **sheet** | everything you see: a grid with its block in it; a DataFrame of values, references and markers | ⚠ | §0 says grid + block; §2 says a DataFrame. Same thing, two definitions to reconcile |
| **reference** | an address of cells in a step's sheet, `wf["p"][rows][columns]`; never the values at it, stays live | ⚠ | §0, §2; the code, and most other pages, say **pick** |
| **tool** | a Python function described from its signature: values in, a value out | ✓ | §0, §2 |
| **expression** | a tool, how it's applied (modifiers), its arguments | ✓ | §0, §2 (not *formula*) |
| **step** | a name and an expression; it makes a sheet | ✓ | §0, §4 (not *node*, *task*) |
| **workflow** | steps in order, each reading only the steps before it (a DAG); sections, resources, its own ledger | ✓ | §0, §3 (not *pipeline*) |

## 2. The architecture: who holds what (step.md §0, components.md)

| Term | Means | | Source |
|---|---|---|---|
| **kernel** | one per workflow, its parent; the engine: executes what a ledger asks, holds live resources and the data manager | ✓ | D33, D37, D44 (not *engine*, *session*) |
| **catalog** | the tools, resource types and ready-made resources a workflow may use; shared, read-only, described as plain data | ✓ | §2, M5 (not *registry*) |
| **identity** (of a step) | what everything refers to; never shown, never changes | ✓ | D44 |
| **name** (of a step) | a label on the identity; renaming changes only this | ✓ | D44 |
| **notes** | the step's markdown | ✓ | D43 |
| **data** (of a step) | everything it made and everything about it: its ledger and its sheet | ⚠ | D43; also "a data step", and "the data" the data manager holds (values) |
| **ledger** | per step: everything about its sheet, never values; its chain, runs by key, plan, pointer; presents the sheet | ⚠ | §0, §2, D43, D44. §2 defines it by its *tables* (state, storage, rows, calls, …), §0 by its *structures* (chain, runs, plan, pointer). Both are true; one definition should hold both |
| **the workflow's ledger** | the workflow's own chain: add, remove, rename, move a step; sections; resources | ✓ | D44 |
| **chain** | a ledger's append-only line of entries, never rewritten | ⚠ | §0; see *history*, *log* |
| **entry** | one item in a chain: a change or a run, with who, when, what the sheet shows after | ⚠ | §0; D43 says "an entry is a run", but entries include expression sets, edits, notes, undo |
| **run** (noun) | one running of a step and what it made, kept by its run key | ⚠ | §2; also the action `run()`, and the modifier class `mod.run` |
| **plan** | the run that hasn't happened: the grid, every call pending | ✓ | §0, §5 |
| **pointer** | which run the sheet shows; worked out each time, set by each action | ✓ | §0 |
| **run key** | a hash of what a step is and what it read: the same key, the same data | ✓ | §2, §6 |
| **data manager** | the kernel's store of values by id (memory, disk, your files): stores, fetches, places, keeps or drops, says where | ⚠ | §0; §4's legend and app-surface.md still say **store** / **results store** |
| **storage** (reference) | a ledger's pointer to where a value is (id, type, size, preview) | ✓ | §0, §5 |
| **presenter, runner, resolver, planner** | the engine's and language's working parts (components.md) | ✓ | components.md; rough, "names to settle before building" |
| **resource** | something tools use (a database, a model, a folder) | ⚠ | used for four things: **type** (`@simple_step_resource`), **spec** (`w.define(...)`: type + settings), **live** object (built on first use, one per kernel), **ready-made** (`Loaded(...)`). Each needs its own word |
| **shared**, **locked** | a ready-made resource built once for every kernel; settings shown read-only | ✓ | D24, D25 |
| **secret**, `env("KEY")` | a setting read from the environment when the live object is built; saved by name only | ✓ | D6, D30 |
| **section** | named consecutive steps, run and shown as one; in no run key | ✓ | sections.md; the `Section` object is proposed, not decided |

## 3. Writing a step

| Term | Means | | Source |
|---|---|---|---|
| **canonical form** | the one fully explicit stored form: `tool[input…, calls, run…, output…](param=source, …)` | ✓ | §2, D42, canonical.md |
| **shorthand** | any other way of writing an expression; opens into the canonical form and says how | ⚠ | §2; other pages also say **surface**, **spelling**, **preset**, **longhand** (for the canonical one) |
| **written** | what you typed | ✓ | §4 |
| **text** | the canonical form as text | ✓ | §4 |
| **said** | how the written form became the canonical one: each choice core made, in words | ? | used everywhere; one line in §4, no definition of what a "saying" holds |
| **modifier** | `mod.<class>.<word>(…)` in the brackets | ✓ | §2 (not *orchestration*) |
| **modifier classes** | input, calls, run, output | ⚠ | step.md says **run**; canonical.md and grammar.md say **execution** |
| **argument / binding** | a parameter given its source: a reference, a literal or a resource | ⚠ | §4 says *arguments*, canonical.md *bindings*; grammar.md C3 *binding*. Pick one |
| **literal** | a value written in the expression; a setting, as is | ✓ | rules.md §0 |
| **source** | ? | ⚠ | means a binding's source, a tool that reads no step (`source`), and a data step's values |
| `wf` | in a step's expression, "the workflow this step is in", like `self` | ✓ | D45 |
| `res`, `mod`, `core.` | resources by name; the modifiers; core's own tools | ? | used, not defined in one place |
| **data step** | a step whose values come from a literal or a file: `core.load_table(data=…)` / `(path=…)` | ✓ | D0, D14–D16 |
| **empty step** | `w["e"] = None`: a 1×1 frame holding `"empty"`, staged | ✓ | CLAUDE.md, §6 |
| **linked copy** | a reference assigned as a step: those cells, lineage back, following them | ✓ | §0 |
| **freeze** | a data step made from the values there now, cut loose | ✓ | §0 |
| **declaration** | an expression with `wf[…]` or `res[…]`: never runs on its own | ✓ | D10, D27 |
| **run at declaration** | a tool flag: called with values only, it runs at once (and the browser may run it) | ✓ | D27 |
| **stage / staged** | assigning an expression to a step stages it; also a status | ⚠ | D10 makes *staging* = assigning; D11 renamed `stage()` to `check()`; *staged* is a status; §0's operations table calls planning "staging" |
| **check** | `w.check(expr)`: what assigning would give, assigning nothing | ✓ | D11, §7 |
| **explore** | `k.explore(text, rows=…)`: run a formula on a few rows, no step made | ⚠ | D2; still on the kernel, not in step.md or reference.md |
| **reads** | the steps an expression reads | ✓ | §4 |

## 4. How a tool meets the grid (rules.md §0)

| Term | Means | | Source |
|---|---|---|---|
| **shape** of a reference | a cell, a column, a row, several columns, or a table | ⚠ | rules.md §1 calls them *units* and includes **table**; step.md §0 says "table isn't a concept" |
| **deliver** | a block (and names when the form asks) → the Python value a parameter takes | ✓ | §0 |
| **land** | a tool's return → cells in the block | ✓ | §0 |
| **fill down** | one call per row, each output beside its row | ✓ | rules.md §0 |
| **collection** (aggregating parameter) | `list`, `tuple`, `set`, `Sequence`, `Iterable`, `ndarray`, `Series`: many cells in one call | ✓ | rules.md §0.B |
| **reducer** | a function from a collection to one value | ✓ | rules.md §0.D |
| **scope** | which cells each call gets: all, a group, a window, its row | ⚠ | canonical.md §3.1; closure.md CL1 uses *scope* for the project's goals |
| **window** | this row and the n before (or all before), optionally per group | ✓ | canonical.md §3.1 |
| **spread** | a returned list or dict laid out as rows or columns, only when written | ✓ | rules.md §0.C, widen.md §J |
| **lightest fix** | the order a refusal lists its fixes in (pick less … write the canonical form) | ✓ | rules.md §0.E |
| **calls** words | `once`, `each_row`, `each_group`, `each_column`, `each_combination` | ✓ | canonical.md, names.md |
| **shorthand verbs** | `map`, `collapse`, `transform`, `rolling`, `expanding`, `pipe`, `filter`, `expand`, `sweep` | ? | used everywhere; each one's canonical opening is in canonical.md §5 but there's no list |

## 5. The primitives and core's tools

| Term | Means | | Source |
|---|---|---|---|
| **primitive** | one move on a grid, usable in three places: as a step, on a tool's input, on its output | ✓ | primitives.md |
| **take** (P1) | choose, reorder or repeat rows or columns; no value changed | ✓ | take.md |
| **nest** (P2) | many cells into one | ✓ | nest.md |
| **unnest** (P3) | one cell into many: into rows (**expand**), into columns (**widen**) | ⚠ | expand.md, widen.md; two words per direction |
| **combine** (P4) | tables together: **stack**, **zip**, **join**, **cross**, **lookup** | ✓ | joins.md |
| **convert** (P5) | a value into another type; the only primitive that changes a value | ✓ | convert.md (was *cast*) |
| **rename** (P6) | columns' names | ✓ | primitives.md |
| **partition**, **match** | working out which rows go together, feeding nest and combine | ✓ | primitives.md §2 |
| **pivot / unpivot**, **fill** | long ↔ wide; a gap from the nearest value | ✓ | pivot-fill-columns.md |
| **packing**, **form** | how nested cells arrive: list, dict, table, array | ⚠ | grammar.md C4 *packing*, canonical.md `form=`, primitives.md *nest* |
| **tidy** | rows are samples, columns are variables; T1–T9 enforced | ✓ | tidy.md |

## 6. State, status, and what can go wrong

| Term | Means | | Source |
|---|---|---|---|
| **status** | a step's overview: staged, completed, failed, stale, invalid, and why | ✓ | §2, §6 |
| **state** | a cell's state and why | ⚠ | §2; also "the sheet's state" (a ledger table), `w["f"].state` (today's code, the *status*), D34's "staged state" |
| **cell states** | known, absent, pending, failed, blocked, maybe, invalid | ⚠ | §2 lists **absent** and **invalid**; §5's markers are **Gap** (not absent) and **Unknown**, with no marker for invalid |
| **marker** | a small object on the sheet where there's no value: `Pending`, `Failed(why)`, `Blocked(why)`, `Maybe`, `Gap`, `Unknown(why)` | ⚠ | §5; see above |
| **absent / gap / missing** | a cell with no value | ⚠ | three words: tidy.md *absent*, §5 *Gap*, pivot-fill *gap*, convert *missing* |
| **current / stale** | the presented run matches what the step is and read now / doesn't, and why | ✓ | §0, §6 |
| **certainty** | declared, stated, observed, unknown | ⚠ | §5 "declared, stated, observed"; widen.md "declared, typed, discovered, assumed"; never one list |
| **problem** | what makes a step invalid, with its fix | ? | used, not defined; with spans (D8) |
| **warning** | said, but the step still runs | ? | used, not defined |
| **refusal / refused** | an expression rejected, naming the rule and the fix | ⚠ | O7: sometimes kept on the step as invalid, sometimes raised |
| **blocked** | a cell not computed because an input cell failed | ✓ | §6 |
| **maybe** | a cell whose row may not exist | ✓ | §5 |

## 7. Identity, lineage, history, versions

| Term | Means | | Source |
|---|---|---|---|
| **table id, row id, column id, cell id** | core's identities, never shown; a cell id is the three together | ⚠ | identity.md; "table id" is now the step's identity (§4's "today vs model"); "table" otherwise retired |
| **row number**, **column name** | where a cell is now, what it's called now; always shown | ✓ | §2, identity.md |
| **lineage** | references from a cell to the cells it was made from | ✓ | §2 |
| **row map** | for each output row, the input rows it came from | ⚠ | grammar.md; the same as lineage by rows? |
| **trace**, `came_from`, `used_by` | follow lineage back or forward | ⚠ | §0 *trace*; components.md *came_from/used_by*; plan.md's proposed *read_by* |
| **log** | every change to the workflow and every run | ⚠ | §2, D35 |
| **history** | a step's part of the log | ⚠ | §2; §0 says the step's own **chain** is its line. Three words (log, chain, history) for the record; settle which is the structure and which the view |
| **version** | ? | ⚠ | the workflow's version (`w.version`, D35), the kernel's version (app-surface.md §3, for edits), a **data version** (a data step's), an input's version in what a run read. Four meanings |
| **change / access / housekeeping** | recorded and undoable / read-only, never recorded / where data is, never what it is | ✓ | §0 |
| **undo / redo** | put the step's (or workflow's) sheet back before its latest change / re-apply; both entries | ✓ | §0, D44 |
| **client** | a label for who made a change (`w.as_client(…)`) | ✓ | D36 |

## 8. The app's surface

| Term | Means | | Source |
|---|---|---|---|
| **lang**, **engine** | core's pure language layer (no pandas, runs in the browser) and the engine (data, running) | ✓ | D3, app-surface.md §2 |
| **one library, three ways in** | a script, an IPython session and the UI declare and run a workflow the same way | ✓ | app-surface.md §1 |
| **kernel manager** | the app's: which kernels are live, per user and session | ✓ | app-surface.md §3 |
| **snapshot, view, events, versioned edits, the lock** | the app-facing interface (M8) | ? | named in plan.md phase 6, not defined against the new model |
| **messages, `handle()`, contract** | the dataclasses the app sends, their JSON Schema, the pinned version (M14) | ? | phase 6 |
| **span** | a part's (line, start, end) in the text, beside the expression | ✓ | D8 |
| **extras** | tool metadata under a namespace, never hashed | ✓ | CLAUDE.md, M2 |
| **panel**, `ui=` | interactive components: placeholders only, carried and unchecked | ✓ | ui-components.md |
| **decorators** | `@simple_step_tool`, `@simple_step_resource` | ✓ | D4 |

## 9. The concerns, and a proposed answer to each

The ⚠ and ? above, grouped, with a recommended answer. **None is decided
until the owner confirms it.** Once confirmed, each lands in step.md (§2, the
words), then every page and the code follow, in small pieces.

### The step's own structure

| # | Concern | Proposed |
|---|---|---|
| C1 | **Where status lives.** step.md §4–§5 puts it at `data.ledger.status`; reference.md, guide.md and components.md put it at `w["f"].status` | **Status at every level** (owner, 2026-12-01: "there are multiple instances of status but they are at different levels"): workflow, section, step, cell, resource. Each is worked out from the ledgers, never stored. The step's is `w["f"].status`. [object-model.md](object-model.md) §3 |
| C2 | **"Reference" means two things:** an address, and a value on the sheet that isn't loaded | **reference** is the general word for an address (owner: "a pick is a reference to cells in a particular sheet"). Its kinds: **pick** (cells), **resource reference**, **storage reference**. A value that isn't loaded is shown as a **stored value**. [object-model.md](object-model.md) §4 |
| C3 | **The ledger is defined two ways** | **history** and **runs** stored; **plan** and **pointer** worked out. The tables are views of one run. [object-model.md](object-model.md) §2 |

### One word, one meaning

| # | Word(s) | The clash | Proposed |
|---|---|---|---|
| W1 | **reference / pick** | step.md says reference; the code says pick | both, as genus and kind: a **pick** is a reference to cells in one sheet. `Pick` keeps its name |
| W2 | **output** | D43: "output isn't a noun", yet piece 8 (built) put "an output" in core's messages | **output** only in "`mod.output`" and "output column". Piece 8's wording is redone: a **run**, or a step's **data** |
| W3 | **run** | the action `run()`, the record of one running, and the modifier class `mod.run` (canonical.md calls it "execution") | keep all three: they are the same idea (running, a running, how it runs). Retire **execution** |
| W4 | **log / chain / history / entry** | three names for the record; D43 says "an entry is a run" | **history** of **entries**, for a step and for the workflow (`w.log` becomes the workflow ledger's history). An entry is a change; a run entry points to a run in **runs**. Retire **chain** and **log** |
| W5 | **store / data manager / results store** | three names for where values live | **data manager**. Retire **store** |
| W6 | **table** | "not a concept" (step.md), yet a reference shape (rules.md §1) and part of `table id` | **table** only as the Python value a tool takes or returns (a DataFrame). The shapes are cell, row, column, columns, all. `table id` becomes the step's **identity** |
| W7 | **block** | the contents (step.md) vs the pick's outline (grammar.md C2) | the contents. grammar.md says **grid** there |
| W8 | **state / status** | cell state, the sheet's state, today's `.state`, "staged state" | **status** at every level (cell, step, section, workflow, resource). Retire **state** (today's `.state` is the step's status). The ledger's `state` table becomes `cells` |
| W9 | **absent / gap / missing**, and the markers | cell states say absent and invalid; markers say Gap and Unknown | **cell status: known, absent, pending, maybe, failed, blocked**, with one marker for each but known. "invalid" is a step's; "unknown" is the grid's certainty, not a cell's. Retire **gap** and **missing** |
| W10 | **stage / staged / plan** | staging is assigning (D10); planning is also called "staging" (§0); staged is a status | assigning **stages** a step; **staged** is the status; making the grid is **planning**, and gives the **plan** |
| W11 | **version** | the workflow's, the kernel's, a data step's, an input's | **workflow version**: its history's count, and what an edit carries. The kernel's is the same thing, since there's one kernel per workflow. **step version**: its history's count, and what a run read ("p at version 12"). A file's change is its **content hash** |
| W12 | **resource** | type, spec, live object, ready-made | **resource type** (`@simple_step_resource`), **resource definition** (`w.define(…)`), **live resource** (built on first use), **ready-made resource** (`Loaded(…)`) |
| W13 | **certainty** | declared/stated/observed vs declared/typed/discovered/assumed | **declared** (a type), **written** (`expect`), **observed** (a run), **unknown** (and why) |
| W14 | **shorthand / surface / spelling / preset / longhand** | five words for two ideas | **shorthand** and **canonical form** only |
| W15 | **argument / binding** | §4 says arguments, canonical.md says bindings | **argument** (`parameter=source`). "Bound by name" stays as a verb |
| W16 | **scope** | which cells a call gets, and the project's goals (CL1) | **scope** for cells. CL1 says **the goals** |
| W17 | **source** | an argument's source, the `source` tool kind, a data step's values | an argument's **source** only. The `source` kind becomes "a tool that reads no step" (a **loader**) |
| W18 | **unnest / expand / widen**, **nest / packing / form** | two names per move | the primitives are the names (**nest**, **unnest**). **expand** and **widen** are shorthands for `unnest(into="rows" / "columns")`; `form=` is nest's setting. Retire **packing** |
| W19 | **trace / came_from / used_by / read_by / row map / lineage** | many names for following cells | **lineage** is what's recorded. Following it is **trace**: for cells `came_from` and `used_by`, for steps `reads` and `read_by`. Retire **row map** |
| W20 | **said, problem, warning, refusal** | used everywhere, never defined | **said**: the list of choices core made opening a shorthand, each a sentence. **problem**: what makes a step `invalid`, with its fix and span. **warning**: said about a step that still runs. **refusal**: an expression not accepted, kept on the step as a problem (O7) |
| W21 | **data** | a step's data, a "data step", and the values the data manager holds | a step's **data** (ledger + sheet). A data step becomes a **load step** (its tool is `core.load_table`). The data manager holds **values** |
