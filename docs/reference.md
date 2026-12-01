# Simple Steps: the reference

Every object you hold in Simple Steps 2.0, and every method on it. For the
ideas behind them, read [guide.md](guide.md) first.

Each method is one of two kinds:

- **change**: changes what a step is or what its sheet shows. Recorded, with
  who and when; can be undone.
- **access**: reads. Never recorded, never changes anything, and safe to call
  at any time.

```
Kernel
└── workflow                          Workflow
    ├── [name]                        Step
    │   ├── .expression               Expression
    │   ├── .status                   Status
    │   ├── .notes                    str
    │   └── .data                     Data
    │       ├── .sheet                DataFrame: what you see
    │       ├── .ledger               Ledger: tables about the data
    │       └── .cell(r, c)           Cell
    └── .sections[name]               Section
```

---

## Kernel

What runs one workflow. You make one, and it makes its workflow.

| | Kind | Returns | |
|---|---|---|---|
| `Kernel(catalog)` | — | `Kernel` | a kernel and its empty workflow |
| `k.workflow` | access | `Workflow` | its workflow |
| `k.save(folder)` | access | — | writes the workflow, its history, and any data that can't be made again |
| `Kernel.load(folder, catalog)` | — | `Kernel` | a saved session; nothing runs |

## Catalog

What a workflow may use.

| | |
|---|---|
| `Catalog(tools=[…], resources=[…], loaded={…})` | your functions, resource types and ready-made resources |
| `@simple_step_tool` | marks a function as a tool; its type hints say what it takes and makes |
| `@simple_step_resource` | marks a class as a resource type (a database, a model client) |

---

## Workflow

The steps, in order, their sections, and what's defined for them.

**Steps**

| | Kind | Returns | |
|---|---|---|---|
| `w["f"]` | access | `Step` | the step named `f` |
| `w["f"] = expression` | **change** | — | sets `f`'s expression: added at the end if new, replaced in place if not. Also accepts text (`"to_f(temp=wf['p']['temp'])"`), a DataFrame (data), a reference (a step showing those cells), or `None` (an empty step) |
| `w.steps` | access | `tuple[str]` | the step names, in order |
| `w.insert(i, "f", expression)` | **change** | — | a new step at position `i` |
| `w.move("f", i)` | **change** | — | moves a step |
| `w.rename("f", "g")` | **change** | — | renames a step and its column; everything it made is kept |
| `w.remove("f")` | **change** | — | removes a step (refused while another step reads it) |
| `w.edit("p", fn)` | **change** | — | changes a data step's cells: `fn` takes its table and returns the edited one |

**Sections and resources**

| | Kind | Returns | |
|---|---|---|---|
| `w.section("convert", first="p", last="f")` | **change** | — | names a run of consecutive steps |
| `w.sections["convert"]` | access | `Section` | a section |
| `w.define("db", ClinicalDB, url=…, api_key=env("KEY"))` | **change** | — | defines a resource; read in a step as `res["db"]` |

**Checking, versions, undo**

| | Kind | Returns | |
|---|---|---|---|
| `w.check(expression)` | access | `Check` | what assigning it would give, without assigning: `.expression`, `.status`, `.sheet` (the staged sheet) |
| `w.version` | access | `int` | the workflow's version: it goes up with every change |
| `w.at(12)` | access | `Workflow` (read-only) | the workflow as it was at version 12 |
| `w.history` | access | DataFrame | every change to the workflow and its steps, in order: what, who, when |
| `w.undo()` / `w.redo()` | **change** | — | undoes or redoes the last change to the workflow itself: adding, removing, renaming, moving a step; sections; resources |
| `w.run()` | **change** | — | runs every step that isn't current |
| `with w.as_client("ann · tab 2"):` | — | — | changes inside are recorded as made by `ann · tab 2` |
| `w.notes` | access, settable | `str` | your markdown about the workflow; setting it is a change |

## Section

| | Kind | Returns | |
|---|---|---|---|
| `s.steps` | access | `tuple[str]` | its steps |
| `s.status` | access | `Status` | its worst step's status, and which steps need a run |
| `s.run()` | **change** | — | runs its steps, reading the steps before it as they are |

---

## Step

