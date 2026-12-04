# The object model: how the parts interact (rough sketch)

*Draft, 2026-12-01, for the owner. Changes no other page. The words are
[glossary.md](glossary.md).*

*Owner: "the object model is meant to establish how things are going to
interact with each other"; "the ledger manages the status, so it can be
handed to the user"; "the ledger needs a pointer, and that will map directly
to the sheet we present"; "the kernel will have system functionality, like
running and parsing; these will facilitate the interface between each of the
objects."*

**Fixed by the owner so far:**

- A step holds its expression, its metadata (notes, status) and its data (ledger, sheet).
- Status exists at every level (cell, step, section, workflow).
- **The ledger manages its step's status** and hands it to the user.
- **The ledger's pointer maps directly to the sheet presented.**
- **The kernel provides the system services** (running, parsing, …) that the objects interact through.
- **The workflow contains its resources**, as it contains its steps and sections: **outside the steps**. A step never owns a resource; its expression only refers to one (`res["db"]`), and many steps may refer to the same one.
- A pick is a reference to cells in one sheet.
- **Some calls are for exploring and building a workflow live, and are not part of it**: exploring, running a tool on its own, checking an expression (§14).
- **A step and a reference are different things** (§15): `wf["f"]` is the step; `wf["f"][0:5]` is a reference to some of its cells. You can run a step, never a reference. A reference can be held in a variable outside the workflow: `top_f_values = wf["f"][0:5]`.

## 0. To close: every open decision, in one list

*Owner, 2026-12-01: "this is why I wanted to refine the terms, so we can
finish this once and for all."* Every open item from this page, the
[glossary](glossary.md) (§9) and step.md §12, deduplicated, each with a
recommendation. **Answer by number** ("all as recommended except OM7, OM19").
Once answered, the terms go into step.md §2, the model replaces step.md
§0–§5, and components.md, reference.md and the code follow, in that order.
The older numbers are kept in brackets so nothing is lost.

### Terms: one word, one meaning

| # | Decide | Recommended |
|---|---|---|
| OM1 | the kinds of **reference** [C2, W1] | **reference** = any address. Kinds: **pick** (cells in one sheet), **resource reference** (`res["db"]`), **storage reference** (an id in the data manager). A value not loaded shows on the sheet as a **stored value**, `Stored(…)` |
| OM2 | **output** [W2, S16] | not a noun; only `mod.output` and "output column". Redo piece 8's wording: a **run**, or a step's **data** |
| OM3 | **run** [W3] | the action, the record, and `mod.run`; retire **execution** |
| OM4 | the record [W4] | a ledger's **history** of **entries**; an entry is a change (a run's start and end are entries). Retire **chain** and **log**; correct D43's "an entry is a run" |
| OM5 | where values live [W5] | **data manager** (owner's word, D44), and the kernel's service is called that too. Retire **store** (my service name was a slip) |
| OM6 | **table** [W6] | only the Python value a tool takes or returns (a DataFrame). A pick's shapes: cell, row, column, columns, all. `table id` → the step's **identity** |
| OM7 | **block** [W7] | the contents only; grammar.md says **grid** where it means the outline |
| OM8 | **state / status** [W8] | **status** at every level (cell, step, section, workflow, resource); retire **state**. The ledger's `state` table → `cells` |
| OM9 | cell statuses and markers [W9, S4, S12, S15] | **known, absent, pending, maybe, failed, blocked**; one marker each but known: `Absent`, `Pending`, `Maybe`, `Failed(why)`, `Blocked(why)`. No `Gap`, no `Unknown`, no *invalid* cell |
| OM10 | **stage / staged / plan** [W10] | assigning **stages**; **staged** is a status; making the grid is **planning**; it gives the **plan** |
| OM11 | **version** [W11] | **workflow version**, **step version**; a file's **content hash** |
| OM12 | **resource** [W12] | **resource type**, **resource definition**, **live resource**, **ready-made resource** |
| OM13 | **certainty** [W13] | **declared**, **written**, **observed**, **unknown** (and why) |
| OM14 | ways of writing [W14] | **shorthand** and **canonical form** only; retire surface, spelling, preset, longhand |
| OM15 | **argument / binding** [W15] | **argument**; "bound by name" as a verb |
| OM16 | **scope** [W16] | which cells a call gets; closure.md's CL1 says **the goals** |
| OM17 | **source** [W17] | an argument's source only; a tool that reads no step is a **loader** |
| OM18 | nest, unnest [W18] | the primitives are the names; **expand** and **widen** are shorthands for `unnest(into=…)`; retire **packing** |
| OM19 | following cells [W19] | **lineage** is what's recorded; **trace** follows it: `came_from`, `used_by` (cells), `reads`, `read_by` (steps); retire **row map** |
| OM20 | **said, problem, warning, refusal** [W20] | as glossary W20 |
| OM21 | **data step** [W21] | **load step**, so "data" is only a step's ledger and sheet |
| OM22 | the three kinds of action [§14] | **change**, **access**, **exploring** (and housekeeping, never recorded) |
| OM23 | the running words [§6] | **job**, **queue**, **worker**, **runner** |
| OM24 | the services' names [§1] | **parse**, **plan**, **run**, **data manager**, **resources**, **notify**, **save/load** |

### The model

| # | Decide | Recommended |
|---|---|---|
| OM25 | the pointer [S2, Q8] | kept by the ledger, set by each change; each entry records where it left it; a test checks they agree |
| OM26 | the plan [S3] | made by the *plan* service; held by the ledger, never saved |
| OM27 | where a step's name lives [S9] | the workflow's ledger (name → identity); the step reports it |
| OM28 | the recipe [S11, Q7] | worked out from the ledgers (the latest of each); saved beside them so it reads alone |
| OM29 | "worst" for section and workflow status [S6] | invalid › failed › running › queued › stale › staged › completed |
| OM30 | a step whose input was removed [Q6] | invalid, "input p was removed"; undoing the removal restores it |
| OM31 | resource status [§4.1] | defined, ready, failed; kept by the workflow's ledger |
| OM32 | the workflow's ledger follows the same rules [Q9] | yes, I1–I9 |
| OM33 | more services? [Q10] | none for now |
| OM34 | components.md and this page [—] | both kept: components.md the parts (owns, does, never knows); this page the interactions. Each fact on one page |

### Running

| # | Decide | Recommended |
|---|---|---|
| OM35 | the run rules RN1–RN7 [§6] | as written |
| OM36 | time limits [Q1] | calls in the kernel's process; a step with `mod.run.time_limit` runs its calls in another process |
| OM37 | several calls at once [Q2] | threads or processes, chosen by the modifier |
| OM38 | the sheet during a re-run [Q3] | the new run, filling; the old is one undo away |
| OM39 | two jobs asking for one step [Q4] | merged: run once, both wait |

### Exploring and references

| # | Decide | Recommended |
|---|---|---|
| OM40 | the exploring rules E1–E6 [§14] | as written |
| OM41 | a slow exploration [X-b] | through *run*'s queue, unrecorded, cancellable |
| OM42 | where exploring lives [X-c] | on the workflow: `wf.check`, `wf.explore` |
| OM43 | the browser's exploring [X-d] | the same rules |
| OM44 | the reference rules RF1–RF5 [§15] | as written; step.md §4, D39, X21 and reference.md change with them |
| OM45 | what a reference shows [RQ-a] | `.sheet` (narrowed) and each cell's status; no status of its own |
| OM46 | running a tool on a reference, outside the workflow [RQ-b] | `wf.explore(to_f(temp=top_f_values))`: exploring, never recorded |
| OM47 | re-running only some rows of a step, kept [RQ-c] | only `run(only="failed")` for now |

### Carried from step.md §12

| # | Decide | Recommended |
|---|---|---|
| OM48 | a reference by row number: what's at those positions now, or follow its rows [O1] | what's there now, for every reference |
| OM49 | `drop` stored as a drop [O3] | yes |
| OM50 | `.to_dict()`, `.to_frame()`, `.each()` [O4] | as named |
| OM51 | refusals list the lightest fix first [O5] | yes |
| OM52 | history's memory limit [O6] | a kernel setting |
| OM53 | a refusal always kept on the step as invalid, never raised [O7] | yes |
| OM54 | the methods model [O8] | next, built on this page's §8 once OM1–OM53 are answered |

**Numbering:** OM-numbers are this list's own, so they don't clash with decisions.md's D-numbers.

### 0.1 The owner's answers (2026-12-01), and what follows from them

**Decided**

| # | Owner | So |
|---|---|---|
| OM1 | "there are many kinds of references; a pick is a reference to cells from a previous step" | **reference** = any address; a **pick** = a reference to cells of an earlier step. Resource and storage references are the other kinds |
| OM2 | "agreed" | "output" isn't a noun |
| OM4 | "the ledger is a way to manage history … use whatever term is easiest to understand" | **history**, made of **entries**. Retire chain and log |
| OM5 | "fine, but I don't know the details of how it works" | **data manager**; its details are §5, to work through |
| OM6 | "we have steps and their ids, and a way to reference the table; a step used in an expression is always a reference to the data it's managing" | no **table** concept: a step's identity replaces table id; `wf["p"]` in an expression is a reference to all of p's sheet |
| OM7 | "the grid is the outline; I like that term for the actual axes of a sheet" | **grid** = a sheet's axes: its rows and columns, with their labels, ids and types |
| OM8 | "fine" | **status** at every level; retire state |
| OM11 | "fine" | workflow version, step version, content hash |
| OM14 | "sounds good" | shorthand and canonical form only |
| OM16 | "yeah" | scope is which cells a call gets |
| OM17 | "fine" | a tool that reads no step is a loader |
| OM18 | "fine" | nest and unnest are the names; expand and widen shorthands |
| OM19 | "we should be able to trace a reference to review exactly what cells mapped to what" | **trace** works on any reference, cell by cell, both ways: each cell's `came_from` and `used_by` |
| OM21 | "fine" | load step |
| OM23 | "fine" (to think about) | job, queue, worker, runner: provisional |

**Block (owner, new):** "a block is a nested list of cells, basically an
instantiation of a reference. It could be used for exploration or for running
tools."

| So | |
|---|---|
| **block** | the cells at a reference, taken out at one moment: a nested list (rows of cells), with no axes. A reference is the address; a block is what was there |
| a sheet | still the grid (axes) + a block (the cells): the block of the reference to the whole step |
| used | by exploring (look at the values, try a tool on them) and by running (what the runner delivers to a tool is a block, turned into the value the parameter takes) |
| to decide | does a block hold cells (a value or a marker, with status) or only values? Proposed: cells; delivering turns them into values, and a failed or pending cell is never delivered silently |

**Answered with a question back**

| # | Owner | Proposed |
|---|---|---|
| OM3 | "unsure: we have run or execution settings; should we have different terms?" | **Yes, different terms.** **run**: the action and the record of one running. **execution**: the modifier class for how each call is carried out (time limit, retry, pace, progress): `mod.execution.time_limit(…)` in place of `mod.run.time_limit(…)`. A syntax change |
| OM9 | "need to check if that has meaning" | **Checked in the code** (table.py `CELL_STATES`): absent, known, maybe, pending, blocked, failed, **invalid**. Two findings: **invalid** is used, for a cell whose value couldn't be saved (saving.py:381), so S12 was wrong; and **maybe** means two things: in the code, a filter test that couldn't be decided because of a gap (TK9); in step.md, a planned row that may not exist. Proposed: keep **maybe** for the planned row; the undecided filter test is **failed** with why (or its own word); the unsaveable value is **lost**, "couldn't be saved: refresh to make it again" |
| OM10 | "a step is staged if it has a currently valid expression that hasn't been run; you are updating the sheet: it's a staging table" | **staged** = a valid expression not yet run; its sheet shows the plan (the **staged sheet**). Is "staging table" a term you want? Proposed: "staged sheet", since "table" is retired (OM6) |
| OM12 | "we can further define resource in the object model" | yes: a section of its own (type, definition, live, ready-made; status; who builds it) |
| OM13 | "this was meant for the parser to map shorthand expressions to the canonical form" | two uses, one word each: what the **parser** may use is what's known when written (the tools' declared types, D38). **certainty** is how sure the grid is of each fact: **declared** (a type), **observed** (after a run), **unknown** (and why). "written" dropped |
| OM15 | "not sure; I think we used it to map the grid's header to tool parameters when the cell contains the argument we want" | two words, two things: an **argument** is `parameter=source` in the expression; a **binding** is how core matched a column to a parameter (by name, by position), and it's said. Both kept |
| OM20 | "not sure these are status" | right, they aren't. A status is a word with a **why**. The why is made of **problems** (what makes it invalid, each with its fix) and **warnings** (worth knowing, still usable). **said** belongs to the expression (the choices made opening a shorthand). **refusal** retired as a noun: a refused expression is a step with a problem (OM53) |
| OM22 | "trying to think of others" | open |
| OM24 | "yes, need these; not sure the data manager and resources are services" | agreed, they aren't quite: they **hold** something. Proposed split: the kernel has **services** that do work and keep nothing about the objects (parse, plan, run, notify, save/load) and **managers** that hold things for the workflow (the **data manager**: values; the **resource manager**: live resources). **Owner: "yeah, they are part of the workflow."** So the managers belong to the workflow, beside its steps, sections and resources; the kernel keeps the services. To confirm: this moves the data manager and the live resources out of the kernel, where step.md §0 and components.md put them |
Once answered, each is entered in decisions.md as D46 onward.

