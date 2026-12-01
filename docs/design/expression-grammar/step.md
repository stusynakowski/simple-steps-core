# The step: its object model, and how it works

*Owner, 2026-12-01: "what is our object model of the step? please document
it, and how it works"; "no more contradictions, no more conflicting code".*
Every example on this page is a test in
[`tests/canonical/test_step_object.py`](../../../tests/canonical/test_step_object.py).

## 1. In one line

**A step is a unique name in a workflow, a place in its order, and one
expression. `w["f"]` is that step: inside an expression it is the reference
to its cells; asked anything, it is the step, showing its data and its
state. It holds nothing itself: each answer is read, when asked, from where
it lives.**

## 2. The pieces

| Word | Is | Lives in |
|---|---|---|
| **workflow** | the steps in order, the resources defined, the log of every change | the kernel creates it: `w = k.workflow` |
| **step** | a unique name, a place in the order, one expression | the workflow |
| **expression** | what the step does, stored in its canonical form `tool[modifiers](parameter=source)`; a shorthand is another way of writing it | the workflow |
| **pick** | an address: a step, at most one row part, at most one column part. Holds no values | inside expressions; `w["f"]` and its narrowings are picks |
| **output** | what one run of a step made: its data and its state table | the kernel's store, one per run key |
| **data** | the output's values, rows by columns | the output |
| **state table** | beside the data: each cell's state, its reason, and the input cells it came from (lineage) | the output |
| **state** | what is known about a step now: before a run its plan, after it its cells | worked out when asked, never kept |
| **kernel** | runs the workflow's steps and keeps their outputs and live resources | one per workflow (D33), its parent (D37) |

A step is not its output: a step is one definition; it may have several
outputs (the current one, older stale ones). A pick is not a step: it
points at cells of one.

## 3. The step object, `w["f"]`

**One object, two roles, decided by where it appears:**

```python
w["f"] = to_f[mod.map()](w["p"]["temp"])   # inside an expression: the reference,
                                           # stored as wf["p"]["temp"]
w["f"].state                               # asked anything: the step
w["f"].data
```

**A step is two things:** its **expression** (what you wrote; the one thing
saved) and its **state** (one object for everything known about it, all of
it derived from the expression and the data). The step object has **one
member per concern**, and is **the only way to ask about a step**:

| Member | Gives | From |
|---|---|---|
| `.recipe` | what it **is**: `.expression`, `.text` (canonical), `.written` (as you wrote it), `.said` (how a shorthand opened), `.reads` (the steps it reads), `.section` | the workflow |
| `.state` | what is **known** about this selection now (§4) | the workflow and the kernel |
| `.data` | the values it **made**, for this selection: a DataFrame; the last output's while stale; `None` before any output | the kernel's store |
| `.history` | what **happened** to it: each change (from the log) and each output kept for it, with its run key and whether it's current | the log and the store |
| `.run()` | runs what it reads that isn't current, then it, unless its current output is kept; gives its `.state` after | the workflow's kernel |
| `.clear()` | drops every output kept for it, and any refusal kept from running it; runs nothing; it is `staged` again, its readers stale ("input 'f' isn't current"). A data step is refused: its values are its recipe | the kernel's store |
| `.refresh()` | clear, then run: **the tool is called again though nothing in its recipe changed**, since a run key sees only the recipe and the data versions: for a source whose world changed (a database, an API, a file replaced in place) or a tool that isn't deterministic. If its values come out the same, its readers stay current | the workflow's kernel |

**One way in** (owner, 2026-12-01: "that is a problem, so we need to fix
that"). Nothing else answers a question about one step: the kernel's
`text`, `plan`, `state`, `table`, `expression`, `run` and `steps` became
core's internals, as did the workflow's `text`, `plan`, `problems` and
`said`. The workflow keeps what changes the recipe (assigning, `insert`,
`move`, `remove`, `rename`, `define`, `section`), its `steps`, `sections`
and `log`; the kernel keeps saving, loading and resources. A test holds it
there (`test_a_step_is_asked_about_through_the_step_only`).

**Narrowed, it is still the step**, for those cells:
`w["p"][0:2]["temp"].data` gives two rows of one column;
`w["b"][0:1].state.counts` counts that row's cells.

**Equal by address.** `w["p"] == wf["p"]`, and `w["p"][0:2]["temp"] ==
wf["p"][0:2]["temp"]`, with the same hash: they point at the same cells.
`wf[…]` is how a reference is written in saved text, "the workflow this
step is in"; in a session, `w[…]` is the same reference, bound to `w`, so it
can also answer (D32).

**It holds no values, so it is never used as one.** Each is refused, naming
the fix; none hangs or fails obscurely:

| Written | Says |
|---|---|
| `list(w["p"])`, `for … in w["p"]`, `len(w["p"])`, `"x" in w["p"]` | `wf["p"] is an address, not its values: read them from its step, w['p'].data` |
| `w["p"]["temp"] * 2`, `> 3`, `-…` | `… is an address: compute with a tool, … or on its values, w['p'].data; a row condition is written cols["x"] > 3` |

## 4. `.state`: one view, sharpening over time

Before a step runs, what is known comes from the tools' types (its plan:
D34, CL8); after, from its cells. It is **one object whose knowledge
sharpens**, not a plan and then a state:

