# Simple Steps: the guide

Simple Steps is a spreadsheet where every formula is a Python function you
write, and every cell can hold any Python value: a number, some text, an
image, a video, even a whole table.

You build a **workflow** out of **steps**. Each step runs one function over
cells of the steps before it, and fills its own **sheet**. Before a step runs,
you see what it will make. After, you can ask any cell how it was made. Change
anything, and Simple Steps tells you what's out of date. Undo anything that
changed a sheet.

*This guide describes Simple Steps 2.0 as designed. Every object and method is
listed in [reference.md](reference.md).*

---

## 1. A first workflow

```python
import pandas as pd
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Catalog, simple_step_tool, wf

@simple_step_tool
def to_f(temp: float) -> float:
    """Celsius to Fahrenheit."""
    if temp > 100:
        raise ValueError("too hot")
    return temp * 9 / 5 + 32

k = Kernel(Catalog(tools=[to_f]))       # what runs the workflow
w = k.workflow                          # the workflow

w["p"] = pd.DataFrame({"city": ["a", "b", "c"], "temp": [10.0, 150.0, 20.0]})
w["f"] = to_f(temp=wf["p"]["temp"])     # a step: to_f on every row of p's temp column
```

`f` hasn't run yet, but its sheet already shows what it will make:

```
>>> w["f"]
Step f   2 of 2   staged
expression   to_f[mod.calls.each_row(), mod.output.place("row")](temp=wf["p"]["temp"])

     f
     float
  0  · pending
  1  · pending
  2  · pending
```

Run it, and look again:

```
>>> w["f"].run()
>>> w["f"]
Step f   2 of 2   failed: 1 of 3 cells failed: ValueError: too hot

     f
     float
  0  50.0
  1  ✗  ValueError: too hot
  2  68.0
```

Ask the failed cell how it was made:

```
>>> w["f"].data.cell(1, "f")
value    ✗
state    failed: ValueError: too hot
call     to_f read p[1].temp = 150.0, and raised
```

That's the whole loop: **write a step, see what it will make, run it, look,
ask why.** The rest of this guide is each part in more detail.

---

## 2. The idea, in Excel's terms

| In Excel | In Simple Steps |
|---|---|
| a workbook | a **workflow** |
| a sheet filled by one formula | a **step**: its **expression** fills its **sheet** |
| a formula | an **expression**: a function, how it's applied, and the cells it reads |
| `#VALUE!` | a cell that **failed**, with why |
| trace precedents / dependents | `came_from` / `used_by` |
| undo | `undo()` |

Three rules keep it simple:

1. **One expression per step.** A step's whole sheet comes from one expression.
2. **A step reads only steps before it.** A workflow runs top to bottom, never in a loop.
3. **Functions get values, not headers.** Column names and row numbers say *which* cells; the function receives what's in them.

---

## 3. `wf` and `w`

> **Inside an expression, write `wf`. To look at or run a step, use your workflow.**
>
> ```python
> w["f"] = to_f(temp=wf["p"]["temp"])      # inside an expression: wf
> w["f"].run()                             # outside: your workflow
> w["f"].data.sheet
> ```
>
> `wf` means "the workflow this step is in", the way `self` means "this
> object" inside a method. Writing your workflow's own name inside an
> expression works too (`to_f(temp=w["p"]["temp"])`), and it's saved as `wf`.

---

## 4. Writing a step

Assigning a step **stages** it: nothing runs, but its sheet already shows what
it will make.

```python
w["p"] = load_table("readings.csv")         # a step that loads a file
w["p"] = my_dataframe                       # or data you already have
w["f"] = to_f(temp=wf["p"]["temp"])         # a step that applies a function
w["e"] = None                               # an empty step, to fill in later
```

You can write a step several ways. They all mean the same, and Simple Steps
stores one exact version of each, its **canonical form**:

```python
w["f"] = to_f(temp=wf["p"]["temp"])            # a plain call
w["f"] = to_f[mod.map()](wf["p"]["temp"])     # saying how it's applied: once per row
```

To see what was stored, and why:

```python
w["f"].expression.written    # what you wrote
w["f"].expression.text       # the canonical form: what's stored and run
w["f"].expression.said       # how what you wrote became the canonical form
```

To see what a step would make **without** adding it:

```python
w.check(to_f(temp=wf["p"]["temp"]))
```

If an expression could mean two things, Simple Steps doesn't guess. The step
is marked **invalid**, and it says both meanings and the simplest fix (§7).

---

## 5. The sheet: what you see

Printing a step shows its sheet. `w["f"].data.sheet` is the same sheet as a
pandas DataFrame.

**What a cell can show, and what a step can be:**

| A cell shows | Means |
|---|---|
| a value | the value, from your function |
| `Ref(image, 6.2 MB)` | a value too big to show: open it (§10) |
| `· pending` | a value will be here when the step runs |
| `~ maybe` | this row may not exist (a filter decides) |
| `✗ why` | the function failed for this cell |
| `· blocked` | a cell this one needs failed |
| `?` | not known yet, and why |
| `None` | your function returned `None` |
| (blank) | a gap: no value at all |

