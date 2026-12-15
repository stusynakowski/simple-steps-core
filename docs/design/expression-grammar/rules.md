# The rules of the grid

> How data moves from grid to grid, how its units change on the way, and
> how a tool's parameters decide what it is given. If you know these, you
> know what core will do. Written 2026-12-01 for the new core
> (`simple_steps_core.lang` / `.engine`); every example was run. A rule
> marked **(not yet: Xn)** is decided but core doesn't follow it yet; the
> fix is tracked in [cleanup.md](cleanup.md) and [plan.md](plan.md). The model and its
> words are [step.md](step.md). The old engine's rules (1.x)
> are in [../rules.md](../../old/1.x/rules.md).

## 0. The conventions: how a tool meets a grid (D41)

*Owner, 2026-12-01: "these are the rules I want set in stone, with very clear
conventions… the idea is to ensure it feels like Excel when you pass a
grid."* This section decides; the rules after it are detail. The model's
words are [step.md](step.md) §2.

**The principle.** Write tools for plain values. Core feeds them as Excel
fills a formula down: row by row, matching columns to parameter names, unless
you name the cells yourself. A tool that takes a whole row gets a **dict**, a
whole column a **list** (or the collection it names), a whole table a
**DataFrame**. What comes back lands in **one cell** unless you say to spread
it. Every choice is written into the stored form (the canonical form, always
fully explicit: D42); when two readings fit, it's refused, naming both.

**The flow,** for a tool and what you gave it:

1. **Did you write how it's called** (`map`, `collapse`, `transform`, `rolling`, `pipe`, `filter`, `expand`, …)? Then your choice wins, with its own rules.
2. **Otherwise, for each argument:** a literal is a setting, as is. A reference: look up its shape and its parameter's type in table A.
3. **Exactly one reading** for every argument? If not: refused, naming each reading and the lightest fix (§0.E).
4. **Arguments that change per row share the same rows** (the same step, made row by row from it, or a filter of it; a fixed cell is fine)? If not: refused: join first, or a lookup.
5. **How many calls:** any argument per row → one call per row (fill down), each output beside its row; else one call (`=SUM(range)`), its output one cell.
6. **A list or dict returned stays one cell**, unless you wrote to spread it (table C).
7. **Stored canonical, every choice said.**

### A. What the tool receives (step 2)

