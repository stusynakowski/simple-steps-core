# The rules of the grid

> How data moves from grid to grid, how its units change on the way, and
> how a tool's parameters decide what it is given. If you know these, you
> know what core will do. Written 2026-12-01 for the new core
> (`simple_steps_core.lang` / `.engine`); every example was run. A rule
> marked **(not yet: Xn)** is decided but core doesn't follow it yet; the
> fix is tracked in [cleanup.md](cleanup.md). The old engine's rules (1.x)
> are in [../rules.md](../rules.md).

Every example reads this table, `p`:

```
     x  k
0  1.0  a
1  2.0  b
2  3.0  a
```

## 1. The units

**1. Everything is a grid.** Rows are samples; columns are variables. Every
grid is built from five units:

| Unit | Is | Picked as |
|---|---|---|
| **cell** | one value: any Python value, a number, a string, a list, a dict, a DataFrame | `wf["p"][0]["x"]` |
| **column** | one variable, every row | `wf["p"]["x"]` |
| **block** | several columns, every row | `wf["p"][["x", "k"]]` |
| **row** | one sample, every column | `wf["p"][0]` |
| **table** | all of it | `wf["p"]` |

Rows can be narrowed in any pick: `wf["p"][0:2]["x"]` (rows first, then
columns). A list in a cell is **one cell**. It becomes rows only when you
say so (rule 12).

**2. Rows keep who they are.** Core gives every row and column an id you
never type. A pick holds the rows it was written on, so a sort upstream
leaves `wf["p"][0:2]` on the same two rows. Every output cell remembers the
input cells it came from (its lineage), which is how core knows two tables'
rows belong together.

## 2. A step: one tool dragged over a grid

**3. A step answers four questions,** like a spreadsheet formula filled
down a sheet:

| Question | Answered by | Written in |
|---|---|---|
| which cells? | the **pick** | the arguments: `x=wf["p"]["x"]` |
| how many calls? | a **calls** modifier | `mod.calls.…` |
| what does each argument get? | **input** modifiers | `mod.input.…` |
| where does the output go? | **output** modifiers | `mod.output.…` |

Its stored form says all four, always in this order:
`tool[input…, calls, run…, output…](parameter=source, …)`. Anything shorter
is a shorthand that opens into this form, and opening it shows every choice
(rule 15).

## 3. How many calls

**4. The calls go over rows. Columns go to parameters.**

| Calls modifier | Calls | Grid it goes over |
|---|---|---|
| `once()` | 1 | none |
| `each_row()` | one per row | the rows of the arguments that change per row |
| `each_group(by=wf["p"]["k"])` | one per group: here 2 (`a`, `b`) | the key's groups |
| `each_combination(of=[…])` | one per combination of the values given | the settings |
| `each_column()` | one per column of the block: here 2 for `[["x", "y"]]` | the block's columns |

**5. Every argument that changes per row must have the same rows.** Core
can only call row by row if each row of the calls has exactly one row in
each argument. That holds when the arguments come from the same step, from
a step made row by row from it, or from a filter of it. A fixed cell,
`wf["q"][0]["y"]`, is the same for every row. Anything else is refused
(R17): join first, or look it up.

## 4. What each argument gets: converting units on the way in

**6. One cell per argument per call.** With no input modifier, each call
gets **its row's cell**, as it is: a number stays a number, and a list in
the cell arrives as that list.

| Written | Calls | `x` receives |
|---|---|---|
| `f[mod.calls.each_row(), …](x=wf["p"]["x"])` | 3 | `1.0`, then `2.0`, then `3.0` |
| a column of lists, `each_row` | 3 | `[1, 2]`, then `[3]`, then `[]` |
| a fixed cell, `x=wf["p"][0]["x"]`, `each_row` | 1 | `1.0` (with nothing else varying per row, there is one row) |

**7. Many cells become one only by a written `nest`.** `nest` is the unit
conversion on the way in: many cells → one value. Its **scope** says which
cells, and its **form** says what kind of value they become.

