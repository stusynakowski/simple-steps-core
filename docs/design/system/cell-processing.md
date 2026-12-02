# Cell processing: how a tool processes the cells it's given (proposed)

*Proposed, 2026-12-01, for the owner's sign-off. Moved out of
[rules.md](../expression-grammar/rules.md) §0 so the rules in force and the
proposal are kept apart: until confirmed, rules.md §0 A–E stand. Explained
with Excel beside it: [expression-explained.md](expression-explained.md).
Each case is run by [../grid-probes/elementwise.py](../grid-probes/elementwise.py),
today's behaviour beside this proposal.*

The rules, in order of precedence: **F0** (everything you pick is passed)
over **F1** (the parameter's kind decides the reading), refined by **F6**
(named or just values); **F2** (if it works, it works) for types; **F3**
pairing; **F4** binding by name; **F5** the canonical word; **F7** Excel's
strategy, for comparison.

**F0. Everything you pick is passed** (owner, 2026-12-01: "some ties are
more impactful than others. One general rule: if I specify a set, assume all
of their contents are passed"). The cells of a pick all reach the tool, in
the form its parameter's kind says (F1). **Nothing in a pick is silently left
out.** This is the rule the others follow, and it settles most ties:

| Tie | Settled by F0 |
|---|---|
| several columns into a one-value parameter: refuse, or element-wise? | element-wise: every cell passed (F1) |
| a whole table into a parameter named like one column: by name (the other columns unused), or all of it? | **all of it** (F4 below): by name would leave the other columns out |
| a collection parameter given several columns: one column, or all? | all the cells, packed |

**F1. The parameter's kind decides the reading** (owner: "if I pick a grid
and the type of the cell matches, infer an element-wise operation"):

| The parameter takes | Reading | Excel |
|---|---|---|
| one value (`float`, `str`, a class) | **element-wise: one call per cell** of the pick; the result is a grid of the pick's shape, its rows and column names | `=A2:C4*2`, spilled |
| a collection (`list[T]`, table B) | one call, the cells packed | `=SUM(A2:C4)` |
| a `dict` | one call per row, the row as a dict | — |
| a `DataFrame` | one call, the whole pick | — |

A column into a one-value parameter is one call per cell, which for one
column is one call per row (as today); a single cell is one call. **New:**
several columns into a one-value parameter, element-wise (today: refused,
"its pick has 2 columns").

**F2. Types that don't match: "if it works, it works"** (owner: "if the
types are not matching: if it works it works; if not, it will just return an
error for the value"). The reading comes from the parameter's kind (F1), never
from whether the cells' type matches it. A mismatch is never refused when
written: the tool is called with the value as it is, and

- if the call works and its result is what the tool declares, the cell is **known**;
- if the call raises, or returns something that isn't its declared type, **that cell fails**, with why (`TypeError: …`, "returned 'hihi', which isn't float"), as `#VALUE!` marks one cell in Excel. The other cells are unaffected.

Nothing is converted silently: converting is written (`mod.input.convert`).
**This replaces** A's "float cells into a `str` parameter … refused, naming
`mod.input.convert`" (target, never built). Today's code already calls
anyway and fails each cell on its return type (probe, 2026-12-01).

**F3. Several one-value parameters**: each one's pick is paired cell with
cell when the picks have the same shape (`=A2:B4*C2:D4`); a single cell is
used with every cell (`$B$1`); different shapes are refused (a join first, or
a lookup). This generalises step 4 of the flow ("per-row arguments share the
same rows").

**F4. Binding by name, under F0**: by name only **spreads** a pick's
columns across several parameters; it never drops one. A table whose columns
are exactly the tool's parameters binds by name, row by row (an Excel
Table's `[@temp]`). A table with columns no parameter takes no longer binds
by name: everything is passed (F0), element-wise for a one-value parameter,
and a cell that doesn't fit fails on its own (F2). *This changes today's
behaviour*: `to_f[mod.map()](wf["p"])` with `p` holding `ward`, `temp`,
`word` binds `temp` and ignores the rest today (probe: "whole table, one
param named like a column"); under F0 it's element-wise over all three
columns, `ward` and `word` failing cell by cell (FQ1).

**F6. Collections, refined: named, or just values** (owner, 2026-12-01: "we
can refine collection: things named versus just an iterable with something in
it"). F1's "collection" is two kinds, by whether the tool gets the names with
the values:

| Kind | Typed as | The tool gets | Names come from |
|---|---|---|---|
| **one value** | `float`, `str`, a class | a value | — |
| **values** (unnamed) | `list[T]`, `tuple[T, ...]`, `set[T]`, `Sequence[T]`, `Iterable[T]`, `np.ndarray`, an iterator | the values, in order; no names | — |
| **named** | `dict[str, T]`, `Mapping`, a `TypedDict`, a dataclass, a `NamedTuple`, `pd.Series` | each value with its name | the grid's header: column names |
| **a table** | `pd.DataFrame` | values, named both ways | the header, and the rows' labels |

**With a pick:**

| You pick ↓ / it takes → | one value | values | named | a table |
|---|---|---|---|---|
| **a column** | element-wise, one call per cell | one call: the column's values, in row order | refused: its names would be row labels, which reach a tool only when asked (D16); fix `.to_dict(by=wf["p"]["id"])` | one call, a one-column table |
| **a row** | element-wise over its cells | one call: its values in column order (names dropped, said) | one call: `{column: value}`; a `TypedDict` or dataclass also checks each field's name and type (F2) | one call, a one-row table |
| **several columns, a table** | element-wise (F0) | **one call per column** (owner, FQ6): each column's values in row order, one result per column; `mod.calls.each_column()` | one call per row, each row named (today's rules.md §0 A) | one call, the whole pick |

**The same split on the way out** (rules.md §0 C): a **named** result (a dict, a
`TypedDict`, a dataclass) can spread into **columns, by its names**
(`unnest(into="columns")`); a **values** result (a list) into **rows**
(`unnest(into="rows")`), or into columns named `var0`, `var1`, … only when it
has no names (D18). Unspread, either stays one cell.

**F7. What Excel does in these cases** (owner: "I want to know what strategy
Excel uses"), from Excel's documented behaviour, and where these rules follow
or differ:

| Case | Excel | Here |
|---|---|---|
| a one-value function given a range | element-wise, spilled in the range's shape (`=ROUND(A1:C3, 0)`) | the same (F1) |
| a range function (`SUM`, `TEXTJOIN`) given several columns | one call over every cell, flattened row by row (`TOCOL` can scan by column) | **per column** (F6, FQ6): columns are variables; flattening is `.tolist()` written |
| per row, per column | never assumed: `BYROW`, `BYCOL` written | per row for a named parameter, per column for a values one, each said; any other written |
| two ranges, same shape | paired cell with cell (`=A1:A3*B1:B3`) | the same (F3) |
| one cell with a range | used with every cell (`$D$1`) | the same (F3) |
| a column with a row | broadcast to a grid (`=A1:A3*B1:D1` → 3×3) | refused, naming the fix (a cross join): not assumed |
| ranges of different sizes | `#N/A` where they don't pair | refused when written (F3) |
| a wrong type | `#VALUE!` in that cell only | the same (F2) |
| text inside a `SUM` range | **skipped silently** | **never silent**: the call gets it; if it fails, the cell says why (F2) |
| names | only when written: `Table1[@temp]`, `Table1[temp]` | the same (F0, F4) |

**F5. Canonical:** element-wise is written `mod.calls.each_cell()` (a new
calls word, beside `once`, `each_row`, `each_group`, `each_column`), so the
stored form says it (D42).

| # | To decide | Proposed |
|---|---|---|
| FQ1 | F4 under F0: a whole table with columns the tool doesn't take, to a one-value parameter: (a) element-wise over every cell, mismatches failing cell by cell, as F0 and F2 say; or (b) refused when written, naming the fix ("pick the column: `wf["p"]["temp"]`"), which also leaves nothing silently out | (b): the same rule (nothing left out), without a sheet of errors for columns never meant for the tool |
| FQ5 | F0's reach: the shorthands written on a whole step today (`to_f[mod.map()](wf["p"])`, `hot[mod.filter()](wf["p"])`, `split[mod.expand()](wf["p"])`) all bind one column by name and carry or ignore the rest. Does F0 cover a whole step (`wf["p"]`), or only a set you list (`wf["p"][["x", "y"]]`)? | a set you list, and a whole step when its columns are exactly the parameters; a whole step with extra columns refused, naming the column (FQ1 b). The rest a filter or expand carries through (`keep_input`) is kept beside the result, not passed, and is said |
| FQ6 | several columns into a **values** parameter (`list[float]`): per row, per column, or one call with every cell? | **Answered** (owner: "I would say column"): one call per column. Excel flattens (F7) and needs `BYCOL` for this; here columns are variables (tidy), so per column is the default, as pandas' `df.sum()`. Every cell at once is `.tolist()` written, which says the order |
| FQ7 | a row into a **values** parameter drops the column names: allowed (said), or refused under F0? | allowed, said: F0 is about the contents, and every value is passed |
| FQ8 | a `TypedDict` or dataclass parameter: fields the row lacks, or extra columns | a missing field fails the row (F2); an extra column is refused when written (F0: nothing left out), naming the fix |
| FQ2 | a parameter with no type: element-wise (as today), or refused (as rules.md §0 A says, never built)? | element-wise, said: F2 already makes a mismatch one cell's error |
| FQ3 | the word: `each_cell` | as named |
| FQ4 | F2 for a return that isn't the declared type: the cell fails (today), or the value kept and the column's type observed as mixed? | the cell fails: the declared type is the plan's promise |
