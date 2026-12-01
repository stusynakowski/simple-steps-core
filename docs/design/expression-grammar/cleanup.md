# Cleanup: the contradictions, found by running

*Owner, 2026-12-01: "we need to seriously cleanup everything we have been
working so hard on. start to hash out the contradictions such that the
expressions and state management are idiot proof", and "i need the state
table".*

The rules these fixes bring core in line with are [rules.md](rules.md). Every item here was found by running the core, not by reading it. Each has a
probe in [`scripts/contradictions.py`](../../../scripts/contradictions.py)
that prints **OPEN** while core still contradicts itself and **DONE** once
it doesn't. Fixes land one piece at a time, each confirmed first
(CLAUDE.md). The questions in §5 come before the pieces they block.

**Idiot proof** here means three things:

1. **One meaning.** Whatever way a step is written, it maps to one canonical
   form, and you can see why (D38).
2. **Refused early.** A step that can't work is refused when written, naming
   the fix. It doesn't pass the plan and then fail in every cell.
3. **The state never lies.** What a step says it is matches what its cells
   are, and stays true until something changes.


## Open now

X1–X8 (the grid conventions: plan piece 3), X11, X15, X16 (data: piece 6),
X26–X30 (unknowns and the canonical form: pieces 2, 7), and O7 (refused one
way: piece 9). Everything else below is closed; `scripts/contradictions.py`
prints each one's state.
## 1. What already holds: the mapping is deterministic

27 shorthand cases, each written four ways: in Python, in Python again, as
text (what the UI sends), and its canonical text read back. **All 27 gave
the same canonical text all four ways.** The cases were by-name binding, every
`auto` choice, filter, expand, pipe, source, collapse with and without `by`,
transform, rolling, a method as an argument, wrappers, a row range, a fixed
cell, join, pivot, melt and plain calls. The script is the start of the D38
test (piece 1, §6).

What failed in those cases is not determinism. It's the items below.

## 2. The state table (owner: "i need the state table")

What exists today, in each saved table's `meta.json`: row and column ids, a
**sparse** state for each cell that isn't plainly known (failed, blocked, …,
with a reason and the cells it came from), and lineage. The step's staged
plan (columns, types, how sure each is, row bounds, whose rows) is worked out
on demand and never saved. The resolver's "said" survives only in the log.

**Proposed:** one table per step, the same grid as its output, that says
for each cell:

| row id | column | value | state | why | from |
|---|---|---|---|---|---|
| 0 | f | 50.0 | known | | p[0].temp |
| 1 | f | — | blocked | input 'p' failed | p[1].temp |