### 0.2 The owner's answers (2026-12-03): the ledger

| # | Owner | So |
|---|---|---|
| OM25 | "kept, and checked" | the ledger keeps the cursor (the pointer into the frame stack) as a field; each history entry records where it left it; a test checks the two always agree |
| OM27 | "the workflow's ledger" | the workflow keeps name → identity; the step reports its name; a step's own ledger never hears about renames |
| OM26 | "I believe we made a hash for the kernel: if it changed, then we change it; but I'm not sure how to implement" | **the plan is saved, keyed by a hash, and made again only when the hash differs** (proposed below) |
| OM28 | "we would export the workflow file (JSON) or the workflow session" | **two exports** (proposed below) |

**OM26: the plan key** (proposed). The hash remembered is the catalog's
version (`catalog.py`: `describe()` hashes every tool's signature, resource
type and word, and changes when any of them does). The plan works the same
way as a run key:

```
plan key = hash( the step's canonical text,
                 the signatures of the tools it uses   (names, parameter types, return type: not their code),
                 each input's plan key )               (so a change upstream reaches it)
```

| On load | |
|---|---|
| a step's saved plan has the same plan key | used as it is: nothing re-planned |
| the key differs (a tool's types changed, an input's plan changed) | planned again by the *plan* service, and said ("re-planned: to_f's return type changed") |

A tool's **code** changing doesn't change its plan (the run key catches that:
the step goes stale); its **types** changing does. First version: the
catalog's whole version as the tool part (simple, re-plans more than needed);
then each tool's own signature hash.

