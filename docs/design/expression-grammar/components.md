# The components

*A rough object model, by isolated component (owner, 2026-12-01: "make a rough
object model in the design into the isolated components").* Each component
owns one thing, does one job, and is kept from knowing what isn't its
business. The concepts are [step.md](step.md) §0; what a user types is
[../../reference.md](../../reference.md). Rough: names and boundaries to
settle before building ([plan.md](plan.md) piece 1).

## The map

```
                     ┌──────────────────────── Kernel (one per workflow: the engine) ────────────────────────┐
                     │                                                                                        │
 you ── Python / UI ─┼─► Workflow ──► Step ──► Ledger ◄──────────────► Runner ──► Tool (your function)       │
                     │   (order,      (facade:  (the record:            (executes   │                         │
                     │    names,       holds     chain, runs,            calls)    └─► live Resources        │
                     │    sections)    nothing)  plan, pointer)             │                                 │
                     │                    │        │    ▲                    ▼                                 │
                     │                    │        │    └── Planner ◄── Resolver ◄── what you wrote           │
                     │                    │        │        (grid from    (written → canonical               │
                     │                    │        │         types)        Expression)                        │
                     │                    ▼        ▼                                                          │
                     │                  Sheet ◄── Presenter ◄──────────────── DataManager                     │
                     │                  Cell                                  (values by id: memory, disk)    │
                     └────────────────────────────────────────────────────────────────────────────────────────┘
   beside it: Catalog (tools, resource types, ready-made resources: shared, read-only)
```

## The components

Grouped by layer. **Pure** components hold no data and import no pandas (the
`lang` package); the rest are the engine.

### Language (pure: no data)

| Component | Owns | Does | Never knows |
|---|---|---|---|
| **Tool** | a Python function, described: name, parameters (types, docs, choices, ranges), return type, extras | calls the function; describes it | grids, steps, workflows |
| **Catalog** | the tools, resource types and ready-made resources a workflow may use | describes them all as plain data, with a version | which workflows use it |
| **Reference** | an address: a step's identity, a row part, a column part | compares by address; narrows (`[rows][cols]`) | any value at the address |
| **Expression** | a tool, its modifiers (input, calls, run, output), its arguments (references, literals, resources) | prints as its canonical text; says what it reads | data, runs, whether it's valid for a workflow |
| **Resolver** | nothing: a function | what you wrote + the tools' types + the input grids' shapes → the canonical Expression, and what it said | data values |
| **Planner** | nothing: a function | an Expression + the input grids → the **Grid** it will make (facts known or not, and why) and the **planned calls** (what each will read) | data values; history |
| **Grid** | the outline: rows (label, exists, from, call) and columns (name, type, how made, sources), each fact with value, certainty, why | compares, narrows | the values in its cells |

### Record (the ledger)

| Component | Owns | Does | Never knows |
|---|---|---|---|
| **Ledger** (one per step) | its **chain** of entries (each change and run: kind, content, who, when, what the sheet shows after); its **runs**, by key; its **plan**; its **pointer** | records changes; asks the Kernel to execute them; answers access (the tables, a cell's why, trace, history); presents the Sheet through the Presenter; undo, redo | values (only references to them); other steps' internals (only what its runs read, pinned) |
| **Run** (one per run) | its key; what it read (pins); its Grid; its calls' rule and exceptions; its cells' exceptions; its storage references; whether it can be re-made | answers how any cell was made; immutable once made | values; what's presented |
| **Workflow's ledger** | the workflow's chain: add, remove, rename, move a step; sections; resources | records those; `w.undo()`, `w.redo()` | any step's data |

### Engine (acts)

| Component | Owns | Does | Never knows |
|---|---|---|---|
| **Kernel** | the Workflow; the live Resources; the DataManager; the engine's parts | executes what a ledger asks (plan, run); builds resources on first use; saves and loads | — (it's the coordinator) |
| **Runner** | nothing kept | runs a plan's calls: **delivers** each call's cells as the Python value its parameter takes (the conventions), calls the tool, **lands** its return in cells; hands the new Run to the ledger and the values to the DataManager | history; what's presented |
| **Presenter** | nothing kept | from a ledger's presented run and the DataManager's loaded values, lays out the **Sheet** and **Cells**; writes the ledger's tables for a selection | how anything was run |
| **DataManager** | the data itself, by id: memory, disk, your files | stores by content, fetches, places (memory or disk), keeps or drops, says where | what the data means: steps, cells, history |
| **Resources** (live) | the live objects (a database client, a model), built from their specs on first use | serve tools that read them | the workflow |

### Interface (what you hold)

| Component | Owns | Does | Never knows |
|---|---|---|---|
| **Workflow** | the steps in order (names → identities), sections, resource definitions, its own ledger | routes a change to the right ledger; `check`, `at(version)`, `run()` | values |
| **Step** | nothing: a facade over its identity | gives you its name, notes, expression, status, data; `run`, `refresh`, `clear`, `undo`, `redo`; narrows into a selection | — (it holds nothing; every answer is read from its ledger) |
| **Data** | nothing: a view over the ledger, for a selection | `sheet`, `block`, `ledger`'s tables, `cell`, `where`, `came_from`, `used_by`, `pinned`, `compare` | — |
| **Sheet** | nothing stored: a DataFrame laid out when asked | shows each cell's value, reference or marker under the header | — |
| **Cell** | nothing stored: a view of one crossing | its value, state, why, call, how made, where from | — |

## How they meet

| You do | Path |
|---|---|
| **write a step** | Workflow → the step's **Ledger** records the change → **Resolver** opens what you wrote → **Planner** makes the plan's Grid and calls → the Ledger stores the plan; each reader's plan is made again, its runs marked stale |
| **look** | Step → **Ledger** picks the run to show (pointer) → **Presenter** lays out the **Sheet**, fetching visible values from the **DataManager** |
| **run** | Step → **Ledger** records "run" → **Kernel** → **Runner**: for each planned call, deliver → **Tool** → land; values to the **DataManager**, the **Run** to the Ledger; the pointer moves; the Sheet shows it |
| **ask why** | Data or Cell → **Ledger**: the Run's rows (which call), calls (what it read, outcome), columns (how made), read (the inputs' versions) → the input values from those steps' ledgers |
| **undo** | Step → **Ledger** appends "undo": restores the previous expression and pointer; the Sheet shows the old run if the DataManager still holds it |
| **memory is short** | **DataManager** moves values to disk, or drops what a Run says can be re-made; the Ledger's storage references say where |