| You picked ↓ / it takes → | one value (`float`, `str`, …) | a collection (table B) | a dict | a DataFrame | no type, `Any` |
|---|---|---|---|---|---|
| **a cell** `wf["p"][1]["temp"]` | the value, the same in every call (`=B2`) | refused (or its value, if the cell holds a collection) | refused (or its value, if the cell holds a dict) | refused | the value |
| **a column** `wf["p"]["temp"]` | one call per row, its cell (`=f(B2)` filled down) | one call, the column as that collection (`=SUM(B:B)`) | refused (or each cell, if its cells hold dicts) | one call, a one-column DataFrame | refused: per row, or the whole column? |
| **a row** `wf["p"][1]` | its cells to parameters by name (`=f(A2, B2)`) | refused | the row as a dict, column → value; gaps left out | a one-row DataFrame | refused: its cells, or a dict? |
| **a table, or several columns** `wf["p"]` | one call per row, columns to parameters by name (a Table's `[@temp]`) | refused: which column? | one call per row, each row as a dict | one call, the table | refused: per row, or the whole table? |

**The cells' type, when known, is checked:** a collection parameter given a
column whose cells are already collections gets one cell per call; float
cells into a `str` parameter, or strings into `Iterable[float]`, are refused,
naming `mod.input.convert` or another column. When the input hasn't run, the
check waits and says so.

**Positions** fill parameters in order, as in Python; a table given by
position fills the remaining parameters by column name; too many positions
are refused (R8). The stored form always writes keywords.

### B. Collections: a parameter that aggregates

A parameter typed as a collection of values receives many cells in one call:

| Typed | Receives |
|---|---|
| `list[T]` | a list |
| `tuple[T, ...]` | a tuple |
| `set[T]`, `frozenset[T]` | a set |
| `Sequence[T]`, `Collection[T]`, `Iterable[T]` | a list |
| `np.ndarray` | an array |
| `pd.Series` | a Series |
| `Iterator[T]`, a generator | one pass over the cells: for big data (phase 7) |

Iterable but **not** collections here: `str` and `bytes` (one value), `dict`
and `Mapping` (a row), `pd.DataFrame` (a table).

### C. Where what a function returns lands (steps 5–6)

| Returned | One call per row | One call | To spread it, write |
|---|---|---|---|
| a value | beside its row, a column named after the step | one cell | — |
| a bool | a column of True/False | one cell | `mod.filter()`: keep the rows where True |
| a list | one cell per row, holding the list | one cell | `mod.expand()`: one row per item |
| a dict | one cell per row, holding the dict | one cell | `unnest(into="columns")`: one column per key |
| a DataFrame | one cell per row, holding it | **the step's table** (as Excel spills an array) | — |

### D. Reducing many cells into a cell

A reducer is a plain function from a collection to one value; the scope
decides which cells each call gets:

| Scope | Written | Lands | Excel / SQL |
|---|---|---|---|
| the whole column | `total(xs=wf["p"]["temp"])` | one cell | `=SUM(B:B)` · `SUM(temp)` |
| per group | `total[mod.collapse(by="city")](…)` | one row per group | a pivot · `GROUP BY` |
| beside each row | `total[mod.transform(by="city")](…)` | each row its group's value | `=SUMIF(…)` · `OVER (PARTITION BY …)` |
| a window | `mod.rolling(n=3)`, `mod.expanding()` | each row its window's value | `=SUM(B1:B3)` filled down |
| across a row | `rowsum[mod.map()](row=wf["p"][["a", "b"]])`, `row: dict` | each row one cell | `=SUM(A2:D2)` |
| inside another step | `by=wf["p"]["temp"].sum()` | its own step, read as one cell | `=B2/SUM(B:B)` |
| a fold, step by step | `add(acc, x)` | one cell, built chunk by chunk | `functools.reduce` (with streaming, phase 7) |

### E. Saying it lightly, when it's ambiguous

Lightest first; a refusal lists them in this order:

| # | Change | Example |
|---|---|---|
| 1 | pick less: a column, not the table | `total(xs=wf["p"]["temp"])` |
| 2 | name the parameter | `f2(a=wf["p"]["x"], b=wf["p"]["y"])` |
| 3 | say on the reference how it arrives | `.tolist()` (built), `.tolist(by=…)`, `.tolist(window=…)`; `.to_dict()`, `.to_frame()`, `.each()` (O4, target) |
| 4 | type the tool's parameter | `def look(xs: list[float])` |
| 5 | write how it's called | `look[mod.collapse()](…)` |
| 6 | write the canonical form | `look[mod.input.nest("xs", over="all"), mod.calls.once()](…)` |

**Built and target:** the written verb (1), binding by name and position,
the refusals for unrelated rows and defaults, collapse, transform, windows
and the computed methods are built. The plain call (X1), a DataFrame by
keyword (X2), collections as one call (X3), a fixed cell called once (X4),
the window check (X5), the row as a dict, a list returned per row staying one
cell (X8), refusing no type, and the element-type check are target:
[plan.md](plan.md) piece 3.

### F. Proposed: cell processing

A proposal (2026-12-01: element-wise by type, "if it works, it works",
everything you pick is passed, named or just values, Excel's strategy) is in
[../system/cell-processing.md](../system/cell-processing.md). Until the owner
confirms it, A–E above stand.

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
| **several columns** | several columns, every row | `wf["p"][["x", "k"]]` |
| **row** | one sample, every column | `wf["p"][0]` |
| **table** | all of it | `wf["p"]` |

Rows can be narrowed in any pick: `wf["p"][0:2]["x"]` (rows first, then
columns). A list in a cell is **one cell**. It becomes rows only when you
say so (rule 12).

**2. Rows keep who they are.** Core gives every row and column an id you
never type. Today a reference to one row or a list of rows (`wf["p"][1]`,
`wf["p"][[0, 2]]`) holds those rows by id and follows them when rows move,
its text rewritten; a range, a negative number or a condition (`wf["p"][0:2]`,
`[-1]`, `cols["x"] > 3`) means whatever is at those positions, or passes the
test, in the current data (decisions.md W2). Whether every reference should
mean whatever is there now is open: [step.md](step.md) §12, O1. Every output cell remembers the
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
| where does what it returns go? | **output** modifiers | `mod.output.…` |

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
| `each_column()` | one per column picked: here 2 for `[["x", "y"]]` | the columns picked |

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
| several columns, or a table, to a one-value parameter, `each_row` | RP1 | several cells per row for one value | pick the column, or `nest(form="table")` |
| `"group"` under `each_row` | named | which group? | `group(by=…)` |
| one fixed cell to one call: `once()` with `x=wf["p"][0]["x"]` | R15 today | **(not yet: X4)**: one cell is one value; it will be allowed | |

## 5. Where what it returns goes: converting units on the way out

**10. One call gives one value; `place` says where it goes.**

| `mod.output.place(…)` | Output | Its rows |
|---|---|---|
| `"row"` | each value in its call's row | **the input's rows** (3), still `p`'s |
| `"new_row"` | one new row per call | new rows (3 for 3 calls, one per group with `each_group`) |
| `"group_rows"` | each group's value on every row of the group: `4.0, 2.0, 4.0` | 3 |

`mod.output.keep_input()` keeps the input's columns beside what it returns:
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

## 6. Grid to grid: the shape of a step's sheet, known before running

**14. Core knows the shape of what a step makes before it runs.** Its plan says the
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

**16. The parameter's type and the reference's shape give the one reading:**
§0's table A, and its collections, table B.

**17. The return type gives the landing:** §0's table C. A list returned
per row stays one cell (D41; **not yet: X8**, `auto` expands it into rows today).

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
(an input cell failed); pending; maybe; invalid. A step's status is read
off its cells and its inputs, never kept on the side: staged (not run),
completed, failed (some cells failed or are blocked, said as "2 of 3 cells
failed: …"), stale (something it read changed, and why), invalid (refused,
and why). The step's is its **status** (`w["s"].data.ledger.status`); each
cell's is kept in its **ledger** (`w["s"].data.ledger.state`), shown on the **sheet**
([step.md](step.md) §5; today `w["s"].status` and `w["s"].data.ledger.cells`).