- **Before a run**, when the rows are known in advance (a step that keeps its
  input's rows, such as `map`), every cell is there, `staged`, with where it
  will come from. When they aren't (filter, expand, collapse), the table is the
  plan: one row per column, with its type, how sure it is and the row bounds.
- **The step's state is read off this table,** never kept beside it. That's
  what fixes X10.
- **Each run's record keeps the plan it was made under,** so "planned vs
  got" can be shown and an old result can explain itself. The current
  plan is still worked out live, so it can't drift.
- It's a **view**, made from what's already kept (states, lineage, the plan).
  It isn't a second copy of the data that could disagree with the first.

Superseded by the step's data (D43, [step.md](step.md) §4–§5): the status is
`w["f"].data.ledger.status`; each cell's state `w["f"].data.ledger.state`; the
values, and what you see, `w["f"].data.sheet`.

## 3. Expressions

| # | Contradiction (probe output) | Proposed |
|---|---|---|
| X1 | **A plain call with a pick runs the function on the `Pick` object.** `to_f(temp=wf["p"]["temp"])` raises "unsupported operand type(s) for *: 'Pick' and 'int'"; a tool that doesn't do arithmetic returns garbage silently. As text it's refused. | D38: a call with any `wf[…]`/`res[…]` argument is a step, opened by the type-and-shape table below; a call with only values runs (D1). |
| X2 | **`auto` ignores a `DataFrame` parameter given by keyword.** `describe[mod.auto()](df=wf["p"])` is refused (RP1); with a one-column table it chose `map` and every cell failed. | `auto` uses the same table, however the argument is bound. |
| X3 | **`auto` with a `list` parameter on a column calls once per row,** each call getting the whole column: `mean` gives `[20.0, 20.0]`. It also contradicts grammar.md H6 ("a list parameter given single values implies a collapse"). | One call with the whole column: `[20.0]`. |
| X4 | **One fixed cell, called once, is refused** (R15: "a cell per row, and there is one call in all"). | Allowed: one cell is one value. |
| X5 | **A window passes the plan and then every cell fails.** `scale[mod.rolling(n=2)](…)` gives `x: float` a list. | The plan checks what each call will be given against the parameter's type: refused when written, "x takes a float; rolling(2) gives it a list of 2". |
| X6 | **A canonical expression with no modifiers prints as `show(x=…)`,** which the reader refuses: its text doesn't read back. | Print every expression with brackets, `show[()](…)`, so it reads back and is then refused for the right reason (RF1). |
| X7 | **`load_table(data={…})` is accepted, then fails when run** ("the JSON object must be str"). | Refused when written, naming the fix: JSON text, or assign the DataFrame. |
| X8 | **A tool returning a list, called on a column:** `auto` chooses `expand` (each item its own row), while `map` keeps the list in the cell. | Q2. |
| X18 | **A DataFrame (or array) in a tuple crashes the run.** A tool returning a DataFrame per row with `place("row")` or `unnest(into="rows")`, or once with no unnest, raises "The truth value of a DataFrame is ambiguous" inside the engine (`run.py` `_is_kept` compares the first item to a string). Not a failed cell, a crash. Found 2026-12-01 writing [rules.md](rules.md). | A DataFrame lands as one cell, like any value (rules.md rule 11). |

The type-and-shape table (D38, X1–X4): accepted only when exactly one reading
fits.

| Pick | Parameter type | The only reading | Stored as |
|---|---|---|---|
| one cell, `wf["p"][0]["t"]` | one value | one call with it | `calls.once()` |
| a column, `wf["p"]["t"]` | one value | each row | `each_row`, `place("row")` |
| a column | `list[…]` | one call, the whole column | `nest(all)`, `once()` |
| the table, `wf["p"]` | `DataFrame` | one call, the table | `nest(all, form="table")`, `once()` (+ `unnest(into="table")` when it returns one) |
| the table | several single values | each row, by name | `each_row` (R2) |
| any | none, or `Any` | **refused**, naming the readings that fit (Q1, decided) | |

## 4. State

| # | Contradiction (probe output) | Proposed |
|---|---|---|
| X9 | **A refusal found by running is forgotten.** A join with a repeated key: `run` says invalid (JN9); asked again, the step says `staged` with no problem, and nothing is kept. | The refusal is the result for that run key: kept, so the step stays invalid, its problem said, until something it depends on changes. |
| X10 | **The step says `completed` while every cell is blocked.** `l` reads a step whose cells all failed: its cells are `blocked`, its values `None`, and the step says completed. | The step's state is read off its cells (the state table, §2): Q3. |
| X11 | **The same data given again counts as new.** Each new DataFrame gets new row ids, so setting `p` back to its first values runs `f` again (records 2 → 3). | Q4. |
| X12 | **One name, two kinds of thing:** `k.table("p")` is a `Table`; `w["p"].table` is a `DataFrame`. | Q5. |
| X14 | ~~An empty step says `staged`~~ **Withdrawn:** model.md §8 decides the empty step is `staged`, holding `"empty"`. | — |
| X15 | **Renaming a step drops its results** (its output column is named after it, so its spec changes); its readers go stale. | Q7. |
| X16 | **Data given in Python is invalid when big:** 2,000 cells, RW1 "holds a table only in memory" until saved; 1,000 cells is fine. The same action has two outcomes by size. | Q8. |
| X17 | **Reasons word the same thing two ways:** a blocked cell says "f's input is failed"; a step says "input 'f' isn't current". | One wording, naming the input first: "input 'f' failed". |
| X19 | **A group's value placed on its rows doesn't say its rows are the input's.** `each_group` + `place("group_rows")` gives exactly `p`'s 3 rows, but its plan has no `rows_of`, so a later step can't read it row by row with `p`. | `rows_of` the input (rules.md rule 14). |
| X20 | **Running a step whose input is invalid crashes, and the step says `staged`.** `p` over the size limit (RW1) makes `b` invalid; `c` reads `b` and says staged; `k.run("c")` raises "'NoneType' object has no attribute 'frame'" inside the run. Found 2026-12-01 measuring state at scale. | `c` says it can't run and why: "input 'b' is invalid"; running it runs nothing and says so. |

X13 (`k.state` exists, `w.state` doesn't) was withdrawn: `w["f"].state` is the
way in, and there is nothing to fix.

## 5. Questions for the owner

| # | Question | Recommended |
|---|---|---|
| Q1 | When two readings fit, refuse naming both, or choose by a fixed rule and say so? (The grammar's README says "writes the most likely and says so"; D38's test says one form.) | **Decided (owner, 2026-12-01): refuse, naming both.** A plain call is accepted only when exactly one reading fits; a written verb is what you chose, and keeps its rules. |
| Q2 | A list-returning tool on a column (X8): a list in each cell, or each item its own row? | **Open (owner: "not sure").** Until decided, `auto` keeps choosing `expand`, and a plain call with a list-returning tool is refused, naming both readings (Q1's rule). |
| Q3 | A step with blocked cells (X10): `failed`, or a state of its own, `blocked`? | **Decided (owner, 2026-12-01): `failed`**, with the reason "2 of 2 cells blocked: input 'f' failed": one state to look for; the state table shows which cells failed and which are blocked. |
| Q4 | The same data given again (X11): keep the row ids when the shape is unchanged, so results are reused? | **Decided (owner, 2026-12-01): keep the row ids when the columns and the row count match**, so identical data gives the identical version and kept results are reused. |
| Q5 | `k.table` vs `w[…].table` (X12)? | **Answered (owner, 2026-12-01): "i like .state and where w[\"p\"] alone returns this intertwined object".** The step handle itself is the data and its states together; `.state` is kept. The exact members (`.table`, `.states`, how `w["p"]` shows) to be confirmed when built (piece 8). |
| Q6 | An empty step's state (X14): `empty`? | Yes. |
| Q7 | Renaming (X15): keep the results, renaming the output column in them, or run again? | **Answered (owner, 2026-12-01): "rename a step shouldn't name the step, keep everything but the name … i like keeping the data".** A rename changes only the name; the kept results stay. Whether the output column keeps its old name, and how readers' references change, to be confirmed when built (piece 9). |
| Q8 | Big data given in Python (X16): write it to the session's folder at once, so it's usable? | **Decided (owner, 2026-12-01): written to a file at once** (Parquet, in the kernel's data folder; a temporary one until the session is saved), the step loading it by path. |
| Q9 | The state table's name (§2)? | **Decided (owner, 2026-12-01): `w["f"].state`**, one object for the step and its cells, the plan folded in ([step.md](step.md) §4). |

## 6. Order of work

*Superseded by [plan.md](plan.md); kept as the record.*

Each piece: a failing test first, the fix, every check, this page and the
probe brought up to date, then a commit and push.

1. **The D38 test:** §1's 27 cases as a test, so determinism can't regress. **Built** 2026-12-01: `tests/canonical/test_one_canonical_form.py`, 24 cases (the plain calls wait for X1) opened four ways and run.
2. **X9, X17, X18, X19:** bugs with no choice to make. **Built** 2026-12-01 (`tests/canonical/test_state_holds.py`): a refusal found by running is kept by its run key on the kernel, so the step stays invalid, its problem said, until its step or inputs change; a blocked cell says "input 'f' failed (f)"; a DataFrame or array returned per row is one cell (the run compared it to a marker string); a group's value placed on its rows has the input's rows, so a later step reads both row by row.
3. **X10 and the state table** (after Q3, Q9).
4. **X1–X6:** the type-and-shape table, `auto` on it, the window check, printing (after Q1, Q2).
5. **X7.**
6. **X11, X12, X14, X15, X16,** each after its question.

## 7. The step object (owner, 2026-12-01: "no more contradictions, no more conflicting code")

**Built** 2026-12-01, documented in [step.md](step.md), tested in
`tests/canonical/test_step_object.py`: `w["f"]` is the step and, inside an
expression, the reference to its cells; `.data` and `.state` (one view, the
plan folded in) replace `.table`, `.plan` and `.problems` on the handle;
picks equal by address whatever their class, narrowing keeps the step;
iterating, `len`, `in` and operators refused naming the fix; a step reading
an invalid input is invalid (RI1) and never crashes; blocked cells make a
step failed; a pick assigned as a step is a linked copy. Closes X10, X12,
X20, X21, X22, X23, X24.

| # | Contradiction | Closed by |
|---|---|---|
| X21 | `w["p"] == wf["p"]` was `False`; `w["p"]["x"]` lost the handle | address equality on every pick; narrowing keeps its class and workflow |
| X22 | `w["g"] = w["f"]` stored the step object in a cell | a linked copy, `core.take`, said (blocks.md §1) |
| X23 | `list(w["p"])` and `"x" in w["p"]` hung | refused, naming `w["p"].data` |
| X24 | `w["p"]["x"] * 2`, `> 3` gave Python's errors about `Pick` | refused, naming a tool or `.data` |
| X25 | **The same question in three places:** `k.text`/`w.text`/`w["f"].text`, `k.plan`/`w.plan`, `k.state` (a `StepState`) and `w["f"].state` (a `State`), `w.problems`, `w.said`, `k.table`/`w["f"].data`, `k.run`/`w["f"].run()`, `k.steps`/`w.steps` | one way in: the step's `.recipe`, `.state`, `.data`, `.history`, `.run()`; the rest core's internals ([step.md](step.md) §4) |
| X26 | **Columns unknown until a run are shown as none:** a dict unnested into columns has no columns in its status before running; the plan knows "unknown until it runs" | said, with why ([plan.md](plan.md) piece 7) |
| X27 | **An observed type erases the declared one:** `-> Optional[float]` with a `None` returned is observed as `float`; in the data the `None` shows as `NaN` | both kept, both shown; `None` distinct from a gap (piece 7) |
| X28 | **Zero rows erase the plan's types:** a filter keeping no rows reports its columns' types as unknown | the plan's types kept (piece 7) |
| X29 | **A take in a tool's brackets is silently dropped:** `dbl[mod.sort(by="x"), mod.map()](…)` stores no sort | a take step before it, said (D42, piece 2) |
| X30 | **A whole table bound because it has one column:** `to_f[mod.auto()](wf["p"])` stores `temp=wf["p"]`, which breaks if `p` gains a column | the column named, `temp=wf["p"]["temp"]` (D42, piece 2) |