`w["f"]`. Inside an expression, a step is a **reference** to its cells,
conventionally written `wf["p"]["temp"]` (`wf` is like `self`); everywhere
else, it's the step.

| | Kind | Returns | |
|---|---|---|---|
| `f.name` | access | `str` | its name |
| `f.notes` | access, settable | `str` | your markdown; setting it is a change |
| `f.expression` | access | `Expression` | what it does |
| `f.status` | access | `Status` | how it is |
| `f.data` | access | `Data` | what it made, and everything about it |
| `f.run()` | **change** | `Status` | runs what it reads that isn't current, then it; a result already made for the same expression and inputs is reused |
| `f.refresh()` | **change** | `Status` | runs it again even though nothing changed: for a function that reads the outside world |
| `f.clear()` | **change** | `Status` | drops what it made; back to its staged sheet |
| `f.undo()` / `f.redo()` | **change** | `Status` | undoes or redoes the last change to its sheet: an expression set, data edited, a run, a refresh, a clear |

**Selecting** gives the same step, narrowed to some cells. Use it in an
expression, or to look at or run part of a step:

| | Returns | |
|---|---|---|
| `f[0:10]`, `f[3]`, `f[[0, 2]]` | `Step` (narrowed) | rows by number |
| `f["temp"]`, `f[["temp", "city"]]` | `Step` (narrowed) | columns by name |
| `f[0:10]["temp"]` | `Step` (narrowed) | rows, then columns |
| `f[cols["temp"] > 20]` | `Step` (narrowed) | the rows that pass a test |
| `f[0:5].run()` | `Status` | runs only the cells selected: try a slow function on a few rows |
| `f[0:10].data` | `Data` | the data of those cells only |

A step is never a list of values: `len(f)`, `for x in f` and `f["temp"] * 2`
are refused, and say how to get the values (`f.data.sheet`) or compute on
them (a tool).

## Expression

`f.expression`: what a step does.

| | Returns | |
|---|---|---|
| `e.written` | `str` | what you wrote |
| `e.text` | `str` | the canonical form: what's stored and run. Printing the expression shows it |
| `e.said` | `tuple[str]` | how what you wrote became the canonical form, one choice per line |
| `e.tool` | `Tool` | the function: its name, parameters, return type, docs |
| `e.modifiers` | `tuple` | how it's applied: input, calls, run, output |
| `e.arguments` | `dict` | each parameter and what it's given: a reference, a literal or a resource |
| `e.reads` | `tuple[str]` | the steps it reads |

## Status

`f.status`: one word, with why. It compares equal to its word:
`f.status == "failed"`.

| | Returns | |
|---|---|---|
| `str(s)` | `str` | `staged`, `completed`, `failed`, `stale` or `invalid` |
| `s.why` | `str` \| `None` | `"1 of 3 cells failed: ValueError: too hot"`, `"input 'p''s data changed"` |
| `s.problems` | `tuple` | why it can't run, each with how to fix it |
| `s.warnings` | `tuple` | what ran, but should be looked at |

---

## Data

`f.data`: everything a step made, and everything about it. Narrowed by
selecting, and every part narrows with it.

**What it holds**

| | Returns | |
|---|---|---|
| `d.sheet` | DataFrame | what you see: each cell its value, a reference to a value too big to show (`Ref(…)`), or a marker (§Markers). The header's second line, `d.sheet.attrs["columns"]`, gives each column's type, how sure, and why if unknown |
| `d.block` | 2-D array | the cells' values only, without row labels or column names; references are loaded first |
| `d.ledger` | `Ledger` | tables about the data |
| `d.cell(row, column)` | `Cell` | one cell |

**Choosing cells**

| | Returns | |
|---|---|---|
| `d[0:10]`, `d["f"]`, `d[cols["f"] > 80]` | `Data` | narrowed, as a step narrows |
| `d.where(state="failed")` | `Data` | the cells in a state: `pending`, `failed`, `blocked`, `maybe`, … |
| `d.where(made_from=wf["p"][3])` | `Data` | the cells made from those |
| `d.head(n)`, `d.page(i)` | `Data` | the first `n` rows; one page of rows |
| `d.run()` | `Status` | **change**: runs only these cells (`f.data.where(state="failed").run()` runs the failed ones again) |

**Where it came from, and went**

