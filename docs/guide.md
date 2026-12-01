# Simple Steps: the guide

Simple Steps is a spreadsheet where every formula can be any Python function,
and every cell can hold any Python value: a number, a piece of text, an
image, a video, a whole table. You build a **workflow** of **steps**; each
step applies one function to the cells of the steps before it and makes a
**sheet**. You can see what a step will make before it runs, look at every
cell and how it was made, change anything and see what's affected, and undo.

*This guide describes Simple Steps 2.0 as designed. Every object and method
is listed in [reference.md](reference.md). What's built so far is tracked in
[design/expression-grammar/plan.md](design/expression-grammar/plan.md).*

## 1. The idea, in Excel's terms

| Excel | Simple Steps |
|---|---|
| a workbook | a **workflow** |
| a sheet, filled by a formula | a **step**: its **expression** fills its **sheet** |
| a formula | an **expression**: a Python function, how it's applied, and the cells it reads |
| `#VALUE!` | a cell's **state**: `✗ failed`, and why |
| trace precedents, trace dependents | `came_from`, `used_by` |
| undo | `undo()`, on a step or the workflow |

The structure that keeps it simple:

- **One expression per step.** A step's whole sheet comes from one expression.
- **A step reads only steps before it.** The workflow is a chain, never a loop.
- **A step reads cells, not headers.** Column names and row numbers say *which* cells; the cells' values are what a function gets.

## 2. Starting

```python
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog, simple_step_tool, load_table, mod, wf

@simple_step_tool
def to_f(temp: float) -> float:
    """Celsius to Fahrenheit."""
    return temp * 9 / 5 + 32

k = Kernel(Catalog(tools=[to_f]))
w = k.workflow
```

A **kernel** runs one workflow. **Tools** are your Python functions, made
available to the workflow through its catalog; type hints on their parameters
and return value let Simple Steps know what a step will make before it runs.

## 3. Writing a step

```python
w["p"] = load_table("readings.csv")          # a step that loads data
w["f"] = to_f(temp=wf["p"]["temp"])           # a step that converts every row's temp
```

Assigning a step **stages** it: nothing runs yet, but its sheet already shows
what it will make (§4). `wf["p"]["temp"]` is a **reference**: the `temp` column
of step `p`.

**`wf` is to a step's expression what `self` is to a method:** the generic
name for "the workflow this step is in". Inside an expression, write
`wf["p"]`; your workflow's own name works too (`w["p"]` means the same and is
stored as `wf["p"]`). Outside an expression, to look at or run a step, use
your workflow: `w["f"].run()`, `w["f"].data.sheet`. Data you already have in Python can be a step too:
`w["p"] = my_dataframe`.

A step can be written several ways; they all mean the same thing, and
Simple Steps stores one exact form, the **canonical form**:

```python
w["f"] = to_f(temp=wf["p"]["temp"])                 # a plain call
w["f"] = to_f[mod.map()](wf["p"]["temp"])          # with how it's applied written
w["f"].expression.written     # 'to_f(temp=wf["p"]["temp"])'         what you wrote
w["f"].expression.text        # 'to_f[mod.calls.each_row(), mod.output.place("row")](temp=wf["p"]["temp"])'
w["f"].expression.said        # ('one call per row: to_f takes one value, and temp is a column', …)
w.check(to_f(temp=wf["p"]["temp"]))    # the same, without assigning: what it would make
```

When something could mean two things, Simple Steps doesn't guess: the step is
marked **invalid**, says both readings, and the simplest way to choose (§6).

## 4. The sheet: what you see

```python
w["f"]                 # printing a step shows its sheet
w["f"].data.sheet      # the sheet itself: a DataFrame
```

```
Step f   2 of 2 in w   failed: 1 of 3 cells failed: ValueError: too hot
────────────────────────────────────────────────────────────────────
expression   to_f[mod.calls.each_row(), mod.output.place("row")](temp=wf["p"]["temp"])

     f
     float (declared, observed)
  0  50.0
  1  ✗  ValueError: too hot
  2  68.0
```

Each cell shows **its value**, a **reference** to a value too big to show
(`Ref(image 7c2e…, 6.2 MB)`: open it to see it, §9), or a **marker** where
there's no value:

| Marker | Means |
|---|---|
| `· pending` | a value will be here when the step runs |
| `~ maybe` | this row may not exist (a filter decides) |
| `✗ why` | the function failed for this cell, and why |
| `· blocked` | a cell this one needs failed |
| `?` | not known yet, and why: a row count, a column's name or type |
| `None` | the function returned `None`: a value |
| (blank) | a gap: no value at all |

**Before a step runs, its sheet shows only what's known.** A step applied to
each row of a 3-row table shows 3 rows of `· pending`; a filter shows a `?`
row for each row that may be kept, with where it comes from (`? ← p[1]`); a
function that returns a dict to be spread into columns shows a `?` column,
"the keys of the dict `record` returns". Give the function type hints, or
write what you expect (`mod.output.expect(columns=[…])`), and more is known
before it runs.