## Boundaries that keep it simple

1. **Language components are pure**: no data, no pandas, the same on the server and in the browser.
2. **The ledger holds references, never data; the DataManager holds data, never meaning.**
3. **The Runner never keeps anything**: it executes and hands results back.
4. **The Step, Data, Sheet and Cell hold nothing**: views, read when asked, so nothing can disagree.
5. **Everything refers to a step's identity**, never its name.
6. **Only changes go through the Kernel's engine; access only reads the ledger** (and asks the DataManager to load).

## Today's code, against these

| Component | Today |
|---|---|
| Tool, Catalog | `components.py` (`Tool`, `Parameter`), `catalog.py` |
| Reference, Expression | `components.py` (`Pick`, `Expression`, `Modifier`) |
| Resolver | `surface.py` (`open_`) |
| Planner | `plan.py` (`plan`): the plan as a schema, not yet a Grid of facts with planned calls |
| Grid, Run | **merged into `Table`** (`table.py`): data, ids, sparse states and lineage together; a run is the store's `Record` |
| Ledger | **split**: the workflow's `_steps` and `_log`; the kernel's `store`, `_plans`, `_refused` |
| Workflow, Step | `workflow.py` (`Workflow`, `Step`) |
| Data, Sheet, Cell | `view.py` (`State`, `Cell`, `data()`): partial |
| Kernel, Runner | `kernel.py`, `run.py` |
| Presenter | `kernel._state` and `view.py` |
| DataManager | **none**: `MemoryStore` and `Table.data`, all in memory |
| Resources | `resources.py`, `kernel.resource` |

The three biggest moves to reach this: **split `Table` into Grid, Run and
values**; **one Ledger per step**, out of today's split; **a DataManager**.
