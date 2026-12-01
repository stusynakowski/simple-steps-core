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

## 1. The goal: Excel, with a little extra structure

| Excel | Simple Steps |
|---|---|
| a workbook | a **workflow**: steps in order, each reading only the steps before it (a DAG) |
| a sheet, filled by one formula | a **step**: its **expression** fills its **sheet** |
| what you see | the **sheet**: values where known, markers where not |
| what's in the cells | `data.values`: any Python value, a number, an image, a video, a whole grid |
| `#VALUE!`, `#N/A` | `data.state`: each cell's state, shown on the sheet as `✗`, `· pending`, … |
| the formula bar, trace precedents and dependents | `data.ledger`: how every cell was made, and where it came from |
| recalculating | run on request; a kept run reused; what's out of date says why |
| — | every expression stored in one **canonical form**, so what runs is never ambiguous |

## 2. The words

One word per idea, in code, API and docs; the retired words aren't used.
(The old engine's words are in [../model.md](../model.md) §2.)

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
| **cell, row, column, block, table** | sizes of a grid of cells; a block is any rectangle | |
| **data** | everything a step made, and everything about it: its ledger, values, state and sheet (§5) | *output*, as a noun |
| **ledger** | the references and metadata about a step's data: status, plan, runs, how each cell was made, where it came from, where its value is, history; never values (owner, 2026-12-01: this meaning replaces the old engine's, where it was retired) | |
| **values** | what's loaded in memory now, quick to read | |
| **state** | each cell's state, a grid the shape of the values | |
| **sheet** | what you see of a step's data: values where known, markers where not, a header of names and types (owner, 2026-11-23: "one expression mapping from sheet to sheet") | |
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

A step reads only steps before it. In saved text, `wf["p"]` means "step `p`
of the workflow this step is in"; in a session `w["p"]` is the same
reference, bound to `w` (D32). Workflows are isolated from each other.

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
    ├── ledger           references and metadata, never values: tables (§5)        [store, recipe]
    ├── values           what's loaded now: a DataFrame                             [memory]
    ├── state            each cell's state: a DataFrame the shape of the values     [worked out]
    └── sheet            what you see: values + state, laid out                     [worked out]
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
| `w["f"].name` | `w["f"].step` |
| `w["f"].notes` | — |
| `w["f"].expression` (`.written`, `.text`, `.said`, `.reads`, …) | `w["f"].recipe` (`.expression`, `.text`, `.written`, `.said`, `.reads`, `.section`) |
| `w["f"].data.ledger.status` | `w["f"].state` (`.step`, `.why`, `.problems`, `.warnings`) |
| `w["f"].data.ledger` tables | the plan, kept runs, lineage, exceptions and the log exist; not as these tables |
| `w["f"].data.values` | `w["f"].data` (a DataFrame) |
| `w["f"].data.state` | `w["f"].state.grid` |
| `w["f"].data.sheet` | — |
| a step's history | `w["f"].history` |

## 5. The data

```
w["f"].data
├── ledger           references and metadata: never values
│   ├── status       the step: status · why · problems · warnings               [worked out]
│   ├── runs         each run, and the plan (the run that hasn't happened):     [store]
│   │                current or not · stale because · when · how long · counts ·
│   │                refused, and why
│   ├── read         per run, the steps it read: the version read, changed since?
│   ├── columns      per run: name · type · declared / observed / unknown, and why ·
│   │                how it's made (the value, a key, an item, a table's column,
│   │                kept, a group key, given) · its sources and scope
│   ├── rows         per run: each row's call
│   ├── calls        per run: each call's reads · outcome · why · attempts · time
│   │                (failed, dropped, blocked and slow calls each a record; the rest summarised)
│   ├── cells        per run: only the exceptions, a state and why
│   ├── storage      per run: where the values are (memory, disk, a file), each chunk
│   │                of rows and each big value, with size and a preview
│   └── history      the step's changes and runs: kind · version · as written · canonical ·
│                    said · run · who · when, up to a memory limit                [recipe + store]
├── values           the current run's loaded cells: a DataFrame                   [memory]
├── state            each cell's state: a DataFrame the shape of the values        [worked out]
└── sheet            what you see                                                   [worked out]
```