A step's **status** is one of: `staged` (not run), `completed`, `failed`
(some cells failed), `stale` (something it read has changed, and why), or
`invalid` (it can't run, and what to fix).

## 5. Referring to cells

```python
wf["p"]["temp"]                 # a column
wf["p"][0]                      # a row
wf["p"][0:10]["temp"]           # rows 0–9 of a column
wf["p"][0]["temp"]              # one cell
wf["p"][["temp", "city"]]       # several columns
wf["p"][cols["temp"] > 20]      # the rows where temp > 20
```

Rows come first, then columns. A reference always points at cells of an
earlier step. The same selection works on your workflow to look at cells:
`w["p"][0:10]["temp"].data.sheet`. Put a reference on its own, and it becomes a step showing
those cells, kept up to date: `w["hot"] = wf["p"][cols["temp"] > 30]`.

## 6. How a function gets its cells

Write your functions for plain values. Simple Steps feeds them like Excel
fills a formula down:

| You give | The function takes | It's called | It gets |
|---|---|---|---|
| a column | one value (`float`, `str`, …) | once per row | that row's cell |
| a column | a list (`list[float]`, a tuple, an array, a Series) | once | the whole column |
| a row | a `dict` | once | the row as `{column: value}` |
| a table | one value per parameter | once per row | each parameter the column of its name |
| a table | a `DataFrame` | once | the table |
| one cell | one value | once | its value |
| a number, a word | anything | — | as written |

**Per row**, each result goes beside its row, in a column named after the
step. **Once**, the result is one cell. A list or dict returned stays in one
cell; to spread it, say so: `mod.expand()` makes one row per item,
`mod.output.unnest(into="columns")` one column per key. A function that
returns a DataFrame once makes the step's whole sheet.

**Reducing** many cells to one:

```python
w["total"] = total(xs=wf["p"]["temp"])                       # one cell: the sum of the column
w["by_city"] = total[mod.collapse(by="city")](wf["p"]["temp"])   # one row per city
w["share"] = to_share[mod.transform(by="city")](wf["p"]["temp"]) # each row its city's value
w["rolling"] = mean[mod.rolling(n=3)](wf["p"]["temp"])        # each row its last 3
```

**When it's ambiguous**, the step says both readings and the lightest fix,
in this order: pick fewer cells (a column, not the table); name the
parameter; say on the reference how it should arrive (`.tolist()` for the
whole column); give the function's parameter a type; or write how it's
applied (`mod.map()`, `mod.collapse()`).

## 7. Running

```python
w["f"].run()            # runs what f reads first, then f
w["f"][0:5].run()       # only the calls for rows 0–4: try a slow function on a few rows first
w["f"].data.where(state="failed").run()     # run again only the cells that failed
w["f"].refresh()        # call the function again though nothing changed (a database, an API)
w["f"].clear()          # drop what it made; back to its staged sheet
```

A step that has already run with the same expression and the same inputs is
never run again: its earlier result is shown. When something it read
changes, it's **stale**, and says why ("input 'p''s data changed"); its last
values stay visible until it runs again.

## 8. Understanding a cell

```python
w["f"].data.cell(1, "f")
#   value    ✗
#   state    failed: ValueError: too hot
#   call     #1 read p[1].temp = 30.0 → to_f → raised (1 attempt, 2 ms)
#   column   f: float, declared; the value to_f returned

w["f"].data.cell(1, "f").came_from        # the cells it was made from: p's row 1, temp
w["p"][1].data.used_by                    # every cell p's row 1 went into, in later steps
```

The **ledger** keeps everything about a step's data, as tables you can query:

```python
led = w["f"].data.ledger
led.calls          # each call: what it read, outcome, why, attempts, time
led.columns        # each column: type, how sure, why if unknown, how it's made, where from
led.runs           # each run, and the staged plan: current or stale, and why
led.history        # every change and run: what was written, who, when
led.calls.query("outcome == 'failed'").groupby("why").size()   # failures by reason
```

Select first, and every table narrows: `w["f"].data[0:10].ledger.calls` is
the calls for those cells only.

## 9. Cells that hold anything

A cell can hold an image, a video, a long text, or a whole table. Big values
appear on the sheet as a reference with a preview; open one to load it:

```python
w["frames"].data.cell(3, "frame").open()     # the image; a table opens as its own sheet
```

You never manage memory: values are loaded when you look and put aside when
memory is needed. A large table doesn't load until you look at part of it;
`w["big"][0:100]` loads 100 rows.

## 10. Changing things, and undoing

```python
w["f"] = to_f(temp=wf["p"]["temp_c"])       # change a step: its sheet shows what it will make
w["p"] = new_readings                      # change data: every step reading it is stale
w.edit("p", lambda t: t.set_value(1, "temp", 31.0))     # change one cell of a data step

w["f"].undo()            # undo the last change to f's sheet: an expression, data, a run, a clear
w["f"].redo()
w.undo()                 # undo the last change to the workflow: adding, removing, renaming, moving a step

w.rename("f", "fahrenheit")      # renames the step and its column; keeps everything it made
w.section("convert", first="p", last="f")
```

Undoing a change that a step had already run with brings back what it made
at once, without running it again. Every change is recorded, with who and
when; undoing is recorded too.

## 11. Before and after

```python
before = w["f"].data.pinned()     # this result, whatever happens next
w["p"] = new_readings; w["f"].run()
w["f"].data.compare(before)       # the cells whose value or state changed
w.at(12)["f"].data.sheet          # f as it was at the workflow's version 12
```

## 12. Saving

```python
k.save("study")                   # the workflow, its history, and what can't be made again
k2 = Kernel.load("study", catalog)
```

A saved session is the recipe and its history, plus any data that can't be
made again. Results that can be are made again when you run.

## The words

| Word | Means |
|---|---|
| **workflow** | the steps in order |
| **step** | a name, an expression, and the sheet it makes |
| **expression** | a function, how it's applied, and the cells it reads |
| **reference** | an address of cells in an earlier step: `w["p"][rows][columns]` |
| **sheet** | what you see of a step: its cells, under a header of names and types |
| **cell** | one place in a sheet, holding one value, or a reference to one, or a marker |
| **ledger** | everything about a step's data: how each cell was made, where it came from, every run and change |
| **status** | staged, completed, failed, stale or invalid, and why |
| **kernel** | what runs a workflow |
