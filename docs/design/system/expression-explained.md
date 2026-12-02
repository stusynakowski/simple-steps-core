# The expression, stupidly clear

*Owner, 2026-12-01: "I want the grammar sorted out from written, and I want a
stupidly clear understanding of the Python expression. It makes me really
appreciate Excel." Every canonical form on this page was produced by running
core on 2026-12-01 (`simple_steps_core.lang` / `.engine`), not copied from
the docs.*

## 1. One sentence

**An expression is an Excel formula whose function is any Python function.**

| Excel | Simple Steps |
|---|---|
| `=B2*9/5+32`, filled down column C | `wf["f"] = to_f(temp=wf["p"]["temp"])` |
| `=SUM(B:B)` | `wf["t"] = total(xs=wf["p"]["temp"])` |
| `=SUMIF(A:A, A2, B:B)`, filled down | `wf["s"] = total[mod.transform(by="ward")](xs=wf["p"]["temp"])` |

Excel never asks "once per row, or once for the column?". It knows from the
formula: `B2` filled down is per row, `B:B` inside `SUM` is all at once.
Simple Steps knows the same way, from **what you point at** and **what the
function takes**.

## 2. Three parts, always

```
   to_f   [ mod.map() ]   ( temp = wf["p"]["temp"] )
   ────   ─────────────   ──────────────────────────
   WHO         HOW                  WHAT
   the      brackets:              parentheses:
   function how it's applied       which cells each parameter gets
```

- **Who**: a Python function you wrote, marked `@simple_step_tool`. Plain values in, a value out.
- **What** (parentheses): each parameter gets **a pick** (cells of an earlier step), **a literal** (`1.0`, `"a"`), or **a resource** (`res["db"]`).
- **How** (brackets): optional when it's obvious, as in Excel. When written, it answers four questions, in this order.

## 3. The four questions in the brackets

| # | Question | Modifier class | Excel does it by |
|---|---|---|---|
| 1 | **What does each call see?** One cell, or many cells packed into a list? | `mod.input` | `B2` (one) vs `B:B` (many) |
| 2 | **How many calls?** Once per row, once per group, once in all? | `mod.calls` | filling down (per row) vs one formula (once) |
| 3 | **How is each call carried out?** Time limit, retries, progress | `mod.run` (or *execution*, OM3) | nothing: Excel has no slow functions |
| 4 | **Where do results land?** Beside the row, a new row per group, spread into rows | `mod.output` | the cell the formula is in; spilling |

**The canonical form writes all four, always** (D42). What you write can
leave out any that core can work out: core fills them in and **says** how.

## 4. What you write, and what's stored

Each row ran on 2026-12-01. `p` is:

```
   ward  temp  word
0  a     10.0  hi
1  b     30.0  yo
2  a     20.0  ok
```

| You write | Excel | Stored (canonical) | Core said |
|---|---|---|---|
| `to_f[mod.map()](wf["p"])` | `=TO_F(B2)`, filled down | `to_f[mod.calls.each_row(), mod.output.place("row")](temp=wf["p"]["temp"])` | `temp ← wf["p"]["temp"], by name` |
| `to_f[mod.map()](temp=wf["p"]["temp"])` | the same | the same | (nothing to say) |
| `total[mod.collapse(by="ward")](xs=wf["p"]["temp"])` | a pivot: one row per ward | `total[mod.input.nest("xs", over="group"), mod.calls.each_group(by=wf["p"]["ward"]), mod.output.place("new_row")](xs=wf["p"]["temp"])` | `by ← wf["p"]["ward"]` |
| `total[mod.transform(by="ward")](xs=wf["p"]["temp"])` | `=SUMIF(A:A, A2, B:B)`, filled down | `total[mod.input.nest("xs", over=group(by=wf["p"]["ward"])), mod.calls.each_row(), mod.output.place("row")](xs=wf["p"]["temp"])` | `by ← wf["p"]["ward"]` |
| `hot[mod.filter()](wf["p"])` | AutoFilter | `hot[mod.calls.each_row(), mod.output.keep_if()](temp=wf["p"]["temp"])` | `temp ← wf["p"]["temp"], by name` |
| `split[mod.expand()](wf["p"])` | (no Excel equivalent: one row becomes several) | `split[mod.calls.each_row(), mod.output.unnest(into="rows"), mod.output.keep_input()](word=wf["p"]["word"])` | `word ← wf["p"]["word"], by name` |
| the text `'to_f[mod.map()](temp=wf["p"]["temp"])'` (what the UI sends) | typing a formula | the same as Python gives | |