| A step is | Means |
|---|---|
| `staged` | written, not run yet |
| `completed` | ran; every cell has a value |
| `failed` | ran; some cells failed (the status says how many, and why) |
| `stale` | something it reads has changed since it ran, and why; its last values stay visible |
| `invalid` | it can't run; the status says what to fix |

**Before a step runs, the sheet shows only what's known.** A function applied
to each row of 3 rows shows 3 rows of `· pending`. A filter shows a `?` row
for each row it might keep, with the row it would come from (`? ← p[1]`). A
function returning a dict to spread into columns shows one `?` column: "the
keys of the dict `record` returns". Type hints on your function, or
`mod.output.expect(columns=[…])`, let more be known before it runs.

---

## 6. Referring to cells

```python
wf["p"]["temp"]                 # a column
wf["p"][0]                      # a row
wf["p"][0:10]["temp"]           # rows 0–9 of a column
wf["p"][0]["temp"]              # one cell
wf["p"][["temp", "city"]]       # several columns
wf["p"][cols["temp"] > 20]      # the rows where temp is over 20
```

Rows come first, then columns. The same selections work on your workflow to
look at cells: `w["p"][0:10]["temp"].data.sheet`.

A selection on its own makes a step that shows those cells and stays up to
date with them:

```python
w["hot"] = wf["p"][cols["temp"] > 30]
```

---

## 7. How a function gets its cells

Write your functions for plain values. Simple Steps feeds them the way Excel
fills a formula down.

**The three common cases:**

```python
@simple_step_tool
def to_f(temp: float) -> float: ...          # takes one value
w["f"] = to_f(temp=wf["p"]["temp"])          # → called once per row, with that row's temp

@simple_step_tool
def total(xs: list[float]) -> float: ...     # takes a list
w["t"] = total(xs=wf["p"]["temp"])           # → called once, with the whole column

@simple_step_tool
def describe(df: pd.DataFrame) -> pd.DataFrame: ...   # takes a DataFrame
w["d"] = describe(df=wf["p"])                # → called once, with the whole table
```

**All the cases:**

| You give | The parameter takes | It's called | It gets |
|---|---|---|---|
| a column | one value (`float`, `str`, …) | once per row | that row's cell |
| a column | a list, tuple, set, array or Series | once | the whole column |
| a row | a `dict` | once | the row as `{column: value}`, gaps left out |
| a table | one value per parameter | once per row | each parameter the column of its name |
| a table | a `DataFrame` | once | the whole table |
| one cell | one value | once | its value |
| a number or text | anything | — | as written |

**What a function returns:** called once per row, each result goes beside its
row, in a column named after the step. Called once, the result is one cell. A
DataFrame returned by a single call becomes the step's whole sheet.

A list or dict that a function returns stays **in one cell**. To spread it,
say so:

```python
w["words"] = split_words[mod.expand()](text=wf["notes"]["text"])                # one row per item
w["parts"] = parse[mod.output.unnest(into="columns")](text=wf["notes"]["text"]) # one column per key
```

**Reducing many cells to one:**

```python
w["total"]   = total(xs=wf["p"]["temp"])                          # one cell: the whole column
w["by_city"] = total[mod.collapse(by="city")](wf["p"]["temp"])     # one row per city
w["share"]   = total[mod.transform(by="city")](wf["p"]["temp"])    # each row, its city's total
w["rolling"] = mean[mod.rolling(n=3)](wf["p"]["temp"])             # each row, its last 3
```

**When it's ambiguous**, the step tells you both meanings and the lightest way
to choose, in this order:

1. pick fewer cells: a column, not the whole table;
2. name the parameter: `f(a=wf["p"]["x"])`;
3. say how the cells should arrive: `wf["p"]["temp"].tolist()` for the whole column;
4. give the function's parameter a type: `def f(xs: list[float])`;
5. say how the function is applied: `mod.map()` (each row), `mod.collapse()` (all at once).

---

## 8. Running

```python
w["f"].run()                                  # runs what f reads first, then f
w.run()                                       # runs every step that's out of date
w["f"][0:5].run()                             # only rows 0–4: try a slow function on a few rows first
w["f"].data.where(state="failed").run()       # run again only the cells that failed
w["f"].refresh()                              # call the function again though nothing changed
w["f"].clear()                                # drop what it made; back to its staged sheet
```

A step that already ran with the same expression and the same inputs isn't run
again: its earlier result is shown. Use `refresh()` when your function reads
something outside the workflow that may have changed, such as a database or a
web page.

---

## 9. Understanding a cell

**One cell:**

```python
c = w["f"].data.cell(1, "f")
c.value            # its value
c.state, c.why     # "failed", "ValueError: too hot"
c.call             # the call that made it: what it read, the function, how it went
c.came_from        # the cells it was made from: p's row 1, temp
c.used_by          # the cells later steps made from it
```