| | Returns | |
|---|---|---|
| `d.came_from` | `Data` | the cells these were made from, in earlier steps |
| `d.used_by` | `Data` | the cells made from these, in later steps |

**Before and after**

| | Returns | |
|---|---|---|
| `d.pinned()` | `Data` | this result, fixed: it won't change when the step runs again |
| `d.current` | `bool` | whether this is what the step shows now; if not, `d.status.why` says why |
| `d.compare(other)` | `Data` | the cells whose value or state differ between the two, by row and column, not by position |

## Cell

`f.data.cell(1, "f")`: one cell, and everything about it.

| | Returns | |
|---|---|---|
| `c.value` | any | its value; loads it if it isn't loaded |
| `c.state` | `str` | `known`, `pending`, `failed`, `blocked`, `maybe`, `absent` |
| `c.why` | `str` \| `None` | why it's in that state |
| `c.call` | `Call` | the call that made it: what it read (each input cell, and its value), the function, outcome, attempts, time |
| `c.made` | `str` | which part of the call's result it is: the value, a key of a dict, an item of a list, a column of a table, kept from the input, given |
| `c.came_from` | `Data` | the cells it was made from |
| `c.used_by` | `Data` | the cells made from it |
| `c.open()` | any, or `Data` | the value, loaded; a value that's a table opens as data, with its own sheet |

## Ledger

`f.data.ledger`: everything about a step's data, as tables. Each is a
DataFrame, so anything pandas does works on it. Narrowed by selecting, like
the data.

| Table | One row per | Columns |
|---|---|---|
| `runs` | run, and the staged plan | run · current · stale because · when · took · rows · known · failed · blocked |
| `read` | step a run read | run · step · version · changed since |
| `columns` | column | column · type · certainty (declared, observed, unknown) · why · made · from |
| `rows` | row | row · exists (yes, maybe, unknown) · from · call |
| `calls` | call | call · reads · outcome · why · attempts · took |
| `cells` | cell not simply known | row · column · state · why |
| `storage` | stored piece of data | rows or cell · where (memory, disk, a file) · size |
| `history` | change or run | version · kind · written · text · said · who · when |

| | Returns | |
|---|---|---|
| `l.run(key)` | `Ledger` | the tables for an earlier run |
| `l.plan` | `Ledger` | the tables for the staged plan: what a run will make |

---

## Markers

What a cell of a sheet shows when it has no value to show. Each is a small
object, never text, so a value that happens to be the word `"pending"` is
never mistaken for one.

| Marker | Shown | Means |
|---|---|---|
| `Pending` | `· pending` | a value will be here when the step runs |
| `Maybe` | `~ maybe` | this row may not exist |
| `Failed(why)` | `✗ why` | the function failed for this cell |
| `Blocked(why)` | `· blocked` | a cell this one needs failed |
| `Unknown(why)` | `?` | not known until the step runs |
| `Gap` | (blank) | no value at all |
| `Ref(…)` | `Ref(image 7c2e…, 6.2 MB)` | a value not loaded: `cell.open()` loads it |

## Writing expressions

| | |
|---|---|
| `wf["p"]` | a reference to step `p` of **the workflow this step is in**: in a step's expression, `wf` is what `self` is in a method. Your workflow's own name works too (`w["p"]` is stored as `wf["p"]`). Outside an expression, use your workflow (`w["p"].data`): `wf` alone isn't tied to one |
| `cols["temp"] > 20` | a test on a column, for choosing rows |
| `mod.map()`, `mod.collapse(by=…)`, `mod.transform(by=…)`, `mod.rolling(n=…)`, `mod.expand()`, `mod.filter()`, `mod.pipe()`, `mod.source()` | how a function is applied, when you want to say so ([guide.md](guide.md) §6) |
| `mod.retry(times=…)`, `mod.timeout(seconds=…)`, `mod.try_except(default=…)` | how each call is run |
| `mod.output.unnest(into="rows" \| "columns" \| "table")`, `mod.output.expect(rows=…, columns=…)` | where a result goes; what you expect |
| `wf["p"]["temp"].tolist()`, `.sum()`, `.mean()`, … | how a reference arrives at a function: the whole column as a list; computed first |
| `load_table("file.csv")`, `join(…)`, `pivot(…)`, `melt(…)` | core's own steps |