| `mod.input.nest("x", over=…)` | With | `x` receives, per call |
|---|---|---|
| `"all"` | `once()` | `[1.0, 2.0, 3.0]` |
| `"all"` | `each_row()` | `[1.0, 2.0, 3.0]` in every row (a whole-column value beside each row) |
| `"group"` | `each_group(by=…k)` | `[1.0, 3.0]` (group `a`), `[2.0]` (group `b`) |
| `group(by=wf["p"]["k"])` | `each_row()` | its row's group: `[1.0, 3.0]`, `[2.0]`, `[1.0, 3.0]` |
| `window(1)` | `each_row()` | the row and the one before: `[1.0]`, `[1.0, 2.0]`, `[2.0, 3.0]` |
| `window()` | `each_row()` | every row so far: `[1.0]`, `[1.0, 2.0]`, `[1.0, 2.0, 3.0]` |

| `form=` | Many cells become |
|---|---|
| `"list"` (the default) | a Python list |
| `"table"` | a pandas DataFrame of the picked columns: `nest("df", over="all", form="table")` on `wf["p"]` gives a 3×2 frame |
| `"array"` | a numpy array: `array([1., 2., 3.])` |
| `"dict"` | a dict (not yet: a later piece, refused today, RP0) |

**8. `convert` is the one change of value, and it is written.**
`mod.input.convert("x", to=int)` gives `1`, `2`, `3`. Nothing else changes a
value on the way in.

**9. What's refused on the way in, and the fix it names:**

| Written | Refused | Because | Fix |
|---|---|---|---|
| a column to one call, no nest: `once()` with `x=wf["p"]["x"]` | R15 | three cells and one call: which? | `nest("x", over="all")` |
| a block or table to a one-value parameter, `each_row` | RP1 | several cells per row for one value | pick the column, or `nest(form="table")` |
| `"group"` under `each_row` | named | which group? | `group(by=…)` |
| one fixed cell to one call: `once()` with `x=wf["p"][0]["x"]` | R15 today | **(not yet: X4)**: one cell is one value; it will be allowed | |

## 5. Where the output goes: converting units on the way out

**10. One call gives one value; `place` says where it goes.**

| `mod.output.place(…)` | Output | Its rows |
|---|---|---|
| `"row"` | each value in its call's row | **the input's rows** (3), still `p`'s |
| `"new_row"` | one new row per call | new rows (3 for 3 calls, one per group with `each_group`) |
| `"group_rows"` | each group's value on every row of the group: `4.0, 2.0, 4.0` | 3 |

`mod.output.keep_input()` keeps the input's columns beside the output:
`x, k, s`.

**11. A value that holds many things stays one cell** unless you unnest
it. A list, a dict or a DataFrame returned per row lands as **one cell**:
`[2.0, 2.0]`, `{"lo": 1.0, "hi": 3.0}`, a 2×1 DataFrame. Unnesting a DataFrame
into rows passes it through as one item, with a warning (R22).

**12. `unnest` is the unit conversion on the way out:** one value →
many cells.

| `mod.output.unnest(into=…)` | Returned | Becomes |
|---|---|---|
| `"rows"` | a list per row | one row per item: `[1.0], [2.0, 2.0], [3.0, 3.0, 3.0]` → 6 rows. An empty list keeps its row, with the cell absent |
| `"columns"` | a dict per row | one column per key: `lo`, `hi` |
| `"table"` | a DataFrame, from **one** call | the step's table (refused for one call per row, UT1: several tables can't all be the step's table) |

**13. A `bool` keeps or drops its row only when you say so.** `keep_if()`
keeps the rows where the tool says `True` (2 rows here). With
`place("row")` the bools are a column: `False, True, True`.

## 6. Grid to grid: the shape of the output, known before running

**14. Core knows the output's shape before it runs.** Its plan says the
columns, their types, how sure it is (declared by the tool, or observed in
the data) and the row bounds:

