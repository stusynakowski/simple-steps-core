# Roadmap: a new instruction set

> **2026-11-23, for the owner; brought up to date 2026-11-29.** The plan from the expression grammar to a
> built core. It replaces the pile of pieces in [blocks.md](blocks.md)
> §6. Each piece is small, and each behaviour is confirmed with the owner
> before it lands (CLAUDE.md).

## Start here (a new session, 2026-12-01)

**Start with three pages:** the model and its words, **[step.md](../../design/expression-grammar/step.md)**; how a
tool meets a grid, **[rules.md](../../design/expression-grammar/rules.md)** §0; the one order of work,
**[plan.md](../../design/expression-grammar/plan.md)**.

**Now (owner, 2026-12-01): the cleanup, before phase 6.** The
contradictions in expressions and state, found by running, each with a
probe (`scripts/contradictions.py`, OPEN/DONE), its fix and the owner's
questions: **[cleanup.md](../../design/expression-grammar/cleanup.md)**. The rules the fixes bring core in
line with, grid to grid and unit by unit: **[rules.md](../../design/expression-grammar/rules.md)**. The step
object, what `w["f"]` is and how it works: **[step.md](../../design/expression-grammar/step.md)** (D39).

**The one-line state:** the new core (phase 3) is **built**; phase 4, the
shorthand map, is **done** (every shorthand mapped, the methods on picks
built, the round-trip property green). Next: the app's surface on the new
core (step 2 below): **its order of work is [app-surface.md §10](../../design/expression-grammar/app-surface.md)**,
the owner's decisions D0–D13 in its §9; what the app is told is
[core-asks/142-review.md](../../design/core-asks/142-review.md). Today's engine is untouched and still what the app
runs on. Branch `core-handover`, every check green (1834 tests passed, 6
known failures; core asks 36/39; the core-asks probe 85/85).

### Where the new core is

`src/simple_steps_core/canonical/`, beside today's engine; tests in
`tests/canonical/` (about 290, with ~20 properties). By module:

| Module | What it is |
|---|---|
| `components.py` | the five components as values: `Tool`, `mod.input/calls/run/output`, `Pick`, `Literal`, `Resource`, `Group`, `Window(n, by)`, `Key(of, read)`, `Expression`; `core.<name>` |
| `text.py` | the one canonical text: `to_text`, `from_text` (Python's `ast`, never run) |
| `conditions.py` | the **expression conditions** an expression meets on its own (`check`): R…, RF1–RF10 |
| `types.py` | core's column types over pandas: `Schema`, `Column`, `Rows`, `schema_of`, `conforms`, `fits`, `may_fit`, `GAP` |
| `plan.py` | the plan, stated from the types before the run (foundation 4) |
| `run.py` | running: cell states, lineage per cell, the run loop's `Cancel` and `Event` (hook 5), lookups, spreads, `convert` |
| `table.py` | `Table`: pandas data, every cell's id (table, row, column), the sparse state table, `Lineage`; `hold`/`resolve` (foundation 3, identity.md) |
| `rows.py` | **row conditions** (`cols["x"] > 1`, `row["p"]`, through lineage) |
| `core_tools.py` | `core.take` (sort, distinct, sample+seed, undecided) |
| `combines.py` | append, align, join, cross; `relate` (foundation 2) |
| `steps.py` | rename, convert, nest, unnest, pivot, unpivot, fill |
| `percolumn.py`, `sweep.py` | one call per column; one call per combination |
| `kernel.py` | the kernel: workflow + store, every state read off them (foundation 1); swappable store (hook 6) |
| `saving.py`, `loading.py` | a session as a folder (saving.md §9); `core.load_table` |
| `surface.py` | **phase 4**: the resolver (R1–R8), the shorthands, the methods on picks |
| `cells.py` | core's cell tools: `identity`, `gather`, `total`, `mean`, `min`, `max`, `count`, `rank`, `shift` |

### What's next, in the order agreed (owner, 2026-11-30)

1. **Finish the shorthand map** (phase 4). **Its "done when" is a test**
   (2026-11-30, `tests/canonical/test_surface_roundtrip.py`): every decided
   spelling, with generated arguments, opens into one canonical expression
   that meets the conditions and whose text reads back the same (with the
   steps a method adds), or is refused naming a known condition. Built: `map`, `filter`,
   `expand`, `collapse`, `assign` (was `group`), `pipe` (was `table`),
   `source`, `sweep`, the wrappers, the table verbs, the combines,
   `load_table`; and (owner, 2026-12-01: "yes") `mod.transform(by=)`,
   `mod.rolling(n, by=)` (n rows counting this one, as pandas:
   `window(n-1)`), `mod.expanding(by=)`, `pivot(…)`, `melt(…)` and
   `unpivot(…)`, `fill(…)`, and **`auto`** (today's rules from the
   signature; a fold refused, "a single row" dropped), and **`copy(wf["f"],
   rows_in="p")`** (2026-12-01: `core.take(lineage=["p"])`, a column
   `p_row`; take.md TK28, TK29). **Every shorthand is mapped: phase 4 is
   done**, its done-when the round-trip property.
   **Methods on
   picks are part of phase 4** (owner, 2026-11-30: "pick needs to work");
   two kinds (grammar.md §5):
   - **an input modifier for that argument**: **built** (2026-11-30):
     `wf["p"]["y"].tolist()`, `.tolist(by="k")`, `.tolist(window=n)` open
     into `mod.input.nest("ys", over="all" | group(by=…) | window(n-1))`
     (n rows counting this one, as pandas; said), checked against pandas.
   - **a column computed from the pick** (pandas-style): **built as a
     step of its own** (2026-11-30): `.sum`, `.mean`, `.min`, `.max`,
     `.count` (one row, or one per group), `.cumsum`, `.rank`, `.shift`
     (the pick's rows), each opening into one of core's cell tools
     (`canonical/cells.py`) at a scope (shorthands.md). **As an
     argument, built for the aggregates** (2026-11-30): a step of its own
     named `<step>__<parameter>` (owner: "s__sum"), read as one fixed cell
     or looked up on its group's key; `cumsum`, `rank`, `shift`, read row
     by row (R17 (a), owner: "a) is fine": a step whose rows are the call's
     one to one, `Schema.rows_of`), loosened to "every row the call goes over has
     exactly one row there" (owner: "yes, build it"; `Schema.rows_from`: a
     filter's or an expand's rows read the step they came from). **Methods
     on picks are built.**
     **Decided**: a total of nothing is 0, so `cumsum` differs from pandas
     at a gap's row and on a window of only gaps (said).
   **Decided** (owner, 2026-11-30): the list `.tolist`, `.sum`, `.mean`,
   `.min`, `.max`, `.count`, `.cumsum`, `.rank`, `.shift`, pandas' names,
   each with `by=`, the cumulative ones `window=` ("those look like a good
   start"); a result stands as a step of its own and as an argument ("both
   are fine"); in the table's current order, as windows ("yes").
2. **The app's surface on the new core**, gated by **the core-asks probe
   ported to it**: the view the app reads (`k.view`), a cell's recipe and
   `run_cell`, `clear`, media (images, Plotly figures). **Its design:
   [app-surface.md](../../design/expression-grammar/app-surface.md)** (owner, 2026-12-01): one library for
   the UI, a Python session and a script; the app pulls core's reader
   (shorthand and longhand, `read(text) == eval(text)`); staging in the
   browser, the rest on the server; many kernels, each versioned; the
   order of work in its §10, which folds in the app's asks M1–M14
   (`core-handover/app_to_core.md`, 016) with the owner's decisions D1–D9
   (2026-12-01, its §9); sections: [sections.md](../../design/expression-grammar/sections.md). **Built**:
   `wf` and `res` in Python, and `read(text, tools)` for shorthand and
   longhand, `read(text) == eval(text)` a property (2026-12-01). **Next**:
   `lang` and `engine` apart (M1).
3. **Phase 5's execution features**: a worker for `time_limit` and `pace`
   beyond one call at a time, a call's own progress (now refused, RN0).
4. **Phase 6, the switch**, as 2.0, all at once, when the probe passes.

### How the work is done (the owner's way, and what this build learned)

- Small pieces; each: a test that fails first, the code, **every check**
  (`scripts/sweep.py`), the docs (the primitive's page, this roadmap),
  commit and push. Behaviour and naming are the owner's: **names come
  before building**; ask, recommend one, then build. A rule found while
  building is recorded as **proposed** until the owner confirms.
- **Never silent**: anything that can't be done exactly is refused naming
  its condition and the fix, or said in the warnings. Never guessed.
- **Properties**: each piece has one, run normally at 100 examples;
  `STRESS=2000` runs 500, `STRESS=20000` 20,000 (do that once per piece).
  They have found most of the real bugs. A property must also exercise the
  happy path (a generator of *valid* cases), or it only tests refusals.
- **Oracles**: compare with pandas where pandas is right (merge, explode,
  melt, pivot, ffill, cumsum, rolling, agg), and with **today's engine**
  for every shorthand it already has (`tests/canonical/test_surface*.py`).
- Gotchas: a test file in `tests/canonical/` may not share a name with one
  in `tests/unit/` (pytest imports by bare name: `test_canonical_kernel.py`,
  `test_canonical_saving.py`). `scripts/sweep.py` can run past 10 minutes:
  run it in the background. Today's engine reserves tool names like
  `total`.

### Open with the owner

**2026-12-01:** the owner said yes to branch `phase4-proposed`'s three
(transform, rolling, expanding; pivot, melt, unpivot, fill; auto), merged
into `core-handover`, and (read as yes) to `copy`'s design (step 1).

- *Settled 2026-12-01 (app-surface.md D18–D22): the run defaults and the
  phase 3–4 choices below.* The **run defaults** listed 2026-11-29, treated as accepted: `keep_if` on
  a failed test keeps the row's values with every cell marked failed; a
  gap in a group-by column is its own group; a list unnested into columns
  names them `var0`, `var1`, …
- Choices made in phase 3–4 the owner hasn't reviewed one by one:
  `each_column()` takes no argument (the pick's columns); a sweep names the
  parameters it sweeps; a spread's errors fail the row; a step reading a
  file has the file's size and change time in its spec.

## The decisions it rests on

*Owner, 2026-11-23:* "I'm fine if the syntax breaks (it was already broken
anyway), like making a new instruction set (clean slate), but use as
inspiration what we have now. I really want to get it right. Now we don't
need any migration. Some things we might keep, but some things we might
want to just throw out. We should keep what we like, toss what we don't
and what certainly causes problems." And: "canonical names matter, and
primitives' names matter most."

| Decision | So |
|---|---|
| **a clean slate** | today's syntax doesn't have to keep working; it is inspiration, not a constraint |
| **no migration** | old saved sessions aren't carried over |
| **keep what we like, toss the rest** | an inventory, reviewed by the owner (below) |
| **names matter most** | naming comes **before** building, not last |

**Tests** (owner, 2026-11-23): "keep the tests for now, see where we land,
but expect the tests themselves to change drastically." Today's tests stay
and stay green while today's code is worked on (phase 2); the new set
brings its own (phase 3), and the old ones change or go with what they test
when it is switched over (phase 6). CLAUDE.md is unchanged.

*Owner, 2026-11-29*, answering the four open questions:

| Question | Decided | So |
|---|---|---|
| phase 3: a layer compiling to today's engine, or a full rewrite | **"full rewrite"** | the canonical core is built new, underneath too; today's engine is the reference its behaviour is checked against, not its base |
| when the app moves | **"all at once; this will be a full version change"** | one switch at phase 6, as **2.0**; the old syntax isn't kept beside the new |
| a release for phase 2's fixes | (follows) no interim **1.0.x**; they reach the app in 2.0 | read from "a full version change"; to be confirmed |
| phase 5's first feature | **"progress and cancel are still there"** | execution's progress and cancel (the app's K23) come first in phase 5 |
| how a row keeps its identity (asked 2026-11-29) | **"yes make sure cell identity is defined in the core change"**; the owner's idea: identity tied to the cells, in the state table | [identity.md](../../design/expression-grammar/identity.md): a cell id is its row id and column id, held with its state and lineage; picks of particular rows follow them; a replaced table matched by a declared key, else its picks re-apply their row numbers and say so |
| the proposed items on the primitives' pages and conditions.md (asked 2026-11-29) | **"accept all proposed items as written"** | 21 on take.md, joins.md, convert.md, nest.md, widen.md, expand.md, and conditions.md's RF1–RF10 and RP0–RP6, decided as written |
| what the new core's tables sit on (asked 2026-11-29) | **"pandas underneath"** | the data stays pandas (users' tools take and give `DataFrame`s; saving to Parquet works); the plan reasons in **core's own column types** on top, so pandas' quirks (an int column turned float, `NaN` as a gap) stay out of the rules |

**Extensions, later**: writing to databases or files, streaming, work
across machines, charts beyond a figure in a cell (closure.md §1): outside
the first closed core, added after it.

**Bugs in today's code:** the binding bugs (A4, H3's case b, G2) are
replaced by the new set's binding (by keyword; conditions.md R1–R8), so
they are **not patched**. The **data layer's** silent losses (F1, F2, I1,
I2) live under any instruction set, so they **are fixed**, in today's code.

## The phases

| Phase | What | Done when |
|---|---|---|
| **0. Consolidate** | this roadmap; blocks.md trimmed to its evidence (runs, findings, freezing, iterables, moves), the superseded parts cut to a short "how we got here"; the keep/toss inventory (below) reviewed; a note to the app (015) on the direction | the owner has reviewed the inventory |
| **1. Names** | the primitives' names first (decided 2026-11-23: take, nest, unnest, combine, convert, rename, pivot, unpivot, fill; names.md), then the canonical form's (the classes, the modifiers, the scopes, the levels); one naming page, candidates and reasons, the owner deciding each | every name in canonical.md is decided |
| **1b. The shorthand map** | once the primitives and their conditions are solid: **every current modifier and combine** (`map`, `filter`, `group`, `expand`, `collapse`, `table`, `sweep`, `source`, `select`, `drop`, `slice`, `sort`, `distinct`, `rename`, `copy`, `widen`, `pack`, `name`, `cast`, `expect`, `retry`, `timeout`, `breaker`, `try_except`, `auto`; `join`, `zip_`, `stack`) written as **how it is built from the primitives** in the canonical form, or marked tossed (owner, 2026-11-23: "after the solid primitives and conditions on them, I will want a mapping between the current shorthand modifiers and how they are built from primitives"). primitives.md §5 is its start | every current modifier is mapped or tossed |
| **2. The data layer's silent losses** | **Done** (2026-11-25 … 29, one commit each, `2e7358a` … `93b3c3c` and E2's): F1 (a gap in data given is absent), F2 (a column keeps its dtype), I2 (expand never loses a row: a placeholder for no item, expand.md §A.1), I1 and widen's opening (widen.md U3–U5, U7, U11, U13), widen's names (U2, U5, U6, U12, U15–U20, U29), column names (tidy.md C2, C3; and names made one by making them text suffixed, owner 2026-11-29, core-asks L21b changed with it), convert's losses (CF1, CF2, CV6, CV9, CV12), take's (TK9, TK12, TF1), combine's (JF1, JF2), E2 (a record under expand opens by field, expand.md V3). NS9 (a gap packed is a missing key: held since F1, pinned by a test). **Moved to phase 3** (owner, 2026-11-29): NS10 (a tool sees `None` in the marker's slot), the "can be None" check, the widen recipe's formula | each has its test, every check green |
| **3. The canonical core** | the new instruction set built: the five components as objects, the parser and the printer (one canonical text, printed back exactly), the resolver (written, implied, convention: grammar.md §1), the conditions (conditions.md) each with its problem text; tests written for it, and a property test that generates expressions from the grammar: each runs, or is refused naming its condition . **A full rewrite** (owner, 2026-11-29), today's engine the reference it is checked against. **Its foundations** (owner, 2026-11-29: "yes to all"; observations.md F1–F5, the old plan's P2–P4): (1) **states read off the stored results**, never flags (`stale_reason`, `read_stale`, `edited` go; model.md §8.1, SM); (2) **one answer to how two steps' rows relate**, replacing today's five helpers (H2); (3) **picks held by row identity from the source up**, so provenance has no hidden condition (H4; fixes W9, W18); (4) **the plan and the run from one path**: each primitive states its output from the types, and the run is checked against that statement (F5). **Hooks for phase 5**, designed now, filled later: (5) a run loop that reports each cell and checks for cancel between cells (K23, K14, K15); (6) the results store as a swappable part, media by content hash (K16, R7); (7) lineage per cell (K28b). Also NS10 and phase 2's two small gaps | every condition decided and tested; foundations 1–4 hold, each with its test; hooks 5–7 in the design |
| **4. The surface** | shorthands mapped into the canonical form, each opening into it exactly (presets; methods on picks; `auto`, writing the most likely and saying why). A spelling has no behaviour of its own (the principle, README.md): each is tested only for opening into the right combination of primitives | every shorthand round-trips |
| **5. What's new** | a locale-aware reading method, and data formats for structures as text (convert.md §E); pivot, fill, one call per column (in scope: closure.md §4); recursive expansion as a layer on widen and expand (widen.md, expand.md, *Later*); the outputs gathered into one list, a group as a table, unnesting a table cell (nest.md §E); `key(…, read=…)` (nest.md §A.1); opening a 1-D array like a list (expand.md, *Later*); the scopes of nesting (`"group"`, `group(by=…)`, `"all"`, `window(n)`); landing on every row of a group; execution's primitives at their levels (time limit, progress, on failure, cancel, pace: the app's K23); freezing; `k.block`, `k.accepts`, `k.fits` | each confirmed |
| **6. Switch over** | the new set replaces the old; model.md's words; the app's update guide (the app moves to the new set; no sessions carried over) | the app runs on it |

Open questions that don't block a phase are settled when their phase
reaches them (grammar.md §8, conditions.md's proposed conditions,
primitives.md §6, canonical.md §7).

## Keep, toss: a first inventory, for the owner to edit

**Proposed keep** (works, and fits the grammar):

| Keep | Why |
|---|---|
| the kernel, steps, the workflow; a step's name | the frame everything sits in |
| picks, `wf["p"][rows][columns]`, as live addresses | solid (grammar.md §0); they follow their rows (blocks.md §1) |
| row ids underneath, row numbers shown, lineage | how a pick follows its row, and how a cell traces back |
| cell states (absent, known, pending, failed, blocked, …) and step states | what the user sees of a run |
| staging: a plan before anything runs | "know what you get before you run it" |
| staleness, and reusing a kept output when nothing changed | slow work isn't redone |
| saving (a folder per step), spilling bulky cells to disk | works, and exact (blocks.md §2) |
| a cell's recipe (`formula`, `by_value`), `k.run_cell`, `k.clear` | built 2026-11-20, and they fit |
| the catalog: tools with type hints, resources with secrets | the source of the conventions |
| problems and warnings as objects | the conditions' messages |

**Proposed toss** (causes problems, or the grammar replaces it):

| Toss | Why |
|---|---|
| the verbs **as they are built today**: each its own mechanism, mixing call, input and output (primitives.md §5) | the verbs themselves are kept as **shorthands, rebuilt on the primitives**: consolidating several primitives across components into one verb is the point (owner, 2026-11-23). Which are worth it: [shorthands.md](shorthands.md) |
| modifier order as written deciding meaning | O1: `[retry, map]` retries nothing |
| binding by position across a block, by a column's type, and a default silently beating a same-named column | A4, H3 case b, G2: guesses beyond a reasonable doubt |
| conversions decided at the call from the parameter's type (`_CONVERTS`) | A6, A7: the parameter's type chose the level |
| several spellings of one primitive **each with its own code** (five for "take rows" today) | they drift apart. The spellings are kept (people write the same thing differently: owner, 2026-11-23), each **defined only by its mapping** to the canonical form (shorthands.md) |
| `auto` deciding from the data at run (`compile_operation`'s run-time `auto`) | a step's meaning must be fixed when declared |
| the names `group` and `table` for those verbs | the ideas kept, renamed: they clash with "group" and "table" (shorthands.md) |

**`sweep`, `source`, `expect`, `breaker`:** proposed kept, in shorthands.md
(`breaker` as execution's "stop after n failures", per step).

## Build log: phase 3 and 4

### The notes, as each piece landed (2026-11-29 … 30)

**Where it stands:** the design is complete and decided: README.md, then
grammar.md, primitives.md, conditions.md, canonical.md, names.md, and one
page per primitive (widen.md, expand.md, nest.md, joins.md, take.md,
convert.md, pivot-fill-columns.md), tidy.md, closure.md. **Phase 0 and 1
done; phase 1b drafted (shorthands.md); phase 2 mostly done** (commits
`2e7358a` … `93b3c3c` and E2's, each with its tests, every check, and the
500-example stress run).

**Phase 2 is done.** Its last three moved to the new core (owner,
2026-11-29: "agree on both"), since phase 3 is a rewrite: NS10 (a gap
nested into a list is core's marker; **a tool sees `None`** in its slot;
expand gives it back absent; a strict xfail in tests/unit/test_pack_gaps.py
records it), the "can be None" check for a parameter bound by convention to
the value column, and the widen recipe's formula naming a column the input
doesn't have (blocks.md, from 015).

**Decided 2026-11-29** (below, *The decisions it rests on*): phase 3 is a
**full rewrite**; the app moves **all at once**, as a **new major version**
(2.0), so no interim 1.0.x release; **progress and cancel** (the app's K23)
stay phase 5's first feature.

**Phase 3, built so far** (in `src/simple_steps_core/canonical/`, beside
today's engine; tests in `tests/canonical/`): **the five components as
values** (2026-11-29): `Tool` (its signature from its type hints; `core.<name>`
for core's own), `mod.input` / `mod.calls` / `mod.run` / `mod.output` with
names.md's words, kept in that class order whatever order is typed (O1),
the order within a class kept; bindings by keyword only, each a `Pick`, a
`Literal` or a `Resource`; `Expression`. **The canonical text**
(2026-11-29, `canonical/text.py`): `to_text` writes the one text, on one
line; `from_text` reads text with Python's parser, never running it, and
refuses any other form naming what and where. They undo each other exactly,
a property test over generated expressions (100 examples; `STRESS=1` 500;
run once at 20,000); canonical.md §5's canonical examples print back
character for character. `1`, `1.0` and `True` are three expressions. Picks
for now: a row number, a range or a list of them, then a name or a list of
names. **The conditions on the expression alone** (2026-11-29,
`canonical/conditions.py`): `check(e)` gives every problem, each naming its
condition and the fix: R7, R14, R15, R15a, R18–R20, R25, R25b, R25c, and the
form's own RF1–RF10 (proposed, conditions.md). A property test: every
generated expression is valid or refused naming a known condition, never a
crash, and its text gives the same answer (run once at 20,000).
**Core's own column types over pandas** (2026-11-29,
`canonical/types.py`): a `Schema` of `Column`s (name, a Python type hint,
its certainty: declared, observed or unknown; whether it may have gaps) and
`Rows` (exact, or bounds); `schema_of(frame)` reads one off data, pandas'
quirks stopping there (an `int64` is an `int`, a `bool` never an `int`, an
`object` column the union of its values' types, `NaN`/`None`/`NA`/`NaT`
each a gap); `conforms(schema, frame)` names each way data differs from
its plan (foundation 4). A property test: any frame conforms to its own
schema (run once at 20,000). **The plan** (2026-11-29,
`canonical/plan.py`): `plan(e, inputs, step)` states a user's cell tool's
output schema from the types (each_row, each_group, once; place, keep_if,
unnest into rows or columns, rename, keep_input), with R11, R12, R17, R22,
R23, R26, C2 and the plan's own RP0–RP6 (proposed, conditions.md). Two
properties at 20,000: any expression is planned or refused, never a crash;
every expression valid as written is planned, its names unique. **Identity**
(2026-11-29, `canonical/table.py`, [identity.md](../../design/expression-grammar/identity.md)): a `Table`
holds pandas data, every cell's id (its table id, row id and column id) and
the sparse state table (state, reason, the cells it came from); each edit
gives a new table keeping every id it can (insert, delete, reorder, set,
rename, add, drop; replace matched by a declared key); `hold` and `resolve`
keep a pick of particular rows by row id and its columns by column id
(ID1 a row gone, ID2 a column gone, ID3 another table). A property: through
20,000 random edit sequences a held pick finds the same cell, or says its
row is gone. **Running** (2026-11-29, `canonical/run.py`): `run(e, inputs,
step)` plans, then runs on the plan's own working (one path), each cell's
state written (known; failed with its reason; blocked naming the input
cell; pending when cancelled; a returned `None` known, a gap absent), lineage
per cell kept compactly and exactly (`Lineage`: each output column's input
columns at a scope, each output row's input row or group; `came_from`), the
output checked against the plan (PL1). The run loop (hook 5): a `Cancel`
looked at before each call, an `Event` after each. `on_failure` retry,
default and stop_after; convert by convert.md's defaults; keep_if by TK12's.
A time limit, pace and a call's own progress refused until phase 5 (RN0). A
property at 20,000: every run of a generated valid expression, real tools on
generated tables, conforms to its plan, and its lineage names real cells (it
found a group's rows landing out of order, R20, and a zero-row grouping).
**A computed step's ids across reruns** (2026-11-29): each output row's row key (its input row, group key or item); a rerun given the previous output keeps their row ids and its columns' ids by name (identity.md §2); a property at 20,000 through random input edits. **A kernel** (2026-11-29, `canonical/kernel.py`; model.md §8.1, SM): the
workflow and a store of results by run key (spec id and the inputs' data
versions), and **every state read off the two**, no flags (foundation 1):
staged, completed, failed, stale with its reason ("input 'p''s data
changed", "the step changed", "its tool changed", "the last run was
cancelled"), invalid. `run(x)` makes x current, its inputs first. A spec id
holds a pick's rows by row id, so a sort upstream leaves it; a data step's
spec is its table id, its data in the run key. Picks follow their rows and
renamed columns, the text showing their numbers now. The store is a part
(hook 6: `get`, `put`, `latest`). Undo is free. The law L40c as a property
at 20,000: after any edits and runs, a fresh kernel with the same workflow
and store reaches the same states. **Conditions in picks** (2026-11-29, `canonical/rows.py`): `wf["p"][cols["age"] > 60]`, `&`, `|`, `~`, `.isin`, `row["p"]` of the step's own rows, as data never run; TK7, TK8 (refused when the type is known, else the step fails naming the value), TK9 (a gap: dropped and said), TK20 (lists and dicts: refused until `key(…, read=…)`); one form (`&` and `|` flattened); a condition's columns follow a rename by id. Lineage tests on another step's rows: later (RP0). **`core.take`** (2026-11-29): the pick, then `sort=`/`descending=`, then `distinct=`, `undecided=`; TK1–TK9, TK13–TK20, TK23–TK26 (take.md §G.1); a property at 20,000. **The combines** (2026-11-29, joins.md §F.1): append, align, join, cross, and lookup on a tool's input; JN1–JN22; lineage by side; `relate`, one answer to how two tables' rows relate (foundation 2); properties at 20,000 (join against `pandas.merge`). **The other table tools** (2026-11-29, `canonical/steps.py`, canonical.md §6.1): rename, convert, nest, unnest, pivot, unpivot, fill, each against its page and a pandas oracle; NS10's marker built (a nested gap is `GAP`, a tool sees `None`); a copied column keeps its dtype exactly. **Phase 3's rest** (2026-11-30): NS23 refused; `window(n=None, by=None)` (cumsum, grouped rolling, against pandas); seeded `sample=` (TK27); one call per column (PC1–PC7, against `agg`/`apply`/`rank`); one call per combination (a sweep, the swept parameters named); the spreads (`as_keywords`, `as_positions`); `key(…, read=…)` (nest.md §A.1; a key of lists refused with no reading); row tests on another step's rows, through lineage; saving a session as a folder (saving.md §9). **Phase 3 is built.** **Phase 4 begun** (2026-11-30, `canonical/surface.py`): the resolver (R1–R8: a step by position binds by name among the pick's columns, a column by position as Python's positions, R5 and R6 refused naming the fix, each choice said); `mod.map()`, `mod.filter()`, `mod.expand()`, `mod.collapse(by=…)`, each defined only by the canonical form it opens into, and run against today's engine as an oracle (a property). **The order after it** (owner, 2026-11-30): the rest of the shorthand map; then the app's surface on the new core (its view, a cell's recipe and `run_cell`, clear, media), gated by the core-asks probe ported to it; then phase 5's execution features; then the switch.

**How the owner works** (memory, and these pages): small pieces; a test
that fails before; every check (`scripts/sweep.py`); the stress run before a
behaviour change; docs (rules.md, the primitive's page, the roadmap);
commit and push. Behaviour changes confirmed first; where a convention
could go either way, a default and an argument for the other way; never
silent.