### The ledger: tables

**Every part of the ledger is a table, a DataFrame**, keyed so they join:
rows by their row number, steps by name, runs by their run key; core's ids
stay hidden. So anything pandas does works on it:

```python
calls = w["f"].data.ledger.calls
calls[calls.outcome == "failed"].groupby("why").size()       # failures by reason
w["f"].data.ledger.columns.query("certainty == 'unknown'")   # what isn't known yet, and why
```

**The plan is a run that hasn't happened:** its row in `runs` is `plan`, its
`columns` have declared types, its `calls` are all `pending` and say what
they'll read. "Planned vs got" is two rows of the same tables.

**Navigating narrows the tables:** a selection (`w["f"].data[0:10]`,
`w["f"].data.where(state="failed")`) narrows every table to its cells;
choosing a run narrows them to that run; the current run is the default.

**Two kinds of reference live in the ledger:** **lineage** (in `columns`,
`rows` and `calls`), from a cell to the cells it was made from; **storage**,
to where its value is.

**How any cell was made** is always these, read together:

```
value(row r, column c)  =  made_c( tool( arguments( call(r) ) ) )
```

`call(r)` from `rows`; `arguments` from the expression's references × the
call's scope, read from the steps at the versions in `read`; `tool` from the
expression; `made_c` from `columns`. Built: rows' calls and columns' sources
(as lineage). Target: how each column is made, the call records, the tables
themselves, and keeping the versions read reachable.

**At scale** the tables are built when asked, for the selection asked, from
the ledger's compact form (rules, exceptions, summaries), never kept at full
size. Narrow first.

### Values, state and sheet

| | Is | Stored |
|---|---|---|
| **values** | the current run's loaded cells, a DataFrame. A small value (a number, short text, a date, `None`, a gap) is held in its chunk; a big or complex one (a DataFrame, an array, an image, a video, a grid) is stored on its own, and loads when opened. What isn't loaded is found through the ledger's storage, or re-made by running | in memory, partly or wholly |
| **state** | each cell's state, a DataFrame the shape of the values: from its call's outcome and its value | worked out |
| **sheet** | what you see, and the first thing the UI shows: a header (each column's name and type, and why if unknown), then the rows, each cell showing its value or `· pending`, `✗` and why, `~ maybe`, `None`, a gap, a big value shortened | worked out, a page at a time |

A value that can't be saved is memory only, and says so: "not kept: refresh
to get it again". Never released: the recipe, and a source with no file
(written to disk when given).

**Today:** a run's values are a whole table in memory; lineage, the
exceptions, the plan and the planned grid are built; the tables, chunks,
references, the memory limit and paging are target ([plan.md](plan.md),
phases 6–7).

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
| `w["g"] = w["p"][0:2]["temp"]` | a linked copy (blocks.md §1): `core.take[mod.calls.once()](table=wf["p"][0:2]["temp"])`, said |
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
  ├─ the runs ───── the kernel's store, by run key: the ledger's run tables,        a cache: re-made by running
  │                 the values on disk; kept refusals
  ├─ in memory ──── values: the chunks and big values loaded now                   released when memory is needed
  └─ worked out ─── status; the plan; state; the sheet                             never stored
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
app-surface.md §9), blocks.md §1 (a reference is an address; a reference
assigned as a step is a linked copy), model.md §8 (step states; the empty
step is staged), and the cleanup items closed: X9, X10, X12, X17–X25.

## 11. Decided in review (owner, 2026-12-01)

- The step holds `name`, `notes`, `expression` and `data`; `data` holds the
  `ledger`, `values`, `state` and `sheet` (D43). "Output" isn't used as a
  noun: a step's data, a run.
- The ledger and the values are DataFrames, reached through the hierarchy.
- The sheet is what you see, and the first thing the UI shows of a step.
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

O2 (the path to the values) is closed by D43: `w["f"].data.values`.
