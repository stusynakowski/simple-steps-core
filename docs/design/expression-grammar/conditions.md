# The expression conditions: what a valid step expression meets

> **Draft, 2026-11-23, for the owner.** Level L3 of the grammar
> ([grammar.md](grammar.md) §0, *The levels*): **how one component's state
> limits the others'**, so that an expression is valid. Each condition is
> numbered, says **when** (the classes, from grammar.md §6) and **then**
> (what is allowed, implied or refused), and what the user is told. Marked
> **decided** (the owner has said so) or **proposed**.

*Owner, 2026-11-23: "In both of these cases they are conditional on each
other … your selection of one influences the possible valid cases of the
other. These conditional relationships would need to be specified and
documented."*

## The two layers

*Owner: "define primitives that encapsulate pretty much everything we could
ever want to do in this scope, into the canonical syntax that is parsed;
then from there build components that map intuitive, user-friendly syntax
into the canonical primitives."*

| Layer | Is | Must be |
|---|---|---|
| **canonical** | the primitives ([primitives.md](primitives.md)), in `tool[modifiers](data)` | **complete** (everything in scope can be said), **small**, **closed** (every sentence runs, or is refused naming its condition), and **readable**: users open their expressions and see it |
| **surface** | presets (`collapse(by="k")`), methods on picks (`.tolist()`), `auto` | each form maps to **exactly one** canonical form; opened, it shows it (H1) |

**The conditions below are the canonical layer's, and only its.** The
surface needs none of its own: its one job is to choose a canonical form
(the one reading, written and shown: H2; two readings refused, D41) and let these conditions check it.

## Each component's own primitives

| Component | Its primitives | Combined |
|---|---|---|
| **input** | **bind** (by position, by name, given) and the restructurings on the input: take, convert, nest, combine | in a fixed order: bind, take, convert each cell, nest |
| **call** | **split into pieces, one call per piece**: one piece; each row; each group (a key); each combination of settings | exactly one per step |
| **execution** | a few primitives, each at a **level** (each call, the step): time limit, progress, on failure, cancel, pace | within a level, by nesting: written order means something |
| **output** | **place** (its own row; a new row per call; every row of its scope) and the restructurings on the output: unnest, take, convert, name | in a fixed order: place, unnest, take, convert, rename |
| **tool** | none of its own: the user's function, core's cell tools (`identity`, `gather`, `total`, …), or a restructuring used as a step | — |

Splitting into groups by a key is shared by two components: the **call**
(one call per group) and the **input** (each group nested into a list).
That is why `collapse` has crossed classes.

## The conditions

### Pick → input (binding)

*Owner: binding is part of the input, and picks influence it.*