| | staged | completed / failed | stale | invalid |
|---|---|---|---|---|
| `.step` | `staged` | `completed` / `failed` | `stale` | `invalid` |
| `.why` | — | `1 of 3 cells failed: ValueError: too hot` | `input 'p''s data changed` | `input 'f' is invalid` |
| `.problems` | — | the run's | — | why it can't run, each with its fix |
| `.columns` | each with its type, `declared` by the tool | each `observed` in the output | as planned now | — |
| `.rows` | the plan's bounds: exactly 3, 0 to 3, at least 3 | exactly the selection's count | the plan's | — |
| `.grid` | `pending` in every cell, when the rows are known in advance; else `None` | each cell's state | the last output's cells | `None` |
| `.counts` | `{"f": {"pending": 3}}` | `{"b": {"known": 2, "failed": 1}}` | the last output's | `{}` |

And for any cell: `w["b"].state[1, "b"]` gives its state, why, and where it
came from (`("p[1].temp",)`); `w["b"].state.where("failed")` lists every
cell in a state, with why and where from. Shown at the prompt, the state
prints its step state, why, and the first rows of its grid.

**Cell states:** `known`, `absent` (a gap, never shown as a value),
`pending`, `failed` (its call raised: the error is its reason), `blocked`
(an input cell failed: "input 'b' failed (f)"), `maybe`, `invalid`.

## 5. How a step's state is decided

Read in this order, every time it is asked:

1. **Empty** (`w["e"] = None`): `staged`, holding one cell `"empty"` (model.md §8).
2. **A data step:** `completed`; `invalid` (RW1) while its table is only in
   memory.
3. **An input is invalid:** `invalid`, "input 'f' is invalid" (RI1). It
   can't run, and running it runs nothing.
4. **Its own expression can't work** (its plan has problems, a resource
   can't be built, it reads a table only in memory): `invalid`, each
   problem named with its fix.
5. **A refusal found by running** (a join's repeated key, JN9): `invalid`,
   kept under the run key it was found for, until the step or an input
   changes.
6. **The store holds its current run key:** read off its cells, `failed`
   when any failed or is blocked ("1 of 3 cells blocked: input 'b' failed
   (f)"), else `completed`.
7. **An older output exists:** `stale`, and why: the step changed, its tool
   changed, an input's data changed, a file changed, the last run was
   cancelled.
8. **Otherwise:** `staged`.

The **run key** is a hash of what the step is (its name, canonical text with
picks held by row id, its tool's code, the resources it reads, its inputs'
spec ids) and what it read (each input's data version, each file's content
hash). Same key, same output: it never runs twice.

## 6. Giving a step its definition

| Written | Makes |
|---|---|
| `w["f"] = to_f[mod.map()](w["p"]["temp"])` | a step with that expression, staged; the shorthand opened, its choices said |
| `w["f"] = "to_f[mod.map()](wf['p']['temp'])"` | the same, from text (what the UI sends) |
| `w["p"] = df` | a data step: written into its text when small (`core.load_table(data=…)`), else saved to a file |
| `w["e"] = None` | the empty step |
| `w["g"] = w["p"][0:2]["temp"]` | **a linked copy** (blocks.md §1): `core.take[mod.calls.once()](table=wf["p"][0:2]["temp"])`, said: "g ← the cells of wf["p"][0:2]["temp"]: a linked copy (core.take), following them; to copy its recipe instead: w['p'].recipe.expression". When `p` changes, `g` follows on its next run |
| `w["g"] = w["f"].recipe.expression` | a copy of `f`'s recipe |

## 7. Where everything lives, and what is never kept

```
w["f"]  (holds nothing: reads when asked)
  │
  ├─ the recipe ───── the workflow: name, order, expression, what was said, the log
  │                    staged state from the types alone (D34)
  │
  └─ the outputs ──── the kernel's store, by run key: data, the state table, lineage
                       a refusal found by running, by run key
```

**What the handle reads through:** the workflow's own kernel once it has
one (`.run()` makes it, D31); before that, the workflow's viewer, which
reads the staged state from the types alone. So asking `.state`, `.data`
or `.text` never makes a kernel or runs anything (D34): a workflow built
and never run has `.state` (staged, its plan) and `.data` `None`.

**Never kept:** the step state (decided each time, §5), the grid and counts
(built for the selection asked about), the handle itself. So nothing can
disagree with the recipe or the outputs.

**At scale:** the grid is built for the selection you ask about, so narrow
first, `w["f"][0:100].state`. Storing the state table compressed (only
where problems start, ranges, each reason once) is planned
([cleanup.md](cleanup.md)).

## 8. What it rests on

D10 (staging is assigning), D31 (the handle), D32 (the handle is a pick of
its workflow; `wf` is the workflow it lands in; isolated), D33/D37 (one
workflow per kernel, the kernel its parent), D34 (the staged state is the
workflow's), blocks.md §1 (a pick is an address; a pick assigned as a step
is a linked copy), model.md §8 (step states; the empty step is staged),
cleanup.md Q3 (blocked makes a step failed) and Q9 (`.state`), and the
cleanup items it closed: X9, X10, X12, X17–X24.
