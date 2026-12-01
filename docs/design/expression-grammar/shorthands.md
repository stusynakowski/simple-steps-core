# The shorthands: is each one any good?

> **Draft, 2026-11-23, for the owner.** The start of the shorthand map
> (roadmap phase 1b). The full map, each shorthand written out in the
> canonical form, comes once the primitives and their conditions are solid;
> this page judges **whether each of today's verbs is worth keeping as a
> shorthand at all**.

*Owner, 2026-11-23: "I see these as potentially fine modifiers and tools
within an expression. The point is to consolidate multiple primitives
across components into one shorthand verb. They will be built off the
primitives. My question is whether they are any good, or any useful."*

## The tests

A shorthand earns its place when it is:

1. **a common need**: people reach for it often;
2. **one reading**: it opens into exactly one canonical form (H1);
3. **one meaning**: every spelling of a primitive opens into the **same**
   canonical form, and a spelling is **defined only by its mapping**, never
   by code of its own, so two spellings can't drift apart (today they do:
   "take rows" has five spellings, five implementations);
4. **clearly named**: no clash with the grammar's own words.

## Several spellings, one primitive

*Owner, 2026-11-23: "people think in different ways and do the same thing
(same primitives) but write them in different ways. `select` is one of
them, similar to a pick but in functional or modifier form."* Verbs taking
plain values as settings are the norm (dplyr `select(df, x, y)`, pandas
`df.filter(items=[…])`, SQL `SELECT x, y`). So a primitive may have
**several spellings**, each a soft link to it:

| Thinks in | Writes | Opens into |
|---|---|---|
| addresses | `wf["p"][["x", "y"]]` | take columns `x`, `y` of `p` |
| verbs | `select(wf["p"], columns=["x", "y"])` | the same |
| addresses | `wf["p"][0:10]` | take rows 0–9 of `p` |
| verbs | `slice(wf["p"], start=0, stop=10)` | the same |

The UI shows the canonical form whichever was written.

**Run 2026-11-23: `select` already works this way; `slice` doesn't.**

| Written | Stored as | Output |
|---|---|---|
| `mod.select(columns=["x", "y"])(wf["p"])` | `wf["p"][cols[["x", "y"]]]`: rewritten into the pick | the same as the pick |
| `mod.select(rows=slice(1, 3))(wf["p"])` | `wf["p"][1:3]`: rewritten into the pick | the same, lineage `#p` 1, 2 |
| `mod.slice(start=1, stop=3)(wf["p"])` | `mod.slice(start=1, stop=3)(wf["p"])`: **its own form, its own code** | the same today, but free to drift |

`select` is the model for every spelling: a verb, saved as the one
canonical form. `slice` should be rewritten into the pick the same way.
(The word `select` echoes "selection", which model.md retired for "pick": a
question for the naming, phase 1.)