| Step | Rows before running | Its rows are `p`'s? |
|---|---|---|
| `each_row`, `place("row")` | exactly 3 | yes: later steps can read it row by row with `p` |
| `each_row`, `place("new_row")` | exactly 3 | no: new rows |
| `unnest(into="rows")` | 3 or more | no |
| `keep_if()` | 0 to 3 | no, but each comes from one row of `p` (a filter's rows can read `p`) |
| `each_group`, `place("new_row")` | 1 to 3 | no: one per group |
| `each_group`, `place("group_rows")` | exactly 3 | yes: a later step can read it row by row with `p` |
| `once()` | exactly 1 | no |
| `once()`, `unnest(into="table")` | unknown until it runs | no |

The output column is named after the step (`w["s"]` makes column `s`),
unless `rename`, `unnest(into="columns")` or a returned table names them.

## 7. The tool's signature decides the defaults

**15. A shorthand may leave out what has only one reading, and core writes
it in** (D38). It is decided from what's written, the tool's declared types
and each pick's shape, never from the data's values. Every choice is said,
and the stored form shows it. When two readings fit, it's refused, naming
both (Q1).

**16. The parameter's type and the pick's shape give the one reading:**

| Pick | Parameter typed | The only reading | Stored as |
|---|---|---|---|
| a cell | one value (`float`, `str`, …) | one call with it | `once()` (**not yet: X4**) |
| a column | one value | each row gets its cell | `each_row()`, `place("row")` |
| a column | `list[…]` | one call with the whole column (H6) | `nest(over="all")`, `once()` (**not yet: X3**; today one call per row) |
| a table | `DataFrame` | one call with the table | `nest(over="all", form="table")`, `once()` (**not yet: X2** when given by keyword) |
| a table or block | several one-value parameters | each row; each parameter its column of the same name | `each_row()`, bound by name |
| anything | no type, or `Any` | **refused**, naming the readings | |

**17. The return type gives the landing:**

| Returns | Lands |
|---|---|
| one value | its row (`place("row")`), or one row for one call |
| `bool` | a column of bools; `filter` keeps rows only when written |
| `DataFrame`, from one call | the step's table (`unnest(into="table")`) |
| `list[…]` per row | **open (Q2)**: a list in each cell, or each item its own row. Until decided, `auto` gives rows and a plain call is refused, naming both |
| `dict` per row | a dict in each cell; `unnest(into="columns")` when written |

**18. A plain call with only values runs the function. A plain call
reading the workflow is a step.** `to_f(3)` gives `37.4`.
`to_f(temp=wf["p"]["x"])` is the step `to_f[mod.calls.each_row(),
mod.output.place("row")](temp=wf["p"]["x"])` (**not yet: X1**; today it's
refused as text and runs on the pick in Python).

**19. Parameters bind by keyword, by position (Python's order), or by name**
when you give a whole table: a column named like a required parameter binds
to it. A column named like a parameter that has a default is refused,
naming both, since either could be meant. No column is ever chosen by its
type.

## 8. The shorthands, opened

| Written | Opens into |
|---|---|
| `mod.map()` | `each_row()`, `place("row")` |
| `mod.filter()` | `each_row()`, `keep_if()` |
| `mod.expand()` | `each_row()`, `unnest(into="rows")`, `keep_input()` |
| `mod.assign()` | `each_row()`, `place("row")`, `keep_input()` |
| `mod.collapse()` | `nest(over="all")`, `once()` |
| `mod.collapse(by="k")` | `nest(over="group")`, `each_group(by=wf["p"]["k"])`, `place("new_row")` |
| `mod.transform(by="k")` | `nest(over=group(by=…k))`, `each_row()`, `place("row")` |
| `mod.rolling(n=2)` | `nest(over=window(1))`, `each_row()`, `place("row")`: the tool must take a list (**not yet: X5**, a one-value tool fails in every cell instead of being refused) |
| `mod.expanding()` | `nest(over=window())`, `each_row()`, `place("row")` |
| `mod.pipe()` | `nest(over="all", form="table")`, `once()`, `unnest(into="table")` |
| `mod.source()` | `once()`, `unnest(into="table")` |
| `mod.auto()` | one of the above, chosen by rules 16–17, and said |
| `mod.retry(times=3)`, `mod.timeout(seconds=…)`, `mod.try_except(default=…)` | `run.on_failure(…)`, `run.time_limit(…)`, per call |
| `mod.name(to="w2")` | `output.rename("w2")` |
| `.sum()`, `.mean()`, … on a pick given as an argument | a step of its own before this one, `<step>__<parameter>`, read as one fixed cell |

## 9. Cells and steps: what state they're in

**20. Every cell has a state:** known; absent (a gap: no value, never
shown as one); failed (its call raised: the error is its reason); blocked
(an input cell failed); pending; maybe; invalid. A step's state is read
off its cells and its inputs, never kept on the side: staged (not run),
completed, failed (some cells failed or are blocked, said as "2 of 3 cells
failed: …"), stale (something it read changed, and why), invalid (refused,
and why). Each cell's state is in the step's state table, `w["s"].states`
(decided; **not yet: X10**).
