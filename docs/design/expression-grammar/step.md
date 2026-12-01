# The model: the workflow and the step

*The authoritative page for the new core's names, the workflow, the step
object, and what status, state and data are (owner, 2026-12-01: "make sure
we sort out the naming conventions of the workflow, the step object, its
structure, how state and data are defined… the goal is to feel like Excel,
with a little extra structure").* How a tool meets the cells it's given is
[rules.md](rules.md); the order of work is [plan.md](plan.md). **Where this
page and another disagree, this page wins and the other is a bug.**

Each part says **built** (in the code today) or **target** (decided, in the
plan). The only undecided points are §12.

## 1. The goal: Excel, with a little extra structure

| Like Excel | The extra structure |
|---|---|
| a workbook of sheets | a **workflow** of **steps**, in order, each reading only the steps before it |
| a formula filled down a sheet | a step's **expression**: one tool applied to the cells it's given |
| `=f(B2)` filled down; `=SUM(B:B)`; a Table's `[@temp]` | the conventions in [rules.md](rules.md) §0: per row or one call; columns matched to parameters by name |
| a cell shows `#VALUE!` | each cell has a **cell state** and a reason; the step has a **status** |
| recalculating | run on request; a kept output reused; what's out of date says why |
| — | every expression stored in one **canonical form**, so what runs is never ambiguous |
| — | every cell knows where it came from (**lineage**) |

## 2. The words

One word per idea, in code, API and docs; the retired words aren't used.
(The old engine's words are in [../model.md](../model.md) §2.)

| Word | Means | Not |
|---|---|---|
| **workflow** | the steps in order, by name; the resources defined; its log | *pipeline* |
| **kernel** | runs one workflow, keeps its outputs and live resources; the workflow's parent (D37) | *engine*, *session* |
| **catalog** | the tools, resource types and ready-made resources a workflow may use; shared, read-only | *registry* |
| **tool** | one Python function, described from its signature | |
| **step** | a step name, a place in the order, and one expression | *node*, *task* |
| **step name** | the step's key: how expressions name it, `wf["f"]`, and its output column's name | |
| **expression** | what a step does: `tool[modifiers](parameter=source)` | *formula* |
| **canonical form** | the one fully explicit way every expression is stored (§8) | |
| **shorthand** | another way of writing an expression; opens into the canonical form, and says how | |
| **modifier** | `mod.<class>.<word>(…)` in the brackets: input, calls, run, output | *orchestration* |
| **reference** | an address of cells, `wf["p"][rows][columns]`; code calls it a pick | *selection* |
| **cell, row, column, block, table** | sizes of a grid of cells; a block is any rectangle | |
| **output** | what a step makes: its data and its state; exists from staging (§6) | *result*, *ledger* |
| **data** | an output's values | |
| **state** | an output's ledger: for each cell, its cell state, why, where it came from, where its value is | |
| **status** | a step's overview: staged, completed, failed, stale, invalid, and why | step *state* |
| **cell state** | known, absent, pending, failed, blocked, maybe, invalid | |
| **lineage** | where each cell came from | |
| **log** | every change to the workflow and every run: as written, who, when | |
| **history** | one step's part of the log, kept up to a memory limit | |
| **run key** | a hash of what a step is and what it read: the same key, the same output | |
| **row id, column id, table id** | core's identities, never shown | |
| **row number** | a row's position, `0…n-1`, as you see it | |

## 3. The workflow

```python
k = Kernel(catalog)                     # the kernel, the parent (D37)
w = k.workflow                          # its workflow, one per kernel (D33)

w["p"] = load_table("readings.csv")     # assigning a step stages it (D10)
w["f"] = to_f[mod.map()](w["p"]["temp"])
w["f"]                                  # the step object (§4)
```

| The workflow has | |
|---|---|
| steps in order, by name: `w["f"]`, `w.steps` | built |
| changing them: assign, `insert`, `move`, `remove`, `rename`, `section`, `define` (a resource) | built |
| `w.log`: each change, as written, canonical, what was said, who (`w.as_client(…)`), when | built for changes; runs: target |
| sections, run as one: `w.section(…)`, `k.run_section(…)` | built |
| `w.check(expr)`: what assigning would give, without assigning (§8) | target |
| nothing else about one step: that's the step object's (one way in) | built |

A step reads only steps before it. In saved text, `wf["p"]` means "step `p`
of the workflow this step is in"; in a session `w["p"]` is the same
reference, bound to `w` (D32). Workflows are isolated from each other.

## 4. The step object

**A step is the one thing you define, its expression, and what follows from it.**

```
w["f"]
  step name     "f": the key
  .status       how it is: the overview
  .notes        your markdown
  .expression   just the expression, in canonical form
  .output       what it made: exists from staging, overwritten by each run
     .data         the values
     .state        the ledger: each cell's state, why, lineage, where its value is
  .history      what happened to it, up to a memory limit
  .run()   .clear()   .refresh()
```

| Member | Is | Built today as | Target |
|---|---|---|---|
| step name | the key | `w["f"].step` | `w["f"].name` |
| `.status` | staged · completed · failed · stale · invalid; why; problems; warnings; the shape: columns (type; declared, observed or unknown, and why), rows (exact or bounds); counts per cell state | inside `w["f"].state`: `.step`, `.why`, `.problems`, `.warnings`, `.columns`, `.rows`, `.counts` | its own member |
| `.notes` | a markdown string; saved; never hashed; logged | — | target |
| `.expression` | the canonical expression; prints as its text; knows what it reads | `w["f"].recipe.expression`, `.recipe.text`, `.recipe.reads` | `w["f"].expression` |
| `.output.data` | the selection's values (a DataFrame), fetched through the state, only what's asked | `w["f"].data` | `w["f"].output.data` |
| `.output.state` | the ledger (§6) | the grid, `[row, col]`, `.where(state)` inside `w["f"].state` | `w["f"].output.state` |
| `.history` | changes (as written, said, who, when), runs, clears, the outputs kept | `w["f"].history`: changes and kept outputs | + runs and clears; a memory limit |
| `.run()` | runs what it reads that isn't current, then it, unless its output is kept; gives its status | built (gives `.state` today) | gives `.status` |
| `.clear()` | drops its outputs and any refusal kept from running it; runs nothing; back to the planned output | built | — |
| `.refresh()` | clear, then run: the tool is called again though nothing in its recipe changed (a database, an API, a file replaced in place) | built | — |
| as written, said | how a shorthand became the expression | `w["f"].recipe.written`, `.recipe.said` | on the change, in `.history` |
| section, reads | the section it's in; the steps it reads | `w["f"].recipe.section`, `.recipe.reads` | `w.section_of("f")`; `w["f"].expression.reads` |

**One object, two roles, by where it's written** ([rules.md](rules.md) §0):
inside an expression it is the reference to its output's cells; asked
anything, it is the step. **Narrowed**, `w["f"][0:2]["x"]`, it is still the
step, for those cells. It is **equal to `wf["f"]…`** by address. Built.

**Never used as values:** iterating, `len`, `in`, arithmetic and comparison
on a reference are refused, naming the fix. Built.

**One way in:** nothing else answers a question about one step; the
kernel's and the workflow's per-step getters are core's internals. Built,
and a test keeps it.

**It holds nothing:** each member is read when asked, from the workflow
(the recipe) or its kernel (the outputs). Before any kernel exists, through
the workflow's viewer, so asking never makes a kernel or runs anything
(D34). Built.

## 5. How a step's status is decided

In this order, every time it's asked (built):

1. **Empty** (`w["e"] = None`): `staged`, holding one cell `"empty"`.
2. **A data step:** `completed`; `invalid` (RW1) while its table is only in memory.
3. **An input is invalid:** `invalid`, "input 'f' is invalid" (RI1); running it runs nothing.
4. **Its own expression can't work** (its plan has problems, a resource can't be built): `invalid`, each problem with its fix.
5. **A refusal found by running** (a join's repeated key, JN9): `invalid`, kept under that run key until the step or an input changes, or it's cleared.
6. **The store holds its current run key:** `failed` when any cell failed or is blocked ("1 of 3 cells blocked: input 'b' failed (f)"), else `completed`.
7. **An older output exists:** `stale`, and why: the step changed, its tool changed, an input's data changed, a file changed, the last run was cancelled.
8. **Otherwise:** `staged`.

The **run key** is a hash of what the step is (its name, its canonical text
with held rows by id, its tool's code, the resources it reads, its inputs'
spec ids) and what it read (each input's data version, each file's content
hash). The same key, the same output: it never runs twice.

## 6. The output: data and state

**The output exists from staging; each run overwrites it.**

| The step is | `.output` |
|---|---|
| staged | the **planned grid**: the plan's columns and types; rows as far as known (`?` rows, `← p[1]`, when they aren't); every cell `pending` |
| completed / failed | the run's cells: values; each cell known, failed or blocked |
| stale | the last output, marked stale, and why |
| invalid | none: the status says why and how to fix it |

**The staged output shows only what is known to be true** (owner,
2026-12-01: "we can only fill in what we know to be true for the staged
representation, and fill in unknown, and a way to represent it"). Every fact
is either known or explicitly unknown, with why:

| Fact | Known | Unknown |
|---|---|---|
| rows | exactly n (numbered); or bounds, each row that may exist a `?` row with where it would come from (`← p[1]`), `…` when there's no upper bound | "decided when it runs", and why |
| a column | its name, its type and how sure (declared, stated, observed) | a known name with `?` for its type, and why ("untyped tool: add `-> float`") |
| more columns | — | one `?` column: "the keys of the dict `record` returns" |
| a cell | `pending`: its row and column are known, a value will be there | `maybe`: its row may not exist; nothing drawn where rows or columns aren't known |

Shape is decided by the canonical form and the tools' types, never by the
shorthand (rules.md §6's table of row bounds). An unknown is made known by a
type (`-> float`, a `TypedDict`) or a written `mod.output.expect(rows=…,
columns=…)`. After the run, the same layout fills in, so what was promised
and what arrived line up. Built: the exact case; the bounded and unknown
cases and the reasons are target ([plan.md](plan.md) pieces 1, 7).

`clear()` puts back the planned grid. The store keeps older outputs by run
key until cleared, up to its memory limit, so undoing an edit reuses one.

**`.output.data`** is the values as a DataFrame, for the selection: a fetch,
not a copy; it loads, through the state, only what's asked
(`w["f"][0:100].output.data` at scale).

**`.output.state`** is the ledger: a mirror of the grid in meaning,
compressed in storage. For any cell it answers its state, why, the cells it
came from, and where its value is. It stores only:

| Part | Holds |
|---|---|
| chunks | blocks of rows: where they are (memory, disk, both), size, the run that made them |
| cells | the exceptions (failed, blocked, pending, maybe) and big values (a reference by id, with type, shape, a preview) |
| lineage | rules, not rows: "row i ← p's row i"; a filter's kept rows; an expand's counts; groups |

**Held or referenced.** A small value (a number, short text, a date, `None`,
a gap) is held in its chunk; a chunk is in memory while it's used, on disk
when it isn't. A big or complex value (a DataFrame, an array, an image, long
text) is stored on its own; the cell holds a reference and a preview. A value
that can't be saved is memory only, and says so: "not kept: refresh to get it
again". Never released: the recipe, and a source with no file (written to
disk when given).

**Today:** outputs are whole tables in memory; the state's exceptions,
lineage and the planned grid are built; chunks, references, the memory
limit and paging are target ([plan.md](plan.md), phases 6–7).

## 7. Giving a step its definition

| Written | Makes |
|---|---|
| `w["f"] = to_f[mod.map()](w["p"]["temp"])` | a step with that expression, staged; the shorthand opened, its choices said |
| `w["f"] = "to_f[mod.map()](wf['p']['temp'])"` | the same, from text (what the UI sends) |
| `w["f"] = to_f(temp=w["p"]["temp"])` | the same: a plain call reading the workflow is a step (D38; target, X1) |
| `w["p"] = df` | a data step: in its text when small (`core.load_table(data=…)`), else written to a file (X16, target) |
| `w["e"] = None` | the empty step |
| `w["g"] = w["p"][0:2]["temp"]` | a linked copy (blocks.md §1): `core.take[mod.calls.once()](table=wf["p"][0:2]["temp"])`, said |
| `w["g"] = w["f"].expression` | a copy of `f`'s expression (today `w["f"].recipe.expression`) |

## 8. Seeing the canonical form

Every expression is stored in its canonical form, **fully explicit**: which
cells every binding reads, how many calls, what each argument gets, where the
output goes (D42). What you wrote and what was said go to the log.

| To see | Write | |
|---|---|---|
| a step's canonical form | `w["f"].expression`; printing the step shows it | built as `w["f"].recipe.text` |
| what you wrote, and how it was opened | the change in `w["f"].history`: `written`, `said` | built (also `.recipe.written`, `.recipe.said`) |
| an expression's canonical form **before** assigning it | `w.check(expr)`: the canonical form, what would be said, the problems, the planned output; nothing staged | target |
| both in the UI | the expression as typed, and its canonical form beside it | phase 6 |

## 9. References and the grid

A reference is an address; what it holds is **always a grid of cells**: the
cells at that address in the current data. Before its step runs, a planned
grid of pending cells; if it can't run, nothing. How those cells reach a tool
(a value, a list, a dict, a DataFrame) is [rules.md](rules.md) §0. Cell, row,
column, block and table are only sizes.

## 10. Where everything lives

```
w["f"]  (holds nothing: reads when asked)
  │
  ├─ the recipe ── the workflow: step name, order, expression, notes, the log      saved as text
  ├─ the outputs ─ the kernel's store, by run key: data, state; kept refusals        a cache: re-made by running
  └─ worked out ── status; the plan; the planned grid; a selection's data and state  never stored
```

The recipe is the truth and is always kept; outputs can be re-made, so
they're a cache; status and views are worked out, never stored, so nothing
can disagree with the recipe or the outputs.

## 11. Printing a step (target)

```
Step f   2 of 3 in w   completed
────────────────────────────────────────────────────────────────────
expression   to_f[mod.calls.each_row(), mod.output.place("row")](temp=wf["p"]["temp"])
notes        Converts to °F for the US report.

output       3 rows × 1 column · 3 known
     f
     float (declared and observed)
  0  50.0
  1  86.0
  2  68.0
```

Staged, the table is the planned grid (`· pending`; `?` rows with `← p[1]`;
an unknown column `?`, with why). Failed cells show `✗` and their reason;
`None` shows `None`, a gap `·`; big values are shortened. At most 10 rows,
then `… n more`. Printing never runs anything or makes a kernel.

## 12. Open decisions (owner)

| # | Question | Recommended |
|---|---|---|
| O1 | A reference by row number or list: whatever is at those positions now (one rule for every reference), or follow its rows (today, W2, TK6)? | "whatever the current data is" (owner, 2026-12-01), for every reference |
| O2 | `.output.data` the only path to the values, or also `w["f"].data`? | only `.output.data`: one way in |
| O3 | `drop` stored as a drop ("all but `k`" when columns are added), or as today's kept columns? | as a drop |
| O4 | the new selection methods' names: `.to_dict()`, `.to_frame()`, `.each()` | as named |
| O5 | a refusal lists the lightest fix first: a selection method, then a type, then a verb | yes |
| O6 | the history's memory limit: a count of entries, or bytes? | a kernel setting |
| O7 | A refusal is two things today: some make the step `invalid` with the problem on it; others, found opening a shorthand (R5, R6, R8), raise an error at assignment and no step is made. One way? | always kept on the step as `invalid`, with the problem and its fix, as Excel keeps a formula showing `#NAME?`; only Python's own errors (a bad call to `mod.…`) raise |

**Decided in review (owner, 2026-12-01):** re-running only the failed cells,
`w["f"].run(only="failed")`: yes, planned. Typing over a computed cell:
refused; only its expression changes it (methods that add to a step may come
later). Tools with side effects (a write, or a read of something not in its
inputs): later; until then tools are assumed pure and `refresh()` covers a
hidden read. A workflow used as a tool: not yet.

## 13. What it rests on

D10 (staging is assigning), D31–D32 (the handle; `wf` is the workflow it
lands in; isolated), D33/D37 (one workflow per kernel, its parent), D34 (the
staged state needs no kernel), D38 (any spelling that maps to one canonical
form), D39 (the step object), D40–D42 (the owner's step model, the grid
conventions, the canonical form always explicit: app-surface.md §9),
blocks.md §1 (a reference is an address; a reference assigned as a step is a
linked copy), model.md §8 (step states; the empty step is staged), and the
cleanup items closed: X9, X10, X12, X17–X25.