**Layers** (owner: "primitives are valid expressions; we can consolidate
them, or define functions and modifiers built off of them"):

| Layer | Is |
|---|---|
| a primitive | a valid expression on its own, written directly |
| a shorthand | a named composition of primitives (`filter`, `collapse`) |
| *a user's own shorthand* (later) | a composition a user names and reuses; it opens into primitives like any other, so the system stays closed |

## Today's, judged

"Built from" uses the placeholders of canonical.md and primitives.md.

| Shorthand | Built from | Verdict | Why |
|---|---|---|---|
| **`map`** | each row · land on its row | **keep** | the most common of all; known from functional programming |
| **`filter`** | each row · keep or drop its row (a tool's `bool`, or a condition) | **keep** | very common; one name for keeping rows, by a test or by a condition |
| **`expand`** | each row · unnest into rows | **keep** | common (pandas' `explode`) |
| **`collapse(by=)`** | each group · nest over the group · a new row per group | **keep** | the group-by aggregate (Stata's word) |
| **`group`** | each row · land beside the input's columns | **keep the idea, rename** | "add a column, keep the others" (dplyr's `mutate`, pandas' `assign`): very useful; "group" names something else |
| **`table`** | one call · nest the whole block as a table | **keep the idea, rename** | whole-table tools (transpose, describe); "table" names what a step holds |
| **`sweep`** | each combination of settings | **keep** | parameter studies, grid searches: niche, valuable |
| **`source`** | one call, no input | **keep** | loading data: essential |
| **`auto`** | writes the one reading the tool's types give (two readings: refused, D41) | **keep, as the resolver** | it is H2; never stored as a verb (written as what it chose) |
| **`sort`** | take rows: reorder | **keep** | common; no pick does it |
| **`distinct`** | take rows: one per key | **keep** | common; no pick does it |
| **`drop`** | take columns: all but these | **keep** | easier than listing what to keep |
| **`widen`** | unnest columns (a dict or record) | **keep** | JSON in |
| **`pack`** | nest columns into a dict | **keep** | JSON out; less common |
| **`rename`**, **`name`** | name: as a step, on the output | **merge into one** | one primitive in two places, one word |
| **`cast`** | convert: on the input, or as a step | **keep** | str → float is everyday |
| **`expect`** | a check on the output | **keep** | cheap robustness |
| **`retry`**, **`timeout`**, **`try_except`**, **`breaker`** | one execution primitive each, at a level | **keep, as the primitives themselves** | not consolidations: each is already one primitive (grammar.md §6.4) |
| **`join`** | match by key · combine along columns | **keep** | essential |
| **`stack`** | combine along rows | **keep** | essential |
| **`zip_`** | match the same rows (as core recorded them) or by id · combine along columns | **keep** | it never pairs by position (corrected 2026-11-23, joins.md JN5): already as wanted |
| **`select`** (rows, columns) | take | **keep, as the verb spelling of take** | for those who think in verbs; the same as a pick (owner, 2026-11-23) |
| **`slice`** | take rows by position | **keep, as a spelling** | the same as a pick's row part, `wf["p"][0:10]` |
| **`copy`** | take, with lineage columns made data | **keep** | the only way to turn `#p` lineage into ordinary data (grid.md §8); *corrected 2026-11-23: first judged redundant* |

**Count:** all kept, as shorthands or spellings, but two merged into one
and two renamed; `zip_` by id only.

## Useful ones that are missing

Each built from the same primitives (primitives.md):

| Shorthand (placeholder) | Built from | Like |
|---|---|---|
| a group's value beside each row | each row · nest over `group(by=…)` · land on its row | pandas' `transform` |
| a window | each row · nest over `window(n)` · land on its row | rolling means, lags, running totals |
| pivot | partition by a key · nest columns named by a column's values · unnest columns | `pivot_wider` |
| melt | nest columns · unnest into rows | `pivot_longer` |
| a cross product | match all pairs · combine | `crossing` |
| fill | take each missing cell's value from the row above | `fillna(method="ffill")` |
| split | one text column into several (a tool returning a record) | `separate` |

## To settle with the owner

1. The verdicts: anything kept that shouldn't be?
4. **A user's own shorthands**: wanted, and when?
2. Which missing ones are worth adding, and when (phase 5)?
3. Names for the two renamed and the one merged: with the rest of the
   naming (phase 1).

## The map, built (phase 4, 2026-11-30)

Each shorthand is defined only by what it opens into (`canonical/surface.py`);
`group` is now **`assign`**, `table` is now **`pipe`** (owner, 2026-11-30:
"those work"). Checked against today's engine on the same data, where today
has it.

| Written | Opens into |
|---|---|
| `t[mod.map()](wf["p"])` | `t[mod.calls.each_row(), mod.output.place("row")](x=wf["p"]["x"], …)`, each parameter by name (R2) |
| `t[mod.filter()](…)` | `each_row`, `mod.output.keep_if()` |
| `t[mod.expand()](…)` | `each_row`, `unnest(into="rows")`, `keep_input()` (V10) |
| `t[mod.collapse(by="k")](…)` | each argument `nest(…, over="group")`, `each_group(by=wf["p"]["k"])`, `place("new_row")` |
| `t[mod.assign()](…)` | `each_row`, `place("row")`, `keep_input()` |
| `t[mod.sweep(a=[1, 2])](…)` | `each_combination(["a"])`, the values in the call (D23) |
| `t[mod.source()]()` | `once`, `unnest(into="table")` |
| `t[mod.pipe()](wf["p"])` | the whole table to the first parameter, `nest(…, form="table")`, `once`, `unnest(into="table")` |
| `load_table("x.csv")` | `core.load_table[once, unnest(into="table")](path="x.csv")`; several tables each a cell; the file's size and change time in the spec |
| `retry(times=n)`, `try_except(default=v)`, `timeout(seconds=s)`, `breaker(after=n)` | `run.on_failure(retry=n, per="call")`, `(default=v, per="call")`, `run.time_limit(seconds=s, per="call")`, `run.on_failure(stop_after=n, per="step")` |
| `expect(rows=n)`, `name("x")`, `cast(c="float")` | `output.expect(rows=n)`, `output.rename("x")`, `input.convert("c", to=float)` |
| `mod.select(columns=, rows=)(wf["p"])`, `drop`, `slice` | `core.take(table=wf["p"][rows][columns])`, the columns kept, the rows by position |
| `mod.sort(by=, ascending=)`, `mod.distinct(columns=)` | `core.take(table=…, sort=…, descending=…)`, `(distinct=…)` |
| `mod.rename(columns=)`, `mod.widen(column=)`, `mod.pack(columns=, name=)` | `core.rename(to=…)`, `core.unnest(column=…, into="columns")` (D31: the one dict column), `core.nest(columns=…, into=…)` |
| `join(a, b, on=, how=)`, `stack(a, b)`, `zip_(a, b)`, `cross(a, b)` | `core.join`, `core.append(tables=[…])`, `core.align`, `core.cross` |

| `wf["p"]["y"].tolist()`, `.tolist(by="k")`, `.tolist(window=n)`, `.tolist(window=n, by="k")` | that argument's `mod.input.nest("ys", over="all")`, `over=group(by=wf["p"]["k"])`, `over=window(n-1)`, `over=window(n-1, by=…)`: n rows counting this one, as pandas' `rolling(n)`, and said. It takes the place of the nest a verb would give that argument (under `collapse`, a whole column beside the group's). Checked against pandas (`sum`, `groupby().transform`, `rolling`) |

**Decided** (owner, 2026-12-01: "yes"; built on branch `phase4-proposed`,
merged):

| Written | Opens into |
|---|---|
| `t[mod.transform(by="k")](wf["p"])` | each argument `nest(…, over=group(by=wf["p"]["k"]))`, `each_row`, `place("row")`: the group's value beside each row (pandas' `transform`) |
| `t[mod.rolling(n, by=)](…)` | `nest(…, over=window(n-1, by=…))`, `each_row`, `place("row")`: n rows counting this one, as pandas' `rolling(n)`, said |
| `t[mod.expanding(by=)](…)` | `nest(…, over=window(by=…))`, `each_row`, `place("row")`: every row from the first (pandas' `expanding`) |
| `pivot(wf["w"], index=, columns=, values=, aggfunc=)` | `core.pivot[once](table=wf["w"], rows=, names_from=, values_from=, agg=)`: pandas' words |
| `melt(wf["w"], id_vars=, var_name="variable", value_name="value")` | `core.unpivot[once](table=wf["w"], keep=, names_to=, values_to=)`: pandas' words and defaults, said |
| `unpivot(wf["w"], keep=, names_to=, values_to=)`, `fill(wf["w"], columns=, direction=, by=, limit=)` | `core.unpivot`, `core.fill`, in core's own words |
| `t[mod.auto()](…)` | the verb today's rules choose (`checks.infer_verb`), from the tool's signature when written, never the data, never stored: `source` (no step read), `pipe` (a `DataFrame` first), `expand` (a list returned), else `map` (a `bool` too: a column, `filter` said). Today's fold rule (`acc, x`) is refused (RP0): the new core has no fold; today's "a single row" rule is dropped (it read the data). Checked against today's choices |

**Methods on picks** (owner, 2026-11-30: "pick needs to work"; the list
"a good start"; a result usable as a step of its own or as an argument,
"both are fine"; in the table's current order, as windows: "yes"):
`.tolist` built, and the methods that compute, each a step of its own
(`k["q"] = wf["p"]["x"].cumsum()`), on **core's cell tools**
(`canonical/cells.py`: `identity`, `gather`, `total`, `mean`, `min`, `max`,
`count`, `rank`, `shift`, called like a user's, gaps left out as pandas
does, a gap returned as an absent cell):

| Written | Opens into |
|---|---|
| `x.sum()`, `.mean()`, `.min()`, `.max()`, `.count()` | `core.total` (`mean`, …)`[mod.input.nest("values", over="all"), mod.calls.once()](values=x)`: one row |
| `x.sum(by="k")`, … | `[nest("values", over="group"), each_group(by=wf["p"]["k"]), place("new_row")]`: one row per group |
| `x.cumsum(by=, window=n)` | `core.total[nest("values", over=window(n-1, by=…)), each_row, place("row")]`; no `window`, `window()` from the first row |
| `x.rank(by=)` | `core.rank[nest("values", over="all" \| group(by=…)), each_row, place("row")](value=x, values=x)`: ties share their average |
| `x.shift(n, by=)` | `core.shift[nest("values", over=window(n, by=…)), each_row, place("row")](values=x, n=n)`: a gap with fewer than n before |

Checked against pandas (a property, with gaps). **Decided** (owner,
2026-11-30): a total leaves gaps out and a total of nothing is 0, so
`cumsum` gives a gap's row the total so far and a window of only gaps 0,
where pandas gives a gap; said when opened.

**As an argument** (owner, 2026-11-30: "both are fine"; the step named
`<step>__<parameter>`): an aggregate opens into a step of its own, just
before the step that reads it, so each row gets the value beside it
(pandas' `transform`), against pandas as a property:

| Written, in step `s` | Adds the step | And reads it |
|---|---|---|
| `f[mod.map()](x, t=wf["p"]["y"].sum())` | `s__t = core.total[nest("values", over="all"), once](values=wf["p"]["y"])` | `t=wf["s__t"][0]["s__t"]`: one fixed cell, every call (R17) |
| `f[mod.map()](x, t=wf["p"]["y"].sum(by="k"))` | `s__t`: one row per group | `mod.input.lookup("t", on="k")`, `t=wf["s__t"]["s__t"]` |

| `f[mod.map()](x, t=wf["p"]["y"].cumsum())` (`rank`, `shift`) | `s__t`: the pick's rows, one to one | `t=wf["s__t"]["s__t"]`: each call its own row (R17, a: owner, 2026-11-30, "a) is fine") |

A step of the user's by that name is never replaced: refused, naming it. The canonical form has no
methods: one given to a canonical expression is refused, naming what to
write.

| `copy(wf["f"], rows_in="p")` (or a list) | `core.take[once](table=wf["f"], lineage=["p"])`: a column `p_row`, each row's number in p through lineage (take.md); none or several, a gap, said |

**Every shorthand is mapped** (2026-12-01): today's, the missing ones
above (transform, rolling, expanding, pivot, melt, fill), `auto` and
`copy`, and the methods on picks.