| # | When | Then | Status |
|---|---|---|---|
| **R1** | always | binding chooses among **the pick's columns**, never the whole step's (today it uses the step's: A4, and two columns with no name match accepted) | decided (follows H3 and the canonical form: bindings written; fixes A4) |
| **R2** | a parameter, and a column of the pick with its name | bound **by name** | decided (H3) |
| **R3** | a pick of **one** column, given by position | bound **by position**, to that parameter | decided (H3, case a) |
| **R4** | a parameter given `param=pick` | that binding, whatever the names | decided (H3) |
| **R5** | no column has the parameter's name, the pick has several | **refused**, naming the fix `param=wf[…][…]`; no column chosen by its type | decided (H3, case b) |
| **R6** | a column named like a parameter **with a default** | **refused**, naming both: the column, or the default (G2) | decided (H3, case c) |
| **R7** | a parameter with no default, and nothing bound | refused, naming the parameter | decided (as Python; widen.md U34) |
| **R8** | a parameter given twice (by position and by name) | refused | decided (as Python; widen.md U35) |

### Tool's types → input (the cells)

| # | When | Then | Status |
|---|---|---|---|
| **R9** | the parameter takes one value, and each cell holds one such value | each call gets its cell, as it is | decided (the two levels: a cell as it is) |
| **R10** | the parameter takes a list of what each cell holds | the cells are **nested** into a list (H6); the surface may leave it out, opened it is shown | decided (H6) |
| **R11** | a cell's type is known not to fit | **said when declared** (a warning); the cells that fit run; the others fail, naming the input cell | decided (N1) |
| **R12** | a missing value (absent, `None`, `NaN`) into a parameter that isn't `Optional` | that cell **fails, with its reason**: the reason is what is returned (README.md: an error handled within the system over not knowing); into an `Optional` parameter it gets `None` | decided (N2) |

### Input ↔ call

| # | When | Then | Status |
|---|---|---|---|
| **R13** | one call per row | each argument: its row's cell, or nested over a window, its group, or everything | decided (canonical.md §3.1, the scopes) |
| **R14** | one call per group (a key) | each argument from the input **nested per that group** (or over everything); a per-row argument is refused, naming the fix | decided (canonical.md §3.1: `"group"`) |
| **R15** | one call in all | each argument nested over everything, or a literal | decided |
| **R15a** | `nest(over="group")` with no `by`, under a call that isn't one per group | refused, naming the fix: `over=group(by=…)` (canonical.md §3.1) | decided (canonical.md §3.1) |
| **R16** | arguments nested by two different keys, and no per-row argument | refused: no single piece to make one call per | decided (H2: no single reading) |
| **R17** | an argument from **another step's rows**, per row | refused unless matched: **a join first, or a lookup in the call** (joins.md §E, JN18–JN21); whole, or one fixed cell, is fine (a row by number, one column: the same value for every call, from any step; built 2026-11-30, owner: "yes, as R17 is written"); and **a whole step whose rows are the call's rows, one to one, as core recorded them** (made row by row from them, or from a step that was: `Schema.rows_of`), read row by row, each call its own row, lineage naming it (owner, 2026-11-30: "a) is fine"); loosened (owner, 2026-11-30: "yes, build it"): **every row the call goes over has exactly one row there**, so a call over a filtered or expanded step's rows reads the step they came from (or one made row by row from it: `Schema.rows_from`); a call over `p` reading a filtered step stays refused (a row would have none), as does reading an expanded step or a group (several) | decided |

### Call ↔ output

*Owner: the call influences the output structure, and the output the call.*

| # | When | Then | Status |
|---|---|---|---|
| **R18** | land on **its own row** | needs one call per row | decided |
| **R19** | **keep or drop** its row | needs one call per row, and a tool returning `bool` or `Optional[bool]`; what isn't yes or no follows take.md TK12, with `undecided=` (take.md §C.1) | decided |
| **R20** | land on **every row of its scope** (a group's output beside each of its rows) | needs one call per group (or one in all); the same result as one call per row with an argument nested over `group(by=…)` (canonical.md §3.1): two spellings of one combination | decided |
| **R21** | one call per group, or one in all | lands as a new row per call, unless R20 is written | decided |
| **R22** | **unnest into rows** | the tool returns a sequence or a mapping, unnested by expand.md's conditions; a unit **passes through as one item** (expand.md V6) | decided |
| **R23** | **unnest into columns** | the tool returns a record, a mapping or a sequence, unnested by widen.md's conditions (a record by default); a unit **fails its row** (widen.md U4) | decided |

### Calls → execution

| # | When | Then | Status |
|---|---|---|---|
| **R24** | zero calls (data, the empty step) | no input but the data, no execution, the output is the data | decided (grammar.md §6.1, whose function: none) |
| **R25** | execution modifiers | one class, each primitive at a level (owner, 2026-11-23): `per="call"` wraps each call; `per="step"` wraps all the calls together. Whatever order they are written in among the other modifiers; within a level, the written order is kept (O1 was the two levels mixed) | decided: two levels |
| **R25a** | a call's own progress | needs a tool that reports it (a callable core passes in); asked of a tool that doesn't, it is said when declared | decided |
| **R25c** | a primitive at a level it has no sense at (`pace` per call; `cancel` per call) | refused, naming the levels it has | decided |
| **R25d** | an execution modifier | never changes the value of a cell that succeeds; a default on failure is written, and shown as a change of value | decided (the test, grammar.md §6.4) |
| **R25b** | the step's progress, cancel, stop after n failures, at once, rate | need more than one call; with one call, only cancel and a time limit apply | decided |

### Output → names

| # | When | Then | Status |
|---|---|---|---|
| **R26** | an output column's name clashes with an input column kept beside it | **suffixed**, `_1` (the next free number), and said; `replace=True` written: the output replaces it (tidy.md C2, widen.md U20) | decided |

### The form's own (RF): decided, 2026-11-29

Checks that follow from canonical.md's decided shape rather than from a
numbered condition, found while building `check` (phase 3). **Decided**
(owner, 2026-11-29: "accept all proposed items as written").

| # | When | Then |
|---|---|---|
| **RF1** | no call modifier, or more than one | refused: exactly one (canonical.md §2) |
| **RF2** | `each_group` with no `by=` pick | refused, naming `by=wf["p"]["k"]` |
| **RF3** | a binding to a parameter the tool doesn't have (and no `**keywords`) | refused, naming its parameters |
| **RF4** | one input modifier twice for one parameter; one output modifier twice | refused: keep one |
| **RF5** | an input modifier naming a parameter that isn't bound, or not by its name | refused, naming the bound ones |
| **RF6** | `nest`, `convert`, `as_keywords`, `as_positions` on a parameter bound to a value | refused: write the value as it should arrive |
| **RF7** | `convert` with no `to=` | refused |
| **RF8** | a value outside its word's set: `place` `"row"`, `"new_row"`, `"group_rows"`; `unnest(into=)` `"rows"`, `"columns"`; `nest(over=)` `"all"`, `"group"`, `group(by=…)`, `window(n)`; `nest(form=)` list, dict, table, array; `rename` a name, list or dict | refused, naming the set |
| **RF9** | execution's values: `time_limit` one of `seconds=`, `minutes=`; `on_failure` one of `retry=`, `default=`, `catch=`, `stop_after=` (`catch=` only `True`, never with `default=`: D72); `pace` one of `at_once=`, `per_second=`; counts whole, numbers above 0 | refused |
| **RF10** | `place` and `keep_if` both written | refused: both say where it lands |

Also, with R25: **`per=` is written** on `time_limit`, `progress` and
`on_failure`, which have both levels; `pace` and `cancel` have only the
step's, so theirs may be left out. And core's table tools (`core.take`,
`core.join`, …) are given their tables whole, so R13–R15a are for cell
tools (grammar.md §6.1, `T-u`).

**Built** (`canonical/conditions.py`, 2026-11-29): R7, R14, R15, R15a, R18,
R19, R20, R25, R25b, R25c, RF1–RF10. **With the plan and the resolver**,
since they need the data or the types: R1–R6, R9–R12, R16, R17, R22, R23,
R25a, R26.

### The plan's own (RP): decided, 2026-11-29

Found while building the plan (`canonical/plan.py`). **Decided** (owner,
2026-11-29: "accept all proposed items as written").

| # | When | Then |
|---|---|---|
| **RP0** | a form whose plan is a later piece (core's tools; `each_combination`, `each_column`; `as_keywords`, `as_positions`, `lookup`; `nest(form="dict")`) | refused, saying it comes later: never guessed |
| **RP1** | a pick of several columns given per row, or nested as a list or an array | refused: pick one column, or nest it as a table |
| **RP2** | calls over rows (`each_row`, `each_group`) and no argument bound to a pick | refused: nothing gives the rows. An argument nested over `"all"` gives `each_row` its step's rows when nothing else does, each call seeing the whole column (pandas' `transform`; owner, 2026-11-30: "yes, as RP2 is written") |
| **RP5** | `rename` whose names don't match the output's columns (one name for several; a list of another length; a dict naming a column it doesn't have) | refused, naming the output's columns |
| **RP6** | `keep_input` where the output lands on new rows, one per group or one in all | refused: those rows have no input row; `place("group_rows")` |

**What the plan implies** (decided rules only): the landing by the call
(each row: `"row"`; per group or once: `"new_row"`: R18, R21), a nest's scope
`"all"` and its form `list`. `keep_if` keeps the input step's columns, its
rows at most the input's. A pick's rows: the arguments given per row (or per
group) must all come from one step and one row part, else R17. An `int` may
go where a `float` is taken (PEP 484), so R11 doesn't warn of it; a `bool`
never where an `int` is.

**Built**: R11, R12, R17, R22, R23, R26, C2 (grammar.md §2), RP0–RP6.

## Status, 2026-11-23

**Every condition here is decided** (owner, 2026-11-23: "do all in one
pass, and confirm"), each following the decisions made since it was
written: R1, R7–R9, R12–R26. Updated in the pass: R12 (the reason is what
is returned), R17 (a lookup), R19 (`Optional[bool]`, `undecided=`), R20
(two spellings of one combination), R22 and R23 (the unit rules of expand
and widen), R26 (suffixed). The primitives' own conditions are on their
pages (widen.md, expand.md, nest.md, joins.md, take.md, convert.md,
pivot-fill-columns.md).

## Next

- Go through the **proposed** ones with the owner.
- For each, the problem text the user sees.
- The surface's mappings: each preset and shorthand, and the canonical form
  it opens into.