**Read the canonical form left to right as the four questions:**

```
total[ mod.input.nest("xs", over="group"),        ① each call sees: xs = this group's temps, as a list
       mod.calls.each_group(by=wf["p"]["ward"]),  ② calls: once per ward
       mod.output.place("new_row") ]              ④ lands: one new row per ward
     ( xs=wf["p"]["temp"] )                       what: xs reads p's temp column
```

## 5. How core fills in what you leave out

The same order every time (rules.md §0, D41):

1. **You wrote how** (`map`, `collapse`, `filter`, …)? That wins.
2. **Otherwise, look at what you pointed at and what the parameter takes:**

| You point at ↓ / the parameter takes → | one value (`float`) | a list (`list[float]`) | a `DataFrame` |
|---|---|---|---|
| **a column** `wf["p"]["temp"]` | once per row (`=f(B2)` filled down) | once, the whole column (`=SUM(B:B)`) | once, a one-column table |
| **one cell** `wf["p"][1]["temp"]` | once, that value (`=$B$3`) | refused | refused |
| **a table** `wf["p"]` | once per row, columns to parameters by name | refused: which column? | once, the whole table |

3. **Exactly one reading**, or it's refused, naming each reading and the lightest fix.
4. **What comes back lands in one cell** (beside its row, or alone), unless you wrote to spread it.

## 6. Where today's code doesn't match this yet

Found by running, 2026-12-01:

| # | What | Today | Should be | Fixed by |
|---|---|---|---|---|
| G1 | **The plain call** `to_f(temp=wf["p"]["temp"])`: the most Excel-like way to write a step, and the one guide.md §4 and §7 teach | **refused**: "is an address: compute with a tool, tool[mod.map()](…)" | a step, per row (D38, D41) | X1, plan piece 3 |
| G2 | `total(xs=wf["p"]["temp"])`: a list parameter given a column | **refused** | once, with the whole column | X1, X3, piece 3 |
| G3 | **filter's canonical form** doesn't say the input's columns are kept, yet they are (`ward`, `temp`, `word` all come back) | implicit | `mod.output.keep_input()` written, as expand's is | new: not in cleanup.md |
| G4 | **collapse's canonical form** doesn't say the group key becomes a column, yet `ward` comes back | implicit | written in the canonical form (a `keep` of the key, or `place` saying so) | new: not in cleanup.md |
| G5 | the error message for G1 names `Step(step='p', …)` | the step | a reference (a pick), per §15 of the draft | the step/reference split |

G3 and G4 break D42 ("the canonical form is always fully explicit"): the
stored form must say everything that happens, so reading it is enough to
know the result.

## 7. The details to sort out, for the grammar from written

| # | Detail | Where | Decided? |
|---|---|---|---|
| 1 | the plain call is a step (G1, G2) | X1–X3, piece 3 | yes (D38, D41); not built |
| 2 | every canonical form fully explicit (G3, G4, X29, X30) | piece 2 | yes (D42); not built |
| 3 | a step with no modifiers reads back as itself (X6) | piece 2 | yes; not built |
| 4 | the rest of the conventions table: a row as a dict, a DataFrame by keyword, one fixed cell, windows (X2, X4, X5, X8) | piece 3 | yes; not built |
| 5 | `mod.run` or `mod.execution` | OM3 | open |
| 6 | argument vs binding | OM15 | proposed: both, two meanings |
| 7 | the shorthand verbs: one list, each with its canonical opening (`map`, `collapse`, `transform`, `filter`, `expand`, `rolling`, `expanding`, `pipe`, `sweep`) | canonical.md §5, partly | to write |
| 8 | the light spellings `.to_dict()`, `.to_frame()`, `.each()` on a pick | OM50 (O4) | proposed |
| 9 | refusals list the lightest fix first | OM51 (O5) | proposed |
| 10 | a refused expression kept on the step as invalid, never raised | OM53 (O7) | proposed |