**OM28: two exports** (proposed, from the owner's answer):

| Export | Holds | For | Today |
|---|---|---|---|
| **the workflow file** (`.json`) | the recipe only: each step's name, canonical expression and notes, in order; sections; resource definitions (secrets by name); small load steps inline, big ones by path | sharing, version control, rebuilding the workflow from scratch: readable alone, runs nothing | not separate: today's `workflow.json` sits inside the session folder and also lists the store's outputs |
| **the workflow session** (a folder) | everything: the workflow file, the ledgers (histories, runs, frame stacks), saved plans with their keys, the data manager's folder | picking up exactly where you left off, undo included | built in part: `saving.py` writes `workflow.json`, `report.json`, `tables/` |

The recipe is never stored apart from the ledgers: **the workflow file is
made from them** (the latest entry of each) when exported. Loading a workflow
file makes fresh ledgers, one entry per step; loading a session restores
them.

## 1. Two kinds of part: objects and services

**Objects** decide *what* happens and keep the record. **Services** make it
happen and keep nothing about the objects. Objects never call each other
directly: they go through a service.

### The objects

| Object | One per | Its job | Owns |
|---|---|---|---|
| **workflow** `wf` | kernel | the front door for structure: which steps, in what order, named what; its sections; its resources | its steps, sections and resources; its own ledger (add, remove, rename, move a step; sections; define, change, remove a resource) |
| **step** `wf["f"]` | step | the front door for one step: passes everything to its ledger | nothing |
| **resource** `wf.resources["db"]` | resource defined | something tools use (a database, a model, a folder), as the workflow defines it: a name, a type, its settings, its secrets by `env` name | its definition (an entry in the workflow's ledger); its status (kept by the workflow's ledger). Never the live object: that's the *resources* service's |
| **section** `wf.sections["clean"]` | section | consecutive steps, run and shown as one | its name, first and last step (entries in the workflow's ledger) |
| **ledger** | step | **the step's manager**: records every change, keeps the status, presents the sheet | history, runs, pointer, status |
| **sheet, cell** | (views) | what the ledger presents | nothing |

### The kernel's services

| Service | Does, for the objects | Owns | Underneath | Today |
|---|---|---|---|---|
| **parse** | written text → canonical expression, what was said, problems | nothing | the resolver (pure, `lang`) | built (`surface.open_`) |
| **plan** | an expression + its inputs' grids → the plan | nothing | the planner (pure, `lang`) | built, partly (a schema, not a grid) |
| **run** | takes a request, makes a job, queues it, runs it, cancels it, reports progress | the queue, the running job | the worker, the runner | the runner only: no queue, no worker, cancel not reachable |
| **store** | values in and out by id; where they live (memory, disk, your files) | the values | the data manager | none: each run is one table in memory |
| **resources** | the live object for one of the workflow's resources, built from its definition on first use, handed to tools; reports built or failed to the workflow's ledger | the live objects | — | built |
| **notify** | "I changed" from one ledger to the ledgers that read it; events out to you | who reads whom; who's listening | — | partly (`kernel._changed`) |
| **save, load** | the workflow and its ledgers to a folder and back; ends interrupted runs on load | nothing | — | built (`kernel.save`, `Kernel.load`) |

```
                        you (Python, the UI)
                         │              ▲
              asks, changes             │ status, sheet, events (via notify)
                         ▼              │
OBJECTS     workflow ──► step ──► LEDGER (one per step: history · runs · pointer · status)
              │  ├──► sections
              │  └──► resources (definitions · status)
              └──► its own ledger (structure, sections, resource definitions)
                                   │   ▲
                         requests  │   │  reports
                                   ▼   │
SERVICES   ┌─────────────────────── KERNEL ───────────────────────────────┐
           │  parse   plan   run (queue · worker · runner)   store        │
           │  resources   notify   save/load                             │
           └───────────────────────────────────────────────────────────────┘
```

## 2. The rules of interaction

| # | Rule |
|---|---|
| I1 | **You talk only to the objects**: the workflow and its steps. Kernel-wide things (the queue, memory) are the one exception, on `k` |
| I2 | **A step passes everything to its ledger.** It holds nothing, so it can never disagree with it |
| I3 | **The ledger is the only thing that changes its step's record, and the only source of its status and its sheet** |
| I4 | **Objects never call each other: they go through a service.** A ledger asks *parse*, *plan*, *run*; it hears about its inputs through *notify* |
| I5 | **Services do the work and keep no record of the objects.** Each owns only its own things: the queue, the values, the live resources, who listens to whom |
| I6 | **Services report; ledgers record.** *run* tells a ledger "started", each call's outcome, "ended"; the ledger decides what that makes the status |
| I7 | **Values move only inside the services** (runner ↔ store) **and out to the sheet.** Everywhere else, only ids |
| I8 | **Parse and plan stay pure.** They wrap the `lang` functions, which the browser calls directly with no kernel (D3, D27) |
| I9 | **Everything you're told comes from a ledger**, carried by *notify* |

## 3. The messages

| From → to | Message | Gives back |
|---|---|---|
| you → workflow | `wf["f"] = …`, insert, remove, rename, move, section, define; `wf.undo()` | the step, or the workflow's status |
| workflow → its ledger | record a structure change | — |
| workflow → a new ledger | create (a new identity) | the step |
| you → step → ledger | set the expression or notes; `run()`, `cancel()`, `clear()`, `refresh()`, `undo()`, `redo()` | the status |
| you → step → ledger | `status`, `data.sheet`, a cell, history, runs | the answer (access: nothing recorded) |
| ledger → **parse** | open this written text | the canonical expression, what was said, problems |
| ledger → **plan** | plan this expression against my inputs' grids (plan asks their ledgers) | the plan, or problems |
| ledger → **run** | run me; cancel me | a job |
| **run** → ledgers | **queued**; **started** (the new run); each call's outcome (with its value's id); **ended** (completed, cancelled, refused) | — |
| **run** (runner) → **store** | store this value; fetch this input value (at its pinned version) | an id; the value |
| you → workflow | `wf.define("db", ClinicalDB, url=…, api_key=env("DB_KEY"))`; change or remove it | the resource |
| **run** → **resources** | the live object for `res["db"]` | the live object (built from the workflow's definition if it isn't yet) |
| **resources** → workflow's ledger | "db built", or "db failed: why" | — (the resource's status becomes ready or failed) |
| workflow's ledger → **notify** | "db changed" (its definition) | — (every step that reads `res["db"]` becomes stale; the live object is rebuilt on next use) |
| ledger → **store** | fetch these ids (to present); keep these while a run reads them | the values; — |
| **store** → ledger | "I dropped this id" (it can be re-made) | — |
| ledger → **notify** | "I changed" (my version is now n); "my status changed" | — |
| **notify** → readers' ledgers | "your input p changed" | — (each re-plans; its status becomes stale) |
| **notify** → you | events: status changed, cells filled | — |
| you → **save, load** (`k.save`, `Kernel.load`) | save to a folder; load from one | a report; the kernel |

## 4. The ledger

One per step. **It manages the step:** it records, it keeps the status, it
presents the sheet, and it asks the services to act.

| Part | Is |
|---|---|
| **history** | every change, in order, only added to: what, who, when, where it left the pointer |
| **runs** | every run kept, by run key. A run being made fills in as calls finish; once ended it never changes |
| **pointer** | which run the sheet shows, or the plan. **The sheet is the pointer's run, laid out** |
| **status** | the step's status and why, kept up to date by every message the ledger gets |
| **plan** | the run not yet made, from the *plan* service |

**A run** holds: its key; what it read (each input at its version); its grid;
its calls and how each went; which cells didn't succeed and why; and, for
its values, the store's ids.

### 4.1 How the ledger keeps the status

| The ledger gets | Step status becomes |
|---|---|
| an expression set (parse and plan say no problems) | **staged** |
| an expression set (parse or plan give problems) | **invalid**, each problem with its fix |
| from *notify*: "your input changed" | **stale**, "p changed" (if its pointer's run read an older version) |
| from *notify*: "your input is invalid" | **invalid**, "input p is invalid" |
| from *run*: **queued** | **queued** |
| from *run*: **started** | **running** |
| from *run*: **ended**, completed | **completed**, or **failed** if any cell failed or is blocked ("2 of 300 cells failed: …") |
| from *run*: **ended**, cancelled | **stale**, "the last run was cancelled" |
| from *run*: **ended**, refused | **invalid**, the refusal and its fix |
| `clear()` | **staged** |
| `undo()` / `redo()` | whatever the run the pointer returns to gives, checked against the inputs' versions now |

**The check that keeps it honest:** apart from *queued* and *running*, the
status kept always equals what the history and runs give when worked out from
scratch. That's a test. On load, *save/load* ends any run that started and
never ended, as cancelled ("interrupted").

**Cell status** is part of the run: known, absent, pending, maybe, failed,
blocked. **Resource status** is kept by the workflow's ledger, from what the
*resources* service reports: **defined** (not built yet), **ready**,
**failed** and why (a missing type, a missing `env` variable: D26); a step
that reads a failed resource is invalid, naming it. **Section and workflow status:** the workflow asks its steps'
ledgers and takes the worst: invalid › failed › running › queued › stale ›
staged › completed.

### 4.2 How each change moves the pointer

| Change | The pointer goes to |
|---|---|
| set the expression | the run kept for this expression and these inputs, if any; else the plan |
| run starts | the new run, which fills in as calls finish |
| `clear()` | the plan |
| `undo()` / `redo()` | where the entry before / the redone entry left it |
| an input changes | **doesn't move**: the values stay, the status says stale |

## 5. The store service (the data manager)

**A coat check for values.** The runner hands in a value and gets a ticket
(an id). The ledger keeps the tickets. To present the sheet, the ledger hands
in tickets and gets the values back.

| It does | |
|---|---|
| store | a value in, an id out. Same content, same id: stored once |
| fetch | an id in, the value out, from memory, disk or your file |
| place | memory while shown or read by a run; disk when memory runs short (oldest, stale first) |
| keep or drop | never drops data you loaded, or what a run is reading; may drop what a run can re-make, and tells the ledger |

A value not in memory shows on the sheet as `Stored(…)` until opened.

## 6. The run service

| Part | Is |
|---|---|
| **job** | one request: the step, and before it every step it reads that isn't current, in order; who asked; its cancel; its progress |
| **queue** | the kernel's jobs, oldest first |
| **worker** | one per kernel; one job at a time; for each step: tells its ledger *started*, has the runner make the calls, reports each outcome, then *ended* |
| **runner** | one step's calls: deliver → tool → land; values to *store* |

| # | Rule |
|---|---|
| RN1 | One worker per kernel, one job at a time; kernels never wait for each other |
| RN2 | A step already current when its turn comes is skipped (its run key): the pointer moves, nothing runs |
| RN3 | A run reads its inputs at pinned versions; *store* keeps them until it ends |
| RN4 | Edits never wait. A step whose own expression changes while queued or running is cancelled; one whose input changes finishes and ends stale |
| RN5 | Only *started* and *ended* are history entries; each call's outcome fills the run and moves the progress |
| RN6 | Cancel is between calls: cells not reached stay pending, "cancelled"; the partial run is kept and can be undone |
| RN7 | An input that ends failed doesn't stop its reader (its cells are blocked where they need the failed ones); one that ends invalid or cancelled stops the job, said |

## 7. The flows

Each a chain of messages; **services in bold**.

**Assign** `wf["f"] = to_f(temp=wf["p"]["temp"])`
you → workflow → f's ledger → **parse** (canonical, said) → **plan** (against p's grid) → history: *expression set* → pointer: plan → status: staged → **notify**: "f changed" to f's readers, and an event to you.