`came_from` and `used_by` give back cells you can keep following, step by step.

**Many cells:** the **ledger** keeps everything about a step's data as tables
you can query like any DataFrame:

```python
led = w["f"].data.ledger
led.calls           # each call: what it read, how it went, why, attempts, time
led.columns         # each column: its type, how sure, why if unknown, where it comes from
led.runs            # each run, and the staged plan: current or stale, and why
led.history         # every change and run: what was written, who, when

led.calls.query("outcome == 'failed'").groupby("why").size()    # failures, by reason
w["f"].data[0:10].ledger.calls                                  # just the calls for rows 0–9
```

---

## 10. Cells that hold anything

A cell can hold an image, a video, a long text or a whole table. Big values
show on the sheet as a reference with a preview; open one to get it:

```python
w["frames"].data.cell(3, "frame").open()     # the image; a table opens as its own sheet
```

You never manage memory. Values load when you look and are put aside when
memory is needed, and a large table doesn't load until you look at part of it:
`w["big"][0:100].data.sheet` loads 100 rows.

---

## 11. Changing things, and undoing

```python
w["f"] = to_f(temp=wf["p"]["temp_c"])     # change a step: its sheet shows what it will now make
w["p"] = new_readings                     # change data: every step that reads it is now stale
w.edit("p", lambda t: t.set_value(1, "temp", 31.0))     # change one cell of a data step

w["f"].undo()      # undo the last change to f's sheet: an expression, data, a run, a clear
w["f"].redo()
w.undo()           # undo the last change to the workflow: adding, removing, renaming, moving a step

w.rename("f", "fahrenheit")       # renames the step and its column; keeps everything it made
w.move("f", 0)
w.remove("f")                     # refused while another step reads it
w.section("convert", first="p", last="f")
```

Undoing a change that a step had already run with brings back what it made
straight away, without running again. Every change is recorded, with who made
it and when, and undoing is recorded too.

---

## 12. Before and after

```python
before = w["f"].data.pinned()       # this result, kept as it is, whatever happens next
w["p"] = new_readings
w["f"].run()
w["f"].data.compare(before)         # the cells whose value or state changed
w.at(12)["f"].data.sheet            # f as it was at the workflow's version 12
```

---

## 13. Saving

```python
k.save("study")
k = Kernel.load("study", catalog)
```

A saved session keeps the workflow, its history, and any data that can't be
made again. Results that can be made again are made again when you run.

---

## How do I…?

| To | Write |
|---|---|
| start | `k = Kernel(Catalog(tools=[…])); w = k.workflow` |
| load a file as a step | `w["p"] = load_table("readings.csv")` |
| use a DataFrame I have | `w["p"] = df` |
| apply a function to every row | `w["f"] = fn(x=wf["p"]["col"])` |
| apply a function to a whole column at once | give it a `list[...]` parameter, or `fn(xs=wf["p"]["col"].tolist())` |
| apply a function to the whole table | give it a `pd.DataFrame` parameter |
| keep only some rows | `w["k"] = wf["p"][cols["x"] > 3]`, or `test[mod.filter()](x=wf["p"]["x"])` |
| sum by group | `w["s"] = total[mod.collapse(by="city")](wf["p"]["x"])` |
| see what a step will make, without adding it | `w.check(fn(x=wf["p"]["col"]))` |
| see what a step makes | `w["f"]`, or `w["f"].data.sheet` |
| run a step | `w["f"].run()` |
| run everything out of date | `w.run()` |
| try a slow function on a few rows | `w["f"][0:5].run()` |
| run again only what failed | `w["f"].data.where(state="failed").run()` |
| see why a step failed | `w["f"].status.why` |
| see why one cell failed | `w["f"].data.cell(1, "f").why` |
| see where a cell came from | `w["f"].data.cell(1, "f").came_from` |
| see the canonical form | `w["f"].expression.text` |
| get the values as a DataFrame | `w["f"].data.sheet` |
| undo | `w["f"].undo()` for a step, `w.undo()` for the workflow |
| compare before and after | `before = w["f"].data.pinned()` … `w["f"].data.compare(before)` |

---

## The words

| Word | Means |
|---|---|
| **workflow** | the steps, in order |
| **step** | a name, an expression, and the sheet it makes |
| **expression** | a function, how it's applied, and the cells it reads |
| **canonical form** | the one exact version of an expression that's stored and run |
| **reference** | which cells of an earlier step: `wf["p"][rows][columns]` |
| **sheet** | what you see of a step: its cells, under a header of names and types |
| **cell** | one place in a sheet: a value, a reference to one, or a marker |
| **status** | how a step is: staged, completed, failed, stale or invalid |
| **ledger** | everything about a step's data: how each cell was made, where it came from, every run and change |
| **kernel** | what runs a workflow |
| **`wf`** | in an expression, "the workflow this step is in" |
