# The model: the workflow and the step

*The authoritative page for the new core's names, the workflow, the step
object, and what its data is (owner, 2026-12-01: "make sure we sort out the
naming conventions of the workflow, the step object, its structure, how state
and data are defined… the goal is to feel like Excel, with a little extra
structure"; "write down this object model for the step").* How a tool meets
the cells it's given is [rules.md](rules.md); the order of work is
[plan.md](plan.md). **Where this page and another disagree, this page wins
and the other is a bug.**

Each part says **built** (in the code today) or **target** (decided, in the
plan); `scripts/model_check.py` runs every claim. This page is the **holdings
model**: what the step holds. The methods on each part come next (§12, O8).

## 0. The concepts (working note, 2026-12-01)

*Owner, 2026-12-01: "make a note of these concepts in our object model. I
am still trying to make sense of the relationships between each, and how to
map out all of the things we want to do."* The aim: a **closed** system, a
small set of concepts, each defined from the others, every operation giving
back one of them. Still being worked out; the rest of this page will be
rebuilt on it once settled.

| # | Concept | Is |
|---|---|---|
| 1 | **value** | any Python object: a number, an image, a video, a table |
| 2 | **cell** | the unit at one crossing of a grid: holds one value, or none; has an identity, a state (known, pending, failed, …), where it came from, where its value is |
| 3 | **grid** | **the outline**: ordered rows × ordered columns, a cell position at each crossing; row labels and identities, whether each row exists; column names, identities, types; each fact known, or unknown and why |
| 4 | **block** | **the contents**: a rectangle of cells with no index or header, just what they hold (a value, a reference to one, or a marker) |
| 5 | **sheet** | **everything you see**: a grid with its block in it |
| 6 | **reference** | an address of cells in a step's sheet: `wf["p"][rows][columns]` |
| 7 | **tool** | a Python function: values in, a value out |
| 8 | **expression** | a tool, how it's applied, its arguments (references or literals) |
| 9 | **step** | a name and an expression; it makes a sheet |
| 10 | **workflow** | steps in order, each reading only the steps before it (a DAG) |

**sheet = grid + block:**

```
grid (the outline)            block (the contents)           sheet (everything you see)
        temp   f                                                    temp     f
        float  float                                                float    float
0       ·      ·              10.0   50.0                     0     10.0     50.0
1       ·      ·              30.0   ✗                        1     30.0     ✗ too hot
2       ·      ·              20.0   68.0                     2     20.0     68.0
```

**How they relate:**

```
workflow ─ has ─ steps ─ each has ─ an expression ─ a tool, how, its arguments ─ references
                   │                                                                │
                   └─ makes ─ a sheet = a grid (outline) + a block (contents)       │ address cells of
                                                  │                                  │ earlier sheets
                                                  └─ made of ─ cells ◄───────────────┘
                                                                 │
                                                                 └─ each holds ─ a value
                                                                                   │
                                          a value may itself be a sheet (nested) ◄─┘
```

**The flow: expression → ledger → sheet** (owner, 2026-12-01: "the ledger
needs to be the intermediate component from step expression to ledger to
sheet"). The expression never touches the sheet, and the sheet is never made
from the expression: everything goes through the ledger.

```
expression ──write──►  LEDGER  ──present──►  sheet
   what you           plan · runs · history      what you see
   wrote, made        how each cell was made
   canonical          where values are · state
                         ▲        │
                 inputs' │        │ run: the plan's calls → tools → a new run
                 ledgers │        ▼
                      (other steps)
```

| Arrow | What happens in the ledger |
|---|---|
| **write** (expression → ledger) | the plan is worked out (the grid, every call pending); history gets the change; every reader's plan is worked out again and its runs marked stale |
| **read inputs** (other ledgers → this one) | the plan reads the inputs' grids; a run reads the inputs' cells at the versions it records |
| **run** (ledger → tools → ledger) | the plan's calls run; their outcomes, rows, values and where they're stored become a new run, kept by its key; history gets the run |
| **present** (ledger → sheet) | a pointer picks the run to show: the current expression's run for the current inputs if kept (current), else its latest run (stale, and why), else the plan (staged); each cell's state and storage decide what it shows |
| **look** (sheet → ledger) | selecting, opening a cell, tracing, asking why: each a question to the ledger |

**In the ledger, three structures:** **runs**, a map by run key (any kept run
can be shown again, so undoing an edit or setting data back shows the old run
without running); **history**, an append-only list, the timeline; and the
**pointer**, worked out each time. Not a stack.

**The sheet shows the latest run of the current expression; if the current
expression has never run, its plan** (proposed, 2026-12-01): editing a step
shows what it will make; changing its inputs keeps its last values visible,
marked stale.

**The architecture** (owner, 2026-12-01: "one instance of a kernel to one
workflow; the workflow is contained in the kernel"; "each step has its own
ledger and that manages the state of the data"; "the workflow object contains
all of the step objects; it also contains the sections and other meta data";
"the ledger records a change of actions… we will have a method to undo an
action in the step"; "everything we manage is referring to the step's
identity"):

```
Kernel                                one per workflow: the parent; the engine (what acts)
├── workflow                          w
│   ├── steps                         every step object, in order: w["f"]
│   ├── sections, resources, metadata
│   └── ledger                        the workflow's own actions: add, remove, rename, move a
│                                     step; sections; resources. w.undo(), w.redo()
├── live resources
└── data manager                      the data itself, by id: memory · disk · your files

step                                  w["f"]
├── identity                          what everything refers to: never shown, never changes
├── name                              a label: renaming changes only this
├── notes
├── expression                        what it does
└── data
    ├── ledger                        everything about its data, and the record of its actions
    │   ├── chain                     its own line, never rewritten: expression set, data edited,
    │   │                             notes, runs, clears, undo and redo
    │   ├── runs                      by run key: any kept run can be shown again
    │   ├── plan                      the run that hasn't happened
    │   ├── pointer                   which run the sheet shows: set by each action, recorded
    │   └── per run: read · grid · calls · cells · storage
    └── sheet                         what you see, presented from its ledger
```

**Everything refers to a step's identity**, never its name: the ledgers, the
references in expressions (written `wf["f"]`, bound to the identity, the text
rewritten on a rename), lineage, what each run read. A rename is a workflow
action that changes one label and nothing else; the step keeps its ledger,
runs and sheet. A removed step keeps its ledger until nothing refers to it,
so undoing the removal brings it back with its runs.

**The ledger holds references, never the data; the kernel's data manager
holds the data** (owner, 2026-12-01: "it shouldn't contain the actual data
(unless it's really small), just the references to the data stored in the
kernel data manager"). The one exception is data that's part of a recipe: a
data step small enough to sit in its expression's text,
`core.load_table(data="…")` (D14).

| Data | Lives in | The ledger holds |
|---|---|---|
| a run's values (chunks of rows) | the data manager, however small | a reference per chunk: id, rows, columns, size |
| a big value in a cell (an image, a video, a grid) | the data manager | a reference: id, type, shape, size, preview |
| a data step's values (a source) | the data manager, kept while any entry refers to them | the data version's id |
| a file you load | your file, where it is | its path and content hash |
| a data step's small values | its expression's text | the expression |
| tools' source code, resource definitions, the environment's fingerprint | the data manager (small, by hash) | their hashes, in each run's key |

**The data manager** stores by content (identical data stored once) and:
**stores** (a value in, an id out); **fetches** (an id in, the value out: from
memory, else disk or the file); **places** (memory while used; disk when
memory is needed, least recently used and stale first; never what a
presented sheet shows); **keeps or drops** (keeps whatever an entry refers to
that can't be re-made: sources, values of a run that isn't re-makeable;
drops what can be re-made when space is needed, the ledger noting it;
deletes what no entry refers to); and **says** where any id is, its size, and
whether it's loaded. References are the only link between the two: the
ledger is small and lossless as a record; the data manager is big and
decides where things are.

**What the ledger stores, so nothing is lost** (five guarantees, each to be
a test): **rebuild** the step as it was after any entry; **explain** every
cell of any kept run; **re-make** dropped values identically, or say before
dropping that they can't be; **judge** current or stale without values;
**present** the sheet. For them it stores: every entry (its kind, who, when,
its content: the canonical text, as written, said; a data version's id; a
run's key; what it restored; and what the sheet shows after it); per run,
everything but its values (its key, what it read, its grid with ids and
facts, its calls' rule and exceptions, its cells' exceptions, its storage
references, problems, and whether it can be re-made, or why not); and the
hashes of the objects its runs depend on. It never stores what's worked out
(status, current or stale, the plan, each cell's state where it equals its
call's, where a cell came from, the sheet).

**Ledgers are linked only by what each run read,** pinned: `f`'s run read
`p` at `p`'s entry 12; when `p`'s current entry is later, `f` is stale.

**Two classes of action, and housekeeping:**

| Class | Is | Examples | Recorded |
|---|---|---|---|
| **changes** | change what the data is | set an expression, edit data, notes, run, clear, refresh, freeze, undo, redo; on the workflow: add, remove, rename, move, sections, resources | an entry in the step's (or the workflow's) ledger |
| **access** | reach the data people need | look at the sheet, select, a cell, trace, the ledger's tables, `w.check`, an earlier version, compare, take out, open | never: they depend only on the ledger as it is, make nothing stale, and can happen at once |
| **housekeeping** | where data is, never what it is | loading a value, releasing memory, dropping old runs | never |

A change goes to the ledger, which records it and asks the kernel to execute
(open, plan, run); what comes of it is recorded back, and the sheet is
presented from the ledger. An access reads the ledger, asking the kernel only
to load a value that isn't in memory.

**Undo and redo** (owner, 2026-12-01: "it undoes anything that changes the
sheet"): `w["f"].undo()` puts the step's sheet back as it was before its
latest change not yet undone, whatever the change: an expression set, data
edited, a run, a refresh, a clear. `w["f"].redo()` re-applies the latest
undone, until a new change. Both are entries (the chain only grows).

For that, **each change records what the sheet shows after it**: the
expression, and the run presented (or the plan). Undo restores the previous
one:

| Undone | The sheet goes back to |
|---|---|
| an expression set | the previous expression, and the run it presented, shown at once if still kept |
| data edited | the previous data version, and its run |
| a run, a refresh | the run presented before it (the new run stays kept; redo shows it again) |
| a clear | the runs it dropped: a clear only hides them, and they're dropped for good by housekeeping later; once dropped, the plan, until a run |

Notes are undone the same way, though they don't change the sheet. Whether
what the sheet shows is current or stale is still worked out each time, from
what its run read. `w.undo()` and `w.redo()` do the same for the workflow's
actions; a step's undo never touches the workflow's structure, nor the
workflow's a step.

**Retired** (contradict one kernel per workflow): a second kernel on an
existing workflow, `Kernel(workflow=w)` (D28), and a workflow made without its
kernel with a read-only viewer to plan it (D34's means; its point, that
planning runs nothing, stands): a workflow is made by its kernel,
`Kernel(catalog).workflow`.

**Today:** one kernel making its workflow, the steps, sections and the change
log are built; the step's identity exists (each step's table id) and lineage
uses it; ledgers per step, runs and undo in the chain, the workflow's own
ledger, and expressions bound to identity are target ([plan.md](plan.md)
piece 1).

The same architecture, as isolated components (each one's job, what it owns,
what it never knows): [components.md](components.md).

**The operations, and what each gives back:**

| Operation | From | Gives |
|---|---|---|
| plan (staging) | an expression + its inputs' grids | a **grid** |
| run | the grid + the inputs' cells | a **block**, filling the grid: a **sheet** |
| select, or resolve a reference | a sheet | a **sheet**: a part, its grid and block narrowed |
| take the outline, or the contents | a sheet | its **grid**, or its **block** |
| take one cell | a sheet | a **cell** |
| deliver to a tool (rules.md §0) | a block, and names from the grid when the form needs them (a dict's keys, a DataFrame's columns) | a **value** |
| land a tool's return (rules.md §0) | a value | **cells** in the block |
| open | a cell holding a grid-like value | a **sheet** |
| trace | cells | a **sheet** of the cells they came from, or went into |
| describe (the ledger) | a step | its **grid**, and what's known about its cells, calls and runs |

The two crossings between the system and Python, deliver and land, go through
the block: a tool sees contents, and the outline crosses only when the form
asks for names (D16: "keys, row numbers, `#` never reach a tool unless
asked").

**Carried from blocks.md §1** (decided 2026-11-22/23; blocks.md is now in
`docs/old/`): **a reference is an address**, never the values at it: it stays
live, so when the data changes it reads what's there now, as `=SUM(A1:A3)`
does. **A reference assigned as a step is a linked copy**: `w["cp"] =
wf["f"]["x"]` makes those cells the step's own sheet, with lineage back to
`f`, following it. **Freezing** makes a data step from the values there now,
cut loose: no lineage, no link, and a change upstream doesn't reach it.

**Words this replaces:** "block" was "a rectangle of a grid" (blocks.md §1),
now the contents only; "table" (a whole grid) isn't a concept; a part of a
sheet is a sheet.

### A first map of what we want to do

Each thing a person does, placed on the concepts; to be completed.

| We want to | On | Operation | Gives |
|---|---|---|---|
| write a step | a workflow | assign an expression | a step, its grid planned |
| see what it will give, quickly | a step | plan | a grid, shown as a sheet of markers |
| run it | a step | run | its sheet |
| look at it | a step | — | its sheet |
| look at part of it | a sheet | select | a sheet |
| take the values out | a sheet | its block | a block → Python |
| see why a cell is what it is | a sheet | one cell | a cell: its state, why, how it was made |
| see where a cell came from, or went | a cell | trace | a sheet in another step |
| open a cell holding an image, a table | a cell | open | a sheet, or the value shown |
| try a new function on a few rows | a step | plan, then run on part | a sheet (part) |
| change a step, and see what's affected | a step | assign again | its grid re-planned; readers stale |
| change data | a step | assign or edit | its sheet; readers stale |
| compare before and after | two sheets | compare | a sheet of the differences |
| see what happened | a step | history | the log's entries |
| find what failed, and why | a sheet | select by state | a sheet; its cells' why |

## 1. The goal: Excel, with a little extra structure

| Excel | Simple Steps |
|---|---|
| a workbook | a **workflow**: steps in order, each reading only the steps before it (a DAG) |
| a sheet, filled by one formula | a **step**: its **expression** fills its **sheet** |
| what you see, and what's in the cells | the **sheet**: any Python value, a number, an image, a video, a whole grid; or a reference to one not loaded; or a marker where there's no value |
| `#VALUE!`, `#N/A` | each cell's state, in the **ledger**, shown on the sheet as `✗`, `· pending`, … |
| the formula bar, trace precedents and dependents | `data.ledger`: how every cell was made, and where it came from |
| recalculating | run on request; a kept run reused; what's out of date says why |
| — | every expression stored in one **canonical form**, so what runs is never ambiguous |

## 2. The words

One word per idea, in code, API and docs; the retired words aren't used.
(The old engine's words are in [../model.md](../../old/1.x/model.md) §2.)

| Word | Means | Not |
|---|---|---|
| **workflow** | the steps in order, by name; the resources defined; its log | *pipeline* |
| **kernel** | runs one workflow, keeps its runs and live resources; the workflow's parent (D37) | *engine*, *session* |
| **catalog** | the tools, resource types and ready-made resources a workflow may use | *registry* |
| **tool** | one Python function, described from its signature | |
| **step** | a name, a place in the order, and one expression; it holds its data | *node*, *task* |
| **expression** | what a step does: `tool[modifiers](parameter=source)` | *formula* |
| **canonical form** | the one fully explicit way every expression is stored (§7) | |
| **shorthand** | another way of writing an expression; opens into the canonical form, and says how | |
| **modifier** | `mod.<class>.<word>(…)` in the brackets; its classes are input, calls, run, output | *orchestration* |
| **reference** | an address of cells, `wf["p"][rows][columns]`; code calls it a pick | *selection* |
| **cell** | the unit at one crossing of a grid, holding one value or none (§0) | |
| **grid** | the outline: ordered rows × ordered columns (§0) | |
| **block** | the contents: a rectangle of cells with no index or header (§0) | |
| **row, column** | a grid's parts; a sheet's 1 × m and n × 1 parts | *table*, for a whole grid |
| **data** | everything a step made, and everything about it: its ledger and its sheet (§5) | *output*, as a noun |
| **ledger** | everything about a step's sheet: its state (each cell's state, loaded or where its value is) and the mappings (how each cell was made, where it came from, where its value is, which run, the plan, the status, the history); never values; it presents the sheet (owner, 2026-12-01: this meaning replaces the old engine's, where it was retired) | |
| **sheet** | what you see of a step's data, as the ledger presents it: a DataFrame whose cells hold their value (loaded), a reference (not loaded), or a marker (no value), under a header of names and types (owner, 2026-11-23: "one expression mapping from sheet to sheet") | |
| **state** | a cell's state and why, kept in the ledger; on the sheet as a marker | |
| **run** | one running of a step and what it made, kept by its run key; the plan is the run that hasn't happened | *output*, *result* |
| **status** | a step's overview: staged, completed, failed, stale, invalid, and why | step *state* |
| **cell state** | known, absent, pending, failed, blocked, maybe, invalid | |
| **lineage** | references from a cell to the cells it was made from | |
| **log** | every change to the workflow and every run: as written, who, when; a step's part of it is its **history** | |
| **run key** | a hash of what a step is and what it read: the same key, the same data | |
| **row id, column id, table id** | core's identities, never shown | |
| **row number** | a row's position, `0…n-1`, as you see it | |

"Output" stays only as a modifier class (`mod.output.…`: where a call's
value lands) and in "output column".

## 3. The workflow

```python
k = Kernel(catalog)                     # the kernel, the parent (D37)
w = k.workflow                          # its workflow, one per kernel (D33)

w["p"] = load_table("readings.csv")     # assigning a step stages it (D10)
w["f"] = to_f[mod.map()](w["p"]["temp"])
w["f"]                                  # the step (§4)
```

| The workflow has | |
|---|---|
| steps in order, by name: `w["f"]`, `w.steps` | built |
| changing them: assign, `insert`, `move`, `remove`, `rename`, `section`, `define` (a resource) | built |
| `w.log`: each change, as written, canonical, what was said, who (`w.as_client(…)`), when | built for changes; runs: target |
| sections, run as one: `w.section(…)`, `k.run_section(…)` | built |
| `w.check(expr)`: what assigning would give, without assigning (§7) | target |
| nothing else about one step: that's the step's (one way in) | built |

A step reads only steps before it. **`wf` is to a step's expression what
`self` is to a method** (owner, 2026-12-01, D45): the generic name for "the
workflow this step is in", the convention for writing references, and how
they're saved. The workflow's own name works too: `w["p"]` in an expression
means the same and is stored as `wf["p"]` (D32). Outside an expression, the
workflow's own name: `wf` alone isn't tied to one. Workflows are isolated.

## 4. The step: what it holds

Legend: **[recipe]** saved in the workflow · **[store]** kept in the kernel's
store, by run key · **[memory]** loaded now · **[worked out]** computed when
asked, never stored.

```
step "f"                                     w["f"]
├── name                 "f": the key; what wf["f"] names; its column's name       [recipe]
├── notes                your markdown                                              [recipe]
│
├── expression           WHAT IT DOES: the one thing you define                     [recipe]
│   ├── written          what you wrote:     to_f(temp=wf["p"]["temp"])
│   ├── text             the canonical form: to_f[mod.calls.each_row(), mod.output.place("row")](temp=wf["p"]["temp"])
│   ├── said             how the written form became the canonical one
│   ├── tool             the Python function: name, parameters, code version (by hash)
│   ├── modifiers        input · calls · run · output
│   ├── arguments        each parameter → a reference, a literal or a resource
│   └── reads            the steps it reads                                         [worked out]
│
└── data                 WHAT IT MADE, AND EVERYTHING ABOUT IT
    ├── ledger           the sheet's state and the mappings, never values: it       [memory; store, recipe]
    │                    presents the sheet (§5)
    └── sheet            what's presented, and what's loaded: a DataFrame of        [memory]
                         values, references and markers
```

**One object, two roles, by where it's written** ([rules.md](rules.md) §0):
inside an expression the step is the reference to its cells
(`w["f"]["temp"]`); asked anything, it is the step. **Narrowed**,
`w["f"][0:2]["x"]`, it is still the step, for those cells: its data narrows
with it. It is **equal to `wf["f"]…`** by address. Built.

**Never used as values:** iterating, `len`, `in`, arithmetic and comparison
on a reference are refused, naming the fix. Built.

**One way in:** nothing else answers a question about one step; the kernel's
and the workflow's per-step getters are core's internals. Built, and a test
keeps it.

**It holds nothing itself:** each part is read when asked, from the workflow
(the recipe) or its kernel (the runs). Before any kernel exists, through the
workflow's viewer, so asking never makes a kernel or runs anything (D34).
Built.

**Actions:** `run()` runs what it reads that isn't current, then it, unless
its current run is kept; `clear()` drops its runs and any refusal kept from
running it, runs nothing, and puts back the plan; `refresh()` clears and
runs, calling the tool again though nothing in its recipe changed (a
database, an API, a file replaced in place). Built. `run(only="failed")`:
target. The methods on each part: the next model (O8).

**Today vs this model:**

| This model | Built today as |
|---|---|
| `w["f"].name` | built (piece 3); `w["f"].step` still answers: it's every pick's field |
| `w["f"].notes` | built (piece 3): saved, follows a rename, a recorded change (`notes` in the log) |
| `w["f"].expression` (`.written`, `.text`, `.said`, `.reads`, …) | built (direction.md piece 2): also `.tool`, `.modifiers`, `.arguments`; `.recipe` removed |
| `w["f"].data.ledger.status` | `w["f"].status` (`.why`, `.problems`, `.warnings`; piece 1); `w["f"].state` deprecated |
| `w["f"].data.ledger.state` | the exceptions in a run's table; `w["f"].state.grid` |
| the ledger's other tables | the plan, kept runs, lineage and the log exist; not as these tables |
| `w["f"].data.sheet` | built (piece 4): values and markers (`Pending`, `Failed`, `Blocked`, `Maybe`, `Gap`, `Unknown`); `.block`, `.cell(r, c)` with its call, `.where(state=…)`. No `Ref` yet: values are all in memory (piece 10) |
| a step's history | `w["f"].history` |

## 5. The data: the ledger presents the sheet

```
w["f"].data
├── ledger           everything about the sheet, never values                      [memory; store, recipe]
│   ├── state        the sheet's state: each cell's state and why · loaded, or not
│   ├── storage      where each value is: memory, disk, a file, by id; chunks of rows,
│   │                big values with type, size and a preview
│   ├── rows         each row's call
│   ├── calls        each call's reads · outcome · why · attempts · time
│   │                (failed, dropped, blocked and slow calls each a record; the rest summarised)
│   ├── columns      each column's name · type · declared / observed / unknown, and why ·
│   │                how it's made (the value, a key, an item, a table's column, kept, a group
│   │                key, given) · its sources and scope
│   ├── read         what each run read: the steps, their versions, changed since?
│   ├── runs         each run, and the plan (the run that hasn't happened): current or not ·
│   │                stale because · when · how long · counts · refused, and why
│   ├── status       the step: status · why · problems · warnings                  [worked out]
│   └── history      each change and run: kind · version · as written · canonical · said ·
│                    run · who · when, up to a memory limit
│
└── sheet            the current sheet, as the ledger presents it: a DataFrame       [memory]
                     each cell: its value (loaded) · a reference (not loaded) · a marker (no value)
```

**The sheet is what's there; the ledger is how to reach and understand it**
(owner, 2026-12-01: "the ledger will contain the sheet state; the ledger
will be used to present the current sheet"). To see what's there, look at the
sheet; to know why, where it came from, or where the rest is, ask the ledger.

### The sheet

A DataFrame: what's presented, and what's in memory. Nothing is held twice.

| Part | Holds |
|---|---|
| columns | each column's name; a column not yet known is `?` |
| the header's second line | each column's type, how sure and why (`sheet.attrs["columns"]`) |
| index | each row's label: its row number, or `?` with where it would come from (`? ← p[1]`) |
| each cell | **its value**, loaded: the Python object itself; or **a reference**: a value not loaded, or too big to hold inline (where it is, its type, size, a preview), opened on request; or **a marker**, a small object, never text: `Pending`, `Failed(why)`, `Blocked(why)`, `Maybe`, `Gap`, `Unknown(why)` |
| the status line | the step's status and why (`sheet.attrs["status"]`) |

```
w["v"].data.sheet                       # completed: a step whose cells hold images

        frame                           label
        Image (declared)                str (observed)
0       <Image 1920×1080>               "cat"
1       Ref(image 7c2e…, 6.2 MB)        "dog"            ← not loaded: opened on request
2       ✗ OSError: corrupt file         · blocked
```

### How the ledger presents it

For each cell of the current run, the ledger's state decides what the sheet
shows:

| The ledger's state for the cell | The sheet shows |
|---|---|
| pending, failed, blocked, maybe, a gap | a marker |
| known, and loaded | the value |
| known, not loaded (on disk, in a file, big) | a reference |

| When | The ledger | The sheet |
|---|---|---|
| staged | the plan's cells, all pending; `?` rows and columns with why | markers, laid out as the plan says |
| a call finishes | its cells' state set; its values stored | those cells become their values, or `✗` |
| memory is needed | a cell becomes "not loaded"; its storage kept | that cell becomes a reference |
| a reference is opened | the value loaded; "loaded" | the reference becomes the value |
| an input changes | the run marked stale, and why | the same cells, under "stale: …" |
| `clear()` | back to the plan | back to markers |

### The ledger: small, always in memory

**Every part of the ledger is a table, a DataFrame**, keyed so they join (rows
by row number, steps by name, runs by run key; core's ids hidden), so
anything pandas does works on it:

```python
calls = w["f"].data.ledger.calls
calls[calls.outcome == "failed"].groupby("why").size()       # failures by reason
w["f"].data.ledger.columns.query("certainty == 'unknown'")   # what isn't known yet, and why
```

It stays small because it stores **rules and exceptions, not one entry per
cell**: for a 10-million-row step with 200 failures, `rows` is a rule ("row
i ← call i"), `calls` is 200 records and a summary, `state` holds 200
exceptions. A table is written out in full only when asked, for the cells
asked (`w["f"].data[0:100].ledger.rows`).

**The plan is a run that hasn't happened:** its row in `runs` is `plan`, its
`columns` have declared types, its `calls` are all `pending` and say what
they'll read. "Planned vs got" is two rows of the same tables.

**Navigating narrows the tables:** a selection (`w["f"].data[0:10]`,
`w["f"].data.where(state="failed")`) narrows every table, and the sheet, to
its cells; choosing a run narrows them to that run; the current run is the
default (the methods model, O8).

**Two kinds of reference live in the ledger:** **lineage** (in `columns`,
`rows`, `calls`), from a cell to the cells it was made from; **storage**, to
where its value is.

**How any cell was made** is always these, read together:

```
value(row r, column c)  =  made_c( tool( arguments( call(r) ) ) )
```

`call(r)` from `rows`; `arguments` from the expression's references × the
call's scope, read from the steps at the versions in `read`; `tool` from the
expression; `made_c` from `columns`. Built: rows' calls and columns' sources
(as lineage). Target: how each column is made, the call records, the tables,
keeping the versions read reachable.

A value that can't be saved is memory only, and its storage says so: "not
kept: refresh to get it again". Never released: the recipe, and a source with
no file (written to disk when given).

**Today:** a run's values are a whole table in memory; lineage, the
exceptions, the plan and the planned grid are built; the ledger's tables,
references, markers, the memory limit and paging are target
([plan.md](plan.md), phases 6–7).

### Before a run: only what's known

Before a run the data shows **only what is known to be true**, everything
else explicitly unknown, with why (owner, 2026-12-01):

| Fact | Known | Unknown |
|---|---|---|
| rows | exactly n (numbered); or bounds, each row that may exist a `?` row with where it would come from (`← p[1]`), `…` when there's no upper bound | "decided when it runs", and why |
| a column | its name, its type and how sure (declared, stated, observed) | a known name with `?` for its type, and why ("untyped tool: add `-> float`") |
| more columns | — | one `?` column: "the keys of the dict `record` returns" |
| a cell | `pending`: its row and column are known, a value will be there | `maybe`: its row may not exist; nothing drawn where rows or columns aren't known |

Shape is decided by the canonical form and the tools' types, never by the
shorthand (rules.md §6). An unknown is made known by a type (`-> float`, a
`TypedDict`) or a written `mod.output.expect(rows=…, columns=…)`. After the
run the same sheet fills in, so what was promised and what arrived line up.
Built: the exact case; the bounded and unknown cases and the reasons are
target ([plan.md](plan.md) pieces 1, 7).

### The sheet, printed

```
Step f   2 of 3 in w   failed: 1 of 3 cells failed: ValueError: too hot
────────────────────────────────────────────────────────────────────
expression   to_f[mod.calls.each_row(), mod.output.place("row")](temp=wf["p"]["temp"])
notes        Converts to °F for the US report.

     f
     float (declared and observed)
  0  50.0
  1  ✗  ValueError: too hot
  2  68.0
```

At most 10 rows, then `… n more`. Printing never runs anything or makes a
kernel. Target.

## 6. How a step's status is decided

In this order, every time it's asked (built):

1. **Empty** (`w["e"] = None`): `staged`, holding one cell `"empty"`.
2. **A data step:** `completed`; `invalid` (RW1) while its table is only in memory.
3. **An input is invalid:** `invalid`, "input 'f' is invalid" (RI1); running it runs nothing.
4. **Its own expression can't work** (its plan has problems, a resource can't be built): `invalid`, each problem with its fix.
5. **A refusal found by running** (a join's repeated key, JN9): `invalid`, kept under that run key until the step or an input changes, or it's cleared.
6. **Its current run is kept:** `failed` when any cell failed or is blocked ("1 of 3 cells blocked: input 'b' failed (f)"), else `completed`.
7. **An older run is kept:** `stale`, and why: the step changed, its tool changed, an input's data changed, a file changed, the last run was cancelled.
8. **Otherwise:** `staged`.

The **run key** is a hash of what the step is (its name, its canonical text
with held rows by id, its tool's code, the resources it reads, its inputs'
spec ids) and what it read (each input's data version, each file's content
hash). The same key, the same data: it never runs twice.

## 7. Giving a step its expression, and seeing it

| Written | Makes |
|---|---|
| `w["f"] = to_f[mod.map()](w["p"]["temp"])` | a step with that expression, staged; the shorthand opened, its choices said |
| `w["f"] = "to_f[mod.map()](wf['p']['temp'])"` | the same, from text (what the UI sends) |
| `w["f"] = to_f(temp=w["p"]["temp"])` | the same: a plain call reading the workflow is a step (D38; target, X1) |
| `w["p"] = df` | a data step: in its text when small (`core.load_table(data=…)`), else written to a file (X16, target) |
| `w["e"] = None` | the empty step |
| `w["g"] = w["p"][0:2]["temp"]` | a linked copy (§0): `core.take[mod.calls.once()](table=wf["p"][0:2]["temp"])`, said |
| `w["g"] = w["f"].expression` | a copy of `f`'s expression (today `w["f"].recipe.expression`) |

Every expression is stored in its canonical form, **fully explicit**: which
cells every binding reads, how many calls, what each argument gets, where its
values land (D42). What you wrote and what was said go to the log.

| To see | Write | |
|---|---|---|
| the canonical form | `w["f"].expression.text`; printing the step shows it | built as `w["f"].recipe.text` |
| what you wrote, and how it was opened | `w["f"].expression.written`, `.said` | built as `.recipe.written`, `.recipe.said` |
| an expression's canonical form **before** assigning it | `w.check(expr)`: the canonical form, what would be said, the problems, the plan; nothing staged | target |
| both in the UI | the expression as typed, and its canonical form beside it | phase 6 |

## 8. References and the grid

A reference is an address; what it holds is **always a grid of cells**: the
cells at that address in the current data. Before its step runs, a planned
grid of pending cells; if it can't run, nothing. How those cells reach a tool
(a value, a list, a dict, a DataFrame) is [rules.md](rules.md) §0. Cell, row,
column, block and table are only sizes.

## 9. Where everything lives

```
w["f"]  (holds nothing: reads when asked)
  │
  ├─ the recipe ─── the workflow: name, order, expression, notes, the log           saved as text
  ├─ the ledger ─── in memory, always: the sheet's state and the mappings;          small: rules and exceptions
  │                 each run's part kept in the kernel's store, by run key
  ├─ the sheet ──── in memory: the loaded values, references, markers              released to references when memory is needed
  ├─ the values ─── on disk or in files, by the ledger's storage                   a cache: re-made by running
  └─ worked out ─── status; the plan                                               never stored
```

The recipe is the truth and is always kept; runs can be re-made, so they're a
cache; status and the views are worked out, never stored, so nothing can
disagree with the recipe or the runs.

## 10. What it rests on

D10 (staging is assigning), D31–D32 (the handle; `wf` is the workflow it
lands in; isolated), D33/D37 (one workflow per kernel, its parent), D34 (the
staged state needs no kernel), D38 (any spelling that maps to one canonical
form), D39 (the step object), D40–D43 (the owner's step model, the grid
conventions, the canonical form always explicit, the step's data:
decisions.md), §0, carried from blocks.md §1 (a reference is an address; a reference
assigned as a step is a linked copy), model.md §8 (step states; the empty
step is staged), and the cleanup items closed: X9, X10, X12, X17–X25.

## 11. Decided in review (owner, 2026-12-01)

- The step holds `name`, `notes`, `expression` and `data`; `data` holds the
  `ledger` and the `sheet` (D43). "Output" isn't used as a noun: a step's
  data, a run.
- The sheet is what you see, and the first thing the UI shows of a step: a
  DataFrame of its loaded values, references to values not loaded, and
  markers where there's no value.
- The ledger holds the sheet's state and the mappings, never values; it
  presents the sheet. Its parts are DataFrames, reached through the hierarchy.
- Re-running only the failed cells, `run(only="failed")`: yes, planned.
- Typing over a computed cell: refused; only its expression changes it
  (methods that add to a step may come later).
- Tools with side effects: later; until then tools are assumed pure and
  `refresh()` covers a hidden read. A workflow used as a tool: not yet.

## 12. Open decisions (owner)

| # | Question | Recommended |
|---|---|---|
| O1 | A reference by row number or list: whatever is at those positions now (one rule for every reference), or follow its rows (today, W2, TK6)? | "whatever the current data is" (owner, 2026-12-01), for every reference |
| O3 | `drop` stored as a drop ("all but `k`" when columns are added), or as today's kept columns? | as a drop |
| O4 | the selection methods' names in expressions: `.to_dict()`, `.to_frame()`, `.each()` | as named |
| O5 | a refusal lists the lightest fix first: a selection method, then a type, then a verb | yes |
| O6 | the history's memory limit: a count of entries, or bytes? | a kernel setting |
| O7 | A refusal is two things today: some make the step `invalid` with the problem on it; others, found opening a shorthand (R5, R6, R8), raise an error at assignment and no step is made. One way? | always kept on the step as `invalid`, with the problem and its fix, as Excel keeps a formula showing `#NAME?`; only Python's own errors raise |
| O8 | The methods model: what you call on each part (selecting, `where`, choosing a run, pinning, comparing, opening a cell, `w.check`) | the next model, after this one |

O2 (the path to the values) is closed by D43: the values are in `w["f"].data.sheet`.