**Run** `wf["f"].run()`
f's ledger → **run**: a job [p, f] → p's and f's ledgers: *queued* → p: *started* … *ended* → f's ledger: *started*, pointer on the new run, status running → each call: runner → tool → **store** (an id) → f's ledger fills the cell → **notify**: event → *ended* → status completed or failed → **notify**: "f changed".

**Look** `wf["f"].data.sheet`
f's ledger: the pointer's run → for each cell shown, its status; if known, its id → **store** fetches → the sheet. Nothing recorded.

**Cancel** `wf["f"].cancel()`
f's ledger → **run** → the worker stops after the current call → f's ledger: *ended: cancelled* → status stale, "the last run was cancelled".

**Edit an input during a run**
you → p's ledger: *expression set* → **notify** → f's ledger: "p changed" → f is running: it keeps reading p's old version (pinned by **store**) → f *ended* → status stale, "p changed".

**Undo** `wf["f"].undo()`
f's ledger: history *undo* → pointer back to where the previous entry left it → status worked out for that run → **store** fetches its values if they were moved to disk.

**Memory runs short**
**store** moves values to disk (or drops re-makeable ones) → tells the ledgers that hold those ids → those cells show `Stored(…)`; statuses don't change.

**Load after a crash**
**save/load** reads each ledger → a run *started* and never *ended* is ended as cancelled, "interrupted" → statuses worked out.

## 8. Syntax: for the owner to describe

| To | Proposed |
|---|---|
| status, at each level | `wf.status`, `wf.sections["clean"].status`, `wf["f"].status`, a cell's `.status` |
| the sheet | `wf["f"].data.sheet` |
| the history, the runs, the pointer, the plan | `wf["f"].data.ledger.history`, `.runs`, `.pointer`, `.plan` |
| show an older run by hand | ? |
| one cell, and why | ? |
| run, without waiting | `wf["f"].run()` blocks (Ctrl-C cancels); `job = wf["f"].run(wait=False)` |
| a job | `job.status`, `job.progress`, `job.cancel()`, `job.wait()`, `job.events()` |
| cancel | `wf["f"].cancel()` |
| the services directly | `k.jobs` (run); ? (store: memory, where values are); ? (notify: listening to events) |
| open a stored value | ? |
| undo, redo | `wf["f"].undo()`, `.redo()`; `wf.undo()`, `.redo()` |
| save, load | `k.save(path)`, `Kernel.load(path, …)` |
| a resource | `wf.define("db", Type, **settings)` (built); `wf.resources["db"]`, its `.status`, which steps use it: ? |

## 9. Open

| # | Question | Proposed |
|---|---|---|
| Q1 | Time limits: cancel between calls can't stop a call that hangs; stopping one needs the calls in another process (tools and values must pickle) | the kernel's process by default; another process for a step with `mod.run.time_limit` |
| Q2 | Several calls at once (`mod.run.pace(at_once=8)`) | threads or processes, chosen by the modifier |
| Q3 | During a re-run, the new run filling, or the old values until it ends? | the new run (§4.2); the old is one undo away |
| Q4 | Two jobs asking for the same step | merged: run once, both wait |
| Q5 | A narrowed step's status (`wf["f"][0:2].status`) | the step's, with counts for those cells |
| Q6 | A step whose input was removed | invalid, "input p was removed"; undoing the removal restores it |
| Q7 | The recipe: saved apart from the ledgers, or worked out from them? | worked out (the latest of each), saved beside them so it can be read alone |
| Q8 | Each history entry records where it left the pointer, and the ledger also has the pointer: one fact twice? | the pointer is the latest entry's; kept as a field for speed, checked by a test |
| Q9 | Does the workflow's ledger use the services the same way (parse to check a rename's rewrites, notify for structure changes)? | yes: the same rules, I1–I9 |
| Q10 | Any other services? (validation of resource definitions, the catalog's description, auth is the app's) | to decide |

## 10. The rules that make it sound (each to be a test)

*Restored from the first draft, brought in line with the owner's answers
since (the ledger keeps the status; the kernel's services).*

| # | Rule |
|---|---|
| M1 | **One parent.** Every object is in the tree once: kernel → workflow → steps, sections, resources → a step's expression and data → ledger and sheet → cells. Only references cross it |
| M2 | **One word, one meaning**, as in [glossary.md](glossary.md) |
| M3 | **Each fact stored in one place.** Stored: the ledgers' histories and runs, and the values (in *store*). The ledger also keeps its pointer and status, and each must always equal what its history and runs give, worked out from scratch (*queued* and *running* aside) |
| M4 | **The ledger holds no values**, only ids. A value is in *store*, or a literal in an expression |
| M5 | **Every change is one entry in one ledger**: the step's, or the workflow's for structure, sections and resources. Access writes nothing. Housekeeping writes nothing |
| M6 | **History only grows**: undo and redo are entries |
| M7 | **A run never changes once it has ended** |
| M8 | **Everything refers to a step's identity.** Names appear only in text, rewritten on a rename |
| M9 | **A pick reads only steps before its own** (the workflow is a DAG) |
| M10 | **Presenting is a function**: the same pointer, runs and loaded values give the same sheet |
| M11 | **One marker per cell status but known**, and nothing else draws a marker |
| M12 | **Objects never call each other; services keep no record of the objects** (I4, I5) |

## 11. Contradictions inside step.md, found building this

*Restored from the first draft. Each breaks a rule above; each needs the
owner's answer before this page replaces step.md.*

| # | step.md says | and also | Breaks | Proposed |
|---|---|---|---|---|
| S2 | the pointer is "worked out each time" (line 90) | "set by each action, recorded" (line 126) | M3 | kept by the ledger, set by each change; each history entry records where it left it; a test checks they agree (Q8) |
| S3 | the plan is one of the ledger's structures (line 125) | "never stores … the plan" (line 176) | M3 | worked out by the *plan* service; the ledger may hold it, never saves it |
| S4 | an `Unknown(why)` marker (line 468) | "nothing drawn where rows or columns aren't known" (line 563) | M11 | no `Unknown` marker: unknowns are the grid's certainty (the header, `?` in the index); cells in a `?` row are *maybe* |
| S9 | name is a part of the step (§4's tree) | a rename is the workflow's change (§0) | M5 | the workflow's ledger keeps name → identity; the step reports its name |
| S11 | name, notes, expression are **[recipe]**, saved in the workflow | they're also entries in ledgers | M3 | the ledgers are the truth; the recipe is worked out from them (the latest of each), saved beside them so it reads alone (Q7) |
| S12 | the cell states include *invalid* (§2) | no rule makes a cell invalid | M2 | *invalid* is a step's status, not a cell's |
| S14 | status at `wf["f"].data.ledger.status` (§4, §5) | reference.md, guide.md, components.md: `wf["f"].status` | M2 | `wf["f"].status`, kept by the ledger (owner, 2026-12-01) |
| S15 | cell states: known, absent, pending, failed, blocked, maybe, invalid (§2) | markers: Pending, Failed, Blocked, Maybe, **Gap**, **Unknown** (§5) | M11 | cell status: known, absent, pending, maybe, failed, blocked; markers `Absent`, `Pending`, `Maybe`, `Failed(why)`, `Blocked(why)` |
| S16 | "output" isn't a noun (§2, D43) | plan piece 8 (built) put "an output" in core's messages | M2 | piece 8's wording redone: a **run**, or a step's **data** |

## 12. One step, through time

*Restored from the second draft; the services named.*

`f = to_f(temp=wf["p"]["temp"])`, three rows. Row 1 is too hot.

| # | You do | f's history gets | f's runs | Pointer | *store* | Sheet | Status |
|---|---|---|---|---|---|---|---|
| 1 | `wf["f"] = to_f(…)` | expression set (after *parse*, *plan*) | — | plan | — | `Pending` ×3 | staged |
| 2 | `wf["f"].run()` | run started, run ended | R1: read p@v1; row 1 failed | R1 | `#a1` = [50.0, 68.0] | 50.0 · ✗ too hot · 68.0 | failed |
| 3 | `p` changes (in p's ledger; *notify* tells f) | — | — | R1 | — | the same | **stale**: "p changed" |
| 4 | `wf["f"].run()` | run started, run ended | R2: read p@v2 | R2 | `#b2` = [52.0, 60.0, 70.0] | 52.0 · 60.0 · 70.0 | completed |
| 5 | `wf["f"].undo()` | undo (the run) | — | **R1** | `#a1` fetched again if it was moved to disk | 50.0 · ✗ · 68.0 | stale: "p changed" |
| 6 | `wf["f"].redo()` | redo | — | R2 | — | 52.0 · 60.0 · 70.0 | completed |
| 7 | `wf["f"].clear()` | clear | (R1, R2 hidden; dropped later by *store*'s housekeeping) | plan | — | `Pending` ×3 | staged |

## 13. One run, with an edit in the middle

*Restored from the second draft.* `f` reads `p`; `p` is stale. 300 rows.

| # | Happens | *run* (queue, worker) | p's ledger | f's ledger | f's sheet | f's status |
|---|---|---|---|---|---|---|
| 1 | `job = wf["f"].run(wait=False)` | job J1 [p, f] queued | queued | queued | old values | queued |
| 2 | the worker takes J1, runs p | J1: p | started · ended | — | old values | queued |
| 3 | f starts | J1: f | — | started; pointer → the new run | `Pending` ×300 | running |
| 4 | 140 calls done | J1: f, 140/300 | — | (no entries: the run fills) | 140 filled, 160 `Pending` | running |
| 5 | you edit `p` | — | expression set; *notify* tells f | "p changed" noted | still filling (RN3: it reads p's old version) | running |
| 6 | f finishes | idle | — | ended: completed | 300 filled | **stale**: "p changed" |
| 7 | `wf["f"].undo()` | — | — | undo | the run before J1 | stale |

## 14. Exploring: outside the workflow

*Owner, 2026-12-01: "there are calls and components that may be used for
exploration and live construction of a solid workflow, but are not actually
part of it: exploring, running tools, etc." Builds on D1 ("explore before
they decide to make it a step"), D2 (`explore`), D11 (`check`), D27.*

### 14.1 Three kinds of action

| Kind | Does | Recorded | Touches the workflow |
|---|---|---|---|
| **change** | changes what the workflow or a step is, or what it made | an entry in one ledger | yes |
| **access** | reads what the workflow and its steps hold | never | reads only |
| **exploring** | computes something to help you build: tries a tool, checks an expression, runs on a few rows | **never** | **never**: no entry, no version, nothing stale, no run kept |

(Housekeeping, *store* moving values, stays as it was: never recorded.)

### 14.2 What's exploring

| Call | Uses | Today |
|---|---|---|
| a tool called with values, `scale(3)` | the function itself | built (D1) |
| an expression run with values only, `expr.run()` | *run*'s runner | built (D27) |
| a cheap tool the browser runs itself (`run_at_declaration=True`) | the `lang` layer, no kernel | built in core; the browser: later |
| `wf.check(expr)`: what assigning it would give | *parse*, *plan* | target (piece 2); `k.check` in D11 |
| `explore(expr, rows=…)`: run it on a few rows of the workflow's data | *parse*, *plan*, *run*, *store* (reading only) | proposed (D2); not built |
| a resource tried on its own: check it connects, browse what it holds | *resources* | proposed (ui-requirements) |

### 14.3 The rules

| # | Rule |
|---|---|
| E1 | **Exploring never writes a ledger**, never sends *notify*'s "I changed", and never changes a version or a status |
| E2 | **It may use the services**: *parse*, *plan*, *run*, *resources*, and *store* for reading the workflow's values. It's the one caller of the services that isn't a ledger |
| E3 | **What it makes isn't kept.** Its values are handed back to you and never get an id a ledger holds; a run key is never written for it |
| E4 | **It reads the workflow as it is now**: each step's current sheet. A step that hasn't run gives its plan, said |
| E5 | **Making it real is a change**: "add as a step" sends the same text as `wf["g"] = …`, and from there it's a step like any other (D2) |
| E6 | **It can't break the workflow**: whatever it does, the workflow, its ledgers and its statuses are exactly as before |

### 14.4 Open

| # | Question | Proposed |
|---|---|---|
| X-a | reference.md lists `wf["f"][0:5].run()`, "try a slow function on a few rows". | **Answered** (owner, 2026-12-01): `wf["f"][0:5]` is a reference, not the step, and a reference isn't run (§15). Trying a function on a few rows is exploring, on a reference: how it's written is open (§15.4) |
| X-b | A slow exploration: does it go through the kernel's queue (so it can be cancelled, and doesn't run beside a job), or run apart? | through *run*'s queue as an unrecorded job: cancellable, one at a time with the rest |
| X-c | Where exploring lives in the syntax: on the workflow (`wf.explore`, `wf.check`), on the kernel (`k.explore`, D2), or free functions? | on the workflow, since it reads the workflow's data: `wf.check`, `wf.explore` |
| X-d | Is exploring by the browser (the `lang` layer, no kernel) the same kind, under the same rules? | yes: E1–E6 hold trivially, there's no ledger to write |

## 15. Steps and references

*Owner, 2026-12-01: "that is on a reference to the data, not a run of a
step. You can run a step but not a reference. You could also assign a
variable outside the workflow, like `top_f_values = wf["f"][0:5]`."*

### 15.1 Two different things

| | **step** `wf["f"]` | **reference** `wf["f"][0:5]`, `wf["f"]["temp"]`, `wf["p"]` in an expression |
|---|---|---|
| is | an object in the workflow: expression, metadata, data | an address of cells in one step's sheet (a pick) |
| part of the workflow | yes | **no**: it points into it. Held in a variable (`top_f_values = …`), it's yours, outside the workflow |
| run, clear, refresh, undo, cancel | yes | **never** |
| has a ledger, a history, a status of its own | yes | no: its cells have statuses, read from the step's ledger |
| look at its cells (access) | its whole sheet | the sheet, narrowed to those cells, read live |
| in an expression | — | yes: what an argument reads |
| assigned as a step, `wf["g"] = wf["f"][0:5]` | — | yes: a linked copy, a step of its own (a change) |
| explored with (§14) | — | yes |

**Narrowing a step gives a reference.** `wf["f"]` asked anything is the step;
`wf["f"][…]` is a reference. Inside an expression, `wf["f"]` is a reference to
all of f's cells.

### 15.2 The rules

| # | Rule |
|---|---|
| RF1 | **Only a step is run.** A reference has no `run`, `clear`, `refresh`, `undo` or `cancel`; asking for one is refused, naming the step (`wf["f"].run()`) or exploring |
| RF2 | **A reference is live**: an address, never the values. Looking at it reads the step's sheet now, wherever the pointer is |
| RF3 | **A reference held in a variable is outside the workflow**: making it, keeping it or dropping it is never recorded and changes nothing (§14, exploring) |
| RF4 | **A reference names a step by its identity**: a rename doesn't break `top_f_values`; a removed step makes it say so when read |
| RF5 | **A reference is never a value**: iterating, `len`, arithmetic are refused, naming the fix (built today, X23, X24) |

### 15.3 What changes from today (checked by running, 2026-12-01)

`wf["p"][0:2]` and `wf["p"]["temp"]` today return a **`Step`**, with
`.run()`. This page makes them a reference. That's a change in behaviour, and
it contradicts:

| Where | Says |
|---|---|
| step.md §4 | "Narrowed, `wf["f"][0:2]["x"]`, it is still the step, for those cells: its data narrows with it" |
| decisions.md D39 | "narrowed, still the step" |
| cleanup.md X21 (DONE) and its probe | "narrowing keeps the step" |
| reference.md, Step | "Selecting gives the same step, narrowed"; `f[0:5].run()` "runs only the cells selected" |
| Q5 above | a narrowed step's status: no longer a question; a reference's cells have statuses, the step has one |

### 15.4 Open

| # | Question | Proposed |
|---|---|---|
| RQ-a | What a reference offers to look at: `top_f_values.sheet`, `.cells`, `.status` counts? | `.sheet` (the narrowed sheet) and each cell's status; no status of its own |
| RQ-b | Trying a tool on a reference outside the workflow: `to_f(temp=top_f_values)` is a declaration (D38, X1), not a run. How do you run it? | `explore(to_f(temp=top_f_values))`, or `.run()` on the expression, as with values (D27): exploring, never recorded |
| RQ-c | Re-running part of a step (only some rows) for real, kept in its ledger: wanted at all, beside `run(only="failed")`? | only `run(only="failed")` for now |

## 16. Reference and instance

*Owner, 2026-12-01: "help me understand references. Isn't everything a
reference at a different abstraction? How are we defining a reference versus
the actual instance?"*

### 16.1 In Python, yes, everything is a reference

Every Python variable refers to an object, so at that level everything is a
reference. That's not the meaning here. In this model **reference** is
narrower: **an address, inside the workflow, of something that holds
content, which is looked up when it's used.**

### 16.2 The two

| | **instance** | **reference** |
|---|---|---|
| is | a thing in the model: it has its own identity, and it holds something or does something | an address: it names an instance (or part of one) by identity, and holds nothing |
| where | in the tree (§10, M1): one parent | outside the tree: it points across it; any number can point at one instance |
| you can | act on it (run, undo, define) | **resolve** it: look up what's there **now** |
| made or dropped | a change, recorded | never recorded: making, keeping or dropping one changes nothing |
| examples | the workflow, a step, a ledger, a run, a value in the data manager, a live resource | a pick `wf["p"][0:5]["temp"]`, a resource reference `res["db"]`, a storage reference (an id in a run) |

**The test:** do you act on it, or look up what's at it? You run a step, so a
step is an instance. You read the cells at a pick, so a pick is a reference.
That's the same rule as "you can run a step but not a reference" (§15).

### 16.3 Resolving: reference → what's there now

| Reference | Resolved through | Gives |
|---|---|---|
| a **pick** `wf["p"][0:5]["temp"]` | p's ledger (its pointer) and grid, then the data manager | a **block**: the cells there now (owner: "an instantiation of a reference") |
| a **resource reference** `res["db"]` | the resource manager | the **live resource** |
| a **storage reference** `#a1` | the data manager | the **value** |

A reference is **live**: resolve it later and you may get something else,
because the step ran again. A block is **a moment**: it's what was there when
it was taken, and it doesn't change.

```
reference  ──resolve (now)──►  block / value / live resource
(address, holds nothing)        (what was there, at that moment)
```

### 16.4 Where it gets confusing, and how it's settled

| Case | Settled as |
|---|---|
| `wf["f"]` in Python: the step object holds nothing itself (a facade, I2) | still an **instance**, because you act on it: it's the step, held. It isn't an address you resolve |
| `wf["f"]` inside an expression | a **reference**: a pick of all of f's cells (OM6) |
| the sheet, a cell | **views** of an instance (the step's data), made by the ledger. You look at them; you don't resolve them, and they aren't kept |
| a block | not a reference and not part of the workflow: a moment's copy of cells, yours to explore with or hand to a tool |
| the ledger's ids | storage references: the ledger never holds the value, only where it is (M4) |

### 16.5 To decide

| # | Question | Proposed |
|---|---|---|
| RI1 | the word for resolving a reference | **resolve** (a pick resolves to a block) |
| RI2 | how you take a block from a pick | `top_f_values.block`: the cells now, as a nested list of cells |
| RI3 | "view" as a word for the sheet and a cell (neither instance nor reference) | yes: a **view** is made by the ledger when asked, and never kept |

*Owner, 2026-12-01, on RI1–RI3: "unsure of those." Left open.*

## 17. Trace and lineage

*Owner, 2026-12-01: "I want a method to trace data back from cell to cell
using the expression, knowing which components do expansions and
reductions"; "I could see the trace method being used to create the lineage
object"; "the goal would be knowing any pick from the current state should
enable me to trace where it came from."*

### 17.1 The goal, and the idea

**Goal:** for any pick of the current state, `trace` says, cell by cell, where
its cells came from (and, forward, where they went), step by step back to the
sources, and which component of each expression made each link.

**The idea:** the canonical form is fully explicit (D42), so **each component
of an expression is a rule** for how input cells become output cells. Tracing
walks an expression backwards, component by component: undoing
`value(r, c) = made_c( tool( arguments( call(r) ) ) )` from the outside in.
**Lineage is what a trace builds, never stored.**

### 17.2 Each component's rule

| Component | Kind | Maps | Its specifics come from |
|---|---|---|---|
| a pick's columns, `[…]["temp"]` | select | column ← column | **the expression** |
| a pick's rows by position, `[0:5]` | select | row ← row | **the expression** |
| `calls.each_row()` | 1 : 1 | row r ← input row r | **the expression** |
| `nest(over="all")`, `calls.once()` | **reduction** | one cell ← every row | **the expression** |
| `nest(over=window(n))` | reduction | row r ← rows r−n … r | **the expression** (in the input's order) |
| `input.convert`, `output.rename`, `output.keep_input` | 1 : 1 | the same cell | **the expression** |
| a pick's rows by a condition | filter | row ← row, some dropped | the inputs' values (pinned: re-derivable) |
| `calls.each_group(by=…)`, `nest(over="group")` | reduction | one row per group ← its rows | the inputs' key values (pinned: re-derivable) |
| `core.join(on=…)` | combine | row ← a left row + a right row | the inputs' keys (pinned: re-derivable) |
| `core.take` sort | reorder | row ← an input row | the inputs' values (pinned: re-derivable) |
| `output.unnest(into="rows")` | **expansion** | rows ← one row, item k | **the tool's result**: recorded by the run |
| `output.unnest(into="columns")` | expansion | columns ← one cell's keys | **the tool's result**: recorded by the run |
| `output.keep_if()` | filter | row ← row, or dropped | **the tool's result**: recorded by the run |

Three sources, and only the last must be stored: what **the expression**
says is never stored; what **the inputs** decide can be worked out again
from the inputs at the pinned versions (and may be recorded, for speed);
what **the tool** decided can't be worked out without calling it again, so
the run records it.

### 17.3 What the ledger stores for it

| Stored, per run | For |
|---|---|
| **read**: each input step → the version it read | going to exactly the cells this run saw, even after the input has run again |
| **row facts**: for each output row, the input row(s), group or item it came from | the specifics the tool decided (and, for speed, those the inputs decided) |
| the grid's row and column ids | naming each cell exactly |

Today's `Lineage` (table.py) holds the row facts **and** each column's
scope; the scope is what the expression says, so it could be worked out
instead of stored.

### 17.4 The guarantees that make "any pick" traceable

| # | Rule |
|---|---|
| TR1 | **A run's record is never dropped while anything that's kept read it.** Its values may go (the data manager drops what can be re-made); its read, row facts and grid stay |
| TR2 | **Every link names a version**: a trace never follows an input as it is now, only as the run read it |
| TR3 | **A stale step traces to what it actually came from**, the old version, and says so |
| TR4 | **A trace ends at a source**: a load step, a literal, or a resource (named, with what was asked of it) |
| TR5 | **Tracing is access**: it reads ledgers, records nothing, and may ask the data manager for values to show (or say they're stored, or need re-making) |
| TR6 | **Forward (`used_by`) is the same rules inverted**, over the steps that read this one (from *notify*'s list); worked out when asked, never stored |

### 17.5 What a trace gives

A **lineage** object: a table, one row per link, readable and filterable as
the ledger's other tables are.

| cell | ← from step | row | column | value then | version | component | rule |
|---|---|---|---|---|---|---|---|
| f[3]["z"] | p | 3 | x | 30.0 | 12 | `calls.each_row` | 1 : 1 |
| f[3]["z"] | p | 0…9 | x | (10 cells) | 12 | `nest(over="all")` | reduction |
| p[3]["x"] | raw | 1 | items | item 2 | 4 | `unnest(into="rows")` | expansion |

### 17.6 Syntax (proposed)

```python
wf["f"][3]["z"].trace()               # back one step: a lineage table
wf["f"][3]["z"].trace(depth=None)     # back to the sources
wf["f"]["z"].trace()                  # a whole column, or any pick
wf["p"][3]["x"].trace(forward=True)   # which cells used it
```

### 17.7 To decide

| # | Question | Proposed |
|---|---|---|
| TQ1 | Record the input-decided specifics (groups, joins, sorts) too, or re-derive them? | record them: cheap, and a trace then never re-reads the inputs |
| TQ2 | What a trace shows for a value no longer in memory | the stored value, opened on request; re-made if dropped, saying so |
| TQ3 | `trace` on a pick, or `wf.trace(pick)`? | on the pick: it's access on a reference (§15, §16) |
| TQ4 | Does the lineage table replace the ledger's `rows`, `calls`, `columns` tables, or sit beside them? | beside: those describe one run; lineage crosses steps |

### 17.8 Hashes: knowing the values match what's traced

*Owner, 2026-12-01: "this is where things need hashes in the ledger: whether
the values in those cells match what we are tracing."*

A trace says **where** a cell came from; a hash says whether the value there
**is still the one** that was used. Without it, a trace can point at the
right cell and show the wrong value: a value dropped and re-made by a tool
that isn't deterministic, a file edited in place, an input run again whose
rows kept their ids.

**What's hashed, and where it's kept**

| Level | Hash of | Kept in | Cost |
|---|---|---|---|
| **a chunk** | a run's chunk of rows, per column | the run's storage references: **the id is the hash** (the data manager stores by content, step.md §0) | free: needed to store it anyway |
| **a big value** | one cell's value (an image, a video, a table) | its storage reference, the same way | free: it's stored on its own |
| **what a run read** | for each input: its version **and the hashes of the chunks and columns it read** | the run's `read` | small: one hash per chunk read |
| **a cell** (small values) | one value | **not stored**: worked out from its chunk when asked | stored would be 8 bytes × every cell: too big for a ledger kept in memory |
| **a file** | the file's content | the load step's run (D22, built) | one per file |
| **a run** | what the step is and what it read | the run key (built) | one per run |

**What the hashes make possible**

| # | Rule |
|---|---|
| H1 | **A trace link is verified**: fetching a value checks it against its hash. A trace says, per link, *verified*, *differs* (and how), or *can't be checked* (and why) |
| H2 | **Re-making is checked**: a value dropped and made again by running must hash to its old id. If it doesn't (the tool isn't deterministic), the run says so, and traces through it say *differs* |
| H3 | **What a run read is pinned by content, not only by version**: two versions of an input with the same hashes for the cells read are the same input to this run |
| H4 | **So "stale" can be exact**: an input that changed only in cells this step didn't read leaves it current (cleanup.md X11: "the same data given again reuses the results already kept") |
| H5 | **A value that can't be hashed** (no stable bytes: a live connection, an object that won't serialise) is marked *can't be checked*, never silently trusted |

### 17.9 To decide

| # | Question | Proposed |
|---|---|---|
| HQ1 | How a Python value is hashed: pandas' own row hashing for tables (`pd.util.hash_pandas_object`, fast, per row); bytes for media; what for everything else? | a hash per type, registered with the cell types (M11); pickle bytes only as a fallback, marked "may differ across Python versions" |
| HQ2 | Which hash function | a fast, non-cryptographic one for cells and chunks (xxhash); SHA-256 for files and run keys, which outlive a session |
| HQ3 | H4 changes what "stale" means: by content, not only by version. Wanted? | yes: it's what makes the same data given again cheap (X11) |
| HQ4 | Per-cell hashes stored for some steps (small ones), so a single cell is checked without re-hashing its chunk? | no for now: worked out from the chunk, which is fast |

### 17.10 Identifying the value in a cell, and the objects inside it

*Owner, 2026-12-01: "can we id the object in the cell, or objects in the
cell? and if that changes? can the data manager id the exact values
corresponding to cells?"*

**Two ids, kept apart**

| Id | Names | Made of | Today |
|---|---|---|---|
| **cell id** | **where**: a position in a step's sheet | the step's identity + row id + column id | built (`CellId`) |
| **value id** | **what**: the value itself | a hash of its content | only arrays, when saving (saving.py:96); otherwise one hash per whole table (`data_version`) |

Each run records which value id is at each cell id. **A cell's value
changed** exactly when the same cell id has a different value id in two
runs.

**Finding the exact value for a cell**

| Value | Its address | Its value id |
|---|---|---|
| **small** (a number, a string): in a chunk of rows | chunk id + row offset + column | worked out from the chunk when asked (pandas hashes a column per row, fast); not stored |
| **big** (an image, a video, a table in a cell): stored on its own | its own id | its storage id: the same thing |

So from any pick: cell id → the run → chunk and offset, or its own id → the
exact value, with its hash to check it.

**Objects inside a cell: hashed as a tree.** A list, dict or DataFrame's id
is the hash of its parts' ids (a Merkle tree). The cell's id changes if
anything inside changes, and comparing the parts' ids says **which** part
(`items[2]`, `record["dose"]`, row 5 of an inner table). Opened as a sheet,
its inner cells get ids `(outer cell id, inner row, inner column)`, so trace
and lineage can go inside it (expansions and widens name "item 2 of row 1"
as a real cell). An opaque value (an image, a fitted model) has one id and
no parts; one that can't be hashed is *can't be checked* (H5).

**A tool never changes a value it's given** (new rule, TR7). Python values
can be changed in place: a tool given a list from f's cell that appends to it
changes f's value, unrecorded. Proposed: small mutable values are handed over
as copies; big ones are hashed again after the call, and a change fails the
call, "changed its input".

### 17.11 How the data manager might store this (a note, rough)

*Owner: "make a note on how this will be stored in the data manager
somehow." A first sketch, nothing decided.*

```
data manager
├── objects        value id → bytes          everything, stored once by content
│   ├── chunks     a run's rows, per column: columnar (Arrow/Parquet) for typed
│   │              columns; one object per value for "object" columns
│   ├── values     each big value on its own: an image, a video, an array (.npy),
│   │              a table in a cell (Parquet)
│   └── trees      a nested value: a small manifest listing its parts' ids, each
│                  part an object of its own (so a part shared by two values is
│                  stored once, and a change rewrites only the parts that changed)
├── index          value id → where (memory · disk · your file) · size · type ·
│                  loaded? · re-makeable? · how many runs refer to it
└── files          your files, never copied: path → content hash (D22)
```

| Who holds what | |
|---|---|
| **the ledger** (each run) | cell id → value id, as rules and exceptions: "rows 0–99 999 of column x are chunk `#c1`, offsets 0–99 999"; big values one entry each. Never bytes |
| **the data manager** | value id → bytes, and where they are. Never what a value means: no cell ids, no steps |

**What this gives:** identical values are stored once (content); the ledger
stays small (ids and rules); checking a value is re-hashing its bytes; and
dropping a value is safe while the index says it can be re-made and the
ledger still has its id to check the re-made one against (H2).

**Open, for later:**

| # | Question |
|---|---|
| DM1 | Chunk size: rows per chunk (a fixed count, or by bytes?) |
| DM2 | Storing "object" columns (mixed Python values): one object per value, or a pickled chunk? |
| DM3 | The on-disk layout: one folder per kernel, objects by id (like git's), Parquet for chunks? |
| DM4 | When a nested value is split into a tree: always, or only above a size? |
| DM5 | Counting references (which runs refer to an id) for dropping: kept in the index, or worked out from the ledgers when space is needed? |

## 18. The stack: each step's frames

*Owner, 2026-12-01: "is there a way to make a stack where reruns are pushed
back and we add to the stack with the most recent action?"; on what happens
to undone frames: "I would do B [keep them], but at a certain point you would
just drop whatever wasn't used … there's a point where you can only go so far
back, where when you add another, you would just lose whatever the least
recent change was."* Reverses step.md line 90 ("the pointer … Not a stack").

### 18.1 Frames and the cursor

Each step's ledger keeps a **stack of frames**. A frame is one thing the
sheet has shown: **an expression and a run of it, or the plan**. Frames point
to runs, never copy them: a frame is `(expression, run key)`, so two frames
can share a run and its values are stored once.

**The pointer is the cursor into the stack; the sheet is the frame under the
cursor.**

```
f's stack                           cursor
┌────────────────────────────┐
│ #5  expr C · run R4         │  ◄── shown (the latest action)
│ #4  expr B · run R3         │      undone, kept (owner: B)
│ #3  expr B · plan           │
│ #2  expr A · run R2         │      older: its values go to disk first
│ #1  expr A · run R1         │      least recently used: dropped first when full
└────────────────────────────┘
```

### 18.2 The rules

| # | Rule |
|---|---|
| ST1 | **An action pushes a frame on top** and moves the cursor to it: set the expression, run, refresh, clear |
| ST2 | **Undo and redo move the cursor**, down or up one; the stack doesn't change |
| ST3 | **Undone frames are kept** (owner: B): an action after an undo pushes on top, and the undone frames stay in the stack |
| ST4 | **The stack has a depth limit.** When a push would pass it, the **least recently used** frame is dropped: the one shown longest ago (a frame shown again by undo or redo counts as used) |
| ST5 | **Before a frame is dropped, its values move to disk** when memory runs short, oldest first; dropping is the last step |
| ST6 | **Never dropped:** the frame under the cursor; a frame whose values can't be re-made (a load step's data) while it's the latest of its kind |
| ST7 | **Past the bottom, undo says so**: "can't go further back: older changes were dropped (limit n)" |
| ST8 | **The history still records every entry** (M6), up to its own memory limit: a dropped frame's entry stays readable as text, its values gone |
| ST9 | **A dropped frame's run record stays while something kept read it** (TR1): the values go, the record a trace needs doesn't |

### 18.3 To decide

| # | Question | Proposed |
|---|---|---|
| SQ1 | The limit: a number of frames per step, or bytes across the workflow? | **a parameter of the data manager** (owner, §18.5): memory budget, disk budget and depth, all three |
| SQ2 | "Least recently used" (shown longest ago) or "least recent change" (pushed longest ago)? The owner said both | used: an old frame you keep going back to stays |
| SQ3 | The workflow's own stack (add, remove, rename, move): the same rules? | yes, with its own limit |

### 18.4 Decided, and how to gauge it (to work out)

*Owner, 2026-12-01: "yes, but I don't know how to gauge this, and we'd
probably want a counter on the memory usage (or some proxy for it). The
details need to be figured out, but I really like this data management
principle."*

**Decided, the principle:** small values in place, big ones on disk; each
step a stack of frames, undone ones kept (B); older frames to disk first, and
the least recently used dropped when a limit is reached; a **memory counter**
to know when.

**The counter (a sketch, to work out).** The data manager adds up a size for
everything it holds in memory, kept current as values come and go:

| Value | Its size, measured when stored |
|---|---|
| a column of numbers, strings | pandas' `memory_usage(deep=True)` |
| an array | `.nbytes` |
| an image, a video, bytes | its length in bytes |
| a table in a cell | `memory_usage(deep=True)` |
| anything else | an estimate (`sys.getsizeof`, or its saved size), marked as an estimate |

Summed per frame, per step and for the workflow, so it can say what's using
memory: `wf.memory` (proposed), `wf["f"].memory`.

**How it would gauge the limits:**

| Limit | Triggers | Proposed |
|---|---|---|
| **memory budget** | the counter passes it | move the oldest frames' values to disk until under it (no change seen, except `Stored(…)` on old frames) |
| **disk budget** | the workflow folder passes it | drop the least recently used frames whose values can be re-made |
| **depth** | a step's stack passes n frames | drop its least recently used frame (a backstop, so a stack never grows without end) |

| # | Still to work out |
|---|---|
| MQ1 | the budgets' defaults: a share of the machine's memory? a fixed size? set per workflow? |
| MQ2 | how accurate the counter must be: exact, or a proxy good enough to act on (Python objects are hard to measure exactly) |
| MQ3 | what the app shows: memory per step, per frame, and what was moved or dropped |

### 18.5 The limits are the data manager's parameters

*Owner, 2026-12-01: "the profiling of this bounded stack would be some
parameter in the data management."*

The bounded stack's limits, and how memory is measured, are **parameters of
the data manager**: not fixed in the code, and not spread across the steps.
The data manager measures (the counter, §18.4) and acts (moves to disk,
drops); its parameters say when.

| Parameter | Says | Default |
|---|---|---|
| `memory` | the memory budget: past it, the oldest frames' values move to disk | to work out (MQ1) |
| `disk` | the disk budget for the workflow's folder: past it, re-makeable frames are dropped, least recently used first | to work out |
| `depth` | the most frames a step's stack keeps (a backstop) | to work out |
| `inline` | how big a value can be and still sit in its slot; bigger ones go to disk on their own (§17.11, the owner's "too big") | to work out |
| `measure` | how sizes are measured: `"estimate"` (fast) or `"deep"` (exact, slower) | `"estimate"` (MQ2) |

Since the data manager is part of the workflow (OM24), these are set on the
workflow and saved with it, but never hashed (like extras: changing a limit
never makes a step stale).

| # | To decide |
|---|---|
| MQ4 | the syntax: `wf.data_manager.limits(memory="4 GB", depth=20)`, keywords when the workflow is made, or both? |
| MQ5 | can one step have its own depth (a step whose old runs matter more)? Proposed: not for now |

### 18.6 Defaults from the environment

*Owner, 2026-12-01: "I would assume in, say, a Docker container you could
configure this and make a good judgement."*

The data manager's limits default to a judgement made from where it runs,
and anything set explicitly wins. In order, first found wins:

| # | Source | For |
|---|---|---|
| 1 | set on the workflow (`wf.data_manager.limits(…)`, MQ4) | a person's own choice |
| 2 | given by whoever made the kernel: the app's kernel manager hands each kernel **its share** | many kernels in one server (app-surface.md §3): each must not assume the whole machine |
| 3 | environment variables, e.g. `SIMPLE_STEPS_MEMORY=4GB`, `SIMPLE_STEPS_DISK=20GB` | a deployment: a Docker image, a server |
| 4 | **measured**: the container's memory limit (cgroup: `/sys/fs/cgroup/memory.max`, v1 `memory.limit_in_bytes`), else the machine's memory; free space where the workflow's folder is | a laptop, or a container nobody configured |

**From a measured total to a budget:** a share of it (proposed: half of
memory, a quarter of free disk), leaving room for Python, pandas and the
tools themselves.

**One trap, written down:** inside a container, the usual ways of asking
for memory (`psutil.virtual_memory()`, `os.sysconf`) report the **host's**,
not the container's limit. Reading the cgroup first is what keeps a data
manager in a 4 GB container from planning for 64 GB and being killed.

| # | To decide |
|---|---|
| MQ6 | the shares (half of memory, a quarter of disk?) and the environment variables' names |
| MQ7 | when the budget is too small to hold even the frame being shown: proposed, say so on the step, and keep that frame on disk, read in pieces (phase 7's paging) |

### 18.7 Orders of magnitude: tables, and hyperspectral images

*Owner, 2026-12-01: "I assume we have a lot of headroom, but it's a valid
concern to know the order of magnitude of the cells, frames and steps to make
the best judgement. I have use cases where it's just tables, but also use
cases with uncompressed TIFF images containing hyperspectral data."*

**Rough sizes** (estimates for scale; the owner's real dimensions to replace them):

| | Tables | Hyperspectral images |
|---|---|---|
| one cell | 8 bytes (a number) to ~100 bytes (a string) | one cube, e.g. 1024 × 1024 px × 224 bands: **~470 MB** as uint16, **~940 MB** as float32 |
| one step's frame | 10³–10⁷ rows × 10–100 columns: **KB to a few GB**, usually MB | 100 cubes: **~50–100 GB** |
| a stack of 20 frames | MB to tens of GB | **TB**: impossible |
| the ledger | KB (rules and exceptions) | KB: the same, since it holds ids only |

**What that means for the design**

| # | For hyperspectral to work | Fits the model because |
|---|---|---|
| OS1 | **Budgets in bytes, not frames.** One frame can be 50 KB or 50 GB, so `depth` is only a backstop; `memory` and `disk` decide | §18.5's parameters |
| OS2 | **Your files are never copied.** A load step's cubes stay where they are, referred to by path and content hash | "your files" in the data manager (D22, built) |
| OS3 | **Uncompressed TIFF can be memory-mapped**: a tool gets the array without it being read into memory; the operating system reads only the parts touched. The memory counter counts what's actually loaded, not the cube's size | uncompressed is the easy case here |
| OS4 | **A big value is handed to a tool read-only** (a write-protected array or memory map), so a tool can't change it in place; no copy, no hash after the call | TR7 (a tool never changes a value it's given), cheaply |
| OS5 | **Big results go straight to disk** in a format that maps back (`.npy`, or Zarr for chunks), never held whole in memory | `inline` (§18.5): anything over it is stored on its own |
| OS6 | **Old frames of big steps are dropped, not kept on disk,** when they can be re-made; a step whose frames are each tens of GB effectively keeps one or two | the disk budget, least recently used first (§18.4) |
| OS7 | **Hashing a cube costs time** (~0.5–1 s per GB with SHA-256; far less with a fast hash like xxhash), so it's done once when the value is stored, and a file is hashed again only when its size or time changes (built) | HQ2: a fast hash for values |
| OS8 | **The sheet shows a cube as a stored value with a preview**: `Stored(cube 1024×1024×224 uint16, 470 MB)` and a small RGB composite, opened on request | cell types and previews (M11, phase 7) |

| # | To decide |
|---|---|
| OQ1 | the owner's real sizes: cube dimensions, dtype, how many per step, how many steps |
| OQ2 | Zarr (chunked, cloud-friendly) or `.npy` (simple) for big arrays core writes |
| OQ3 | a tool that needs the whole cube in memory (not a memory map): fine if it fits the budget; refused or warned if not? |

### 18.8 When a step lives in memory, and when on disk: three tiers

*Owner, 2026-12-03: "at scale we might want to save to disk if the steps
become too big; for small tables we can store in memory, but it's good to
have a good boundary for when to do that"; "this would be for the best of
the data manager."*

**Measured** (`docs/design/grid-probes/disk_tiers.py`, 2026-12-03, a 26 GB
machine; 10 float columns and 1 string column, Parquet):

| Rows | In memory | Write | Read all | Read one page (1,000 rows) |
|---|---|---|---|---|
| 1,000 | 0.1 MB | 0.03 s | 0.04 s | 0.7 ms |
| 100,000 | 9 MB | 0.03 s | 0.005 s | 3 ms |
| 1,000,000 | 89 MB | 0.28 s | 0.05 s | 4 ms |
| 10,000,000 | 890 MB | 2.7 s | 0.6 s | 3 ms |

Below ~10 MB, writing costs more than it saves. Reading a page costs the same
at any size, so a huge step can live on disk and still scroll at once.
(Random numbers barely compress; real data is usually smaller on disk.)

**The tiers, per frame:**

| Tier | A frame is | Where it lives |
|---|---|---|
| **memory** | under `memory_only_below` (default ~10 MB) | memory only; written to disk only when the session is saved |
| **memory, backed by disk** | from there up to `disk_above` × the memory budget (default 0.1) | in memory while shown or read, and written to disk in the background after its run, so it's dropped from memory with nothing left to write |
| **disk** | over `disk_above` × the memory budget | written in chunks as the run makes it, never whole in memory; the sheet reads pages |

The disk tier's boundary moves with the environment (§18.6): ~1.3 GB on this
machine with half its memory as the budget; ~200 MB in a 4 GB container. A
single big value has its own boundary (`inline`): it goes to disk as its own
object, whatever its frame's tier.

**Two new data manager parameters** (§18.5): `memory_only_below` (bytes) and
`disk_above` (a share of the memory budget). Defaults to be re-measured with
the probe on the machines that matter (MQ1).
