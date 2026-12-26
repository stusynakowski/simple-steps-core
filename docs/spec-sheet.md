# Spec sheet: what simple-steps-core 2.0 does

*As of 2026-12-23, `core-handover` (2.0.0a5).
Every ✓ was run; · is decided and planned; — is not planned yet. The
checks that keep this true: `scripts/reference_probe.py` (54 names),
`scripts/capabilities.py` (21), `scripts/model_check.py` (42 claims),
`scripts/examples.py` (every example and scenario), 2378 tests.*

The model in one breath: a **kernel** holds one **workflow** of named,
ordered **steps**. A step is **data** (values you typed or loaded) or
**computed** (one expression, `tool[modifiers](arguments)`, valid Python).
Each step has a **status** and a **sheet** of **cells**, and every cell
knows its value or why it has none. Nothing runs until asked, and then only
what changed.

## 1. Making steps

| | Spelling | |
|---|---|---|
| ✓ a table | `w["p"] = df` | small tables live in the step's text; dates, big tables in a file (the kernel's scratch folder until saved, D78) |
| ✓ a column | `w["s"] = df["n"]` | a one-column table, named by the Series (D79) |
| ✓ one value kept whole | `w["c"] = cell(v)` | a Series, a table, a list, as one cell; saves and loads (D79) |
| ✓ one plain value | `w["c"] = 5` | one cell |
| ✓ an empty step | `w["e"] = None` | a 1×1 sheet, `"empty"`, staged |
| ✓ a file | `load_table(path=…)` | CSV, TSV, Parquet, JSON, Excel (a sheet, or all as cells), patterns |
| ✓ a computed step | `w["d"] = double[mod.map()](wf["p"]["temp"])` | from Python or the same text as a string |
| ✓ a step refused, kept | any step core can't accept | kept as written, `invalid`, its problem and fix (D52); never raised |
| ✓ a plain call refused | `w["t"] = three(wf["p"])` | raised at once, naming `[mod.map()]` / `[mod.pipe()]` (D78) |
| ✓ a linked copy | `w["g"] = w["p"][0:2]["temp"]` | `core.take`, said |
| ✓ tools | `@simple_step_tool` | docs from the docstring, choices from `Literal`/`Enum`, ranges from `Annotated`, `extras` namespaced and never hashed, `ui=`/`panel=` carried |

**References** (`wf[...]`): a step `wf["p"]`, a column `["temp"]`, rows
`[1]`, `[0:2]`, `[[0, 2]]`, a key `[key(…)]`, a condition
`[cols["temp"] > 15]`. A row number follows its row; a range means the
positions now. A column renamed upstream rewrites the readers' text.

## 2. Shorthands (how a tool is called)

| | Shorthand | Calls | Gives |
|---|---|---|---|
| ✓ | `mod.map()` | once per row | one value per row |
| ✓ | `mod.filter()` | once per row (a yes/no tool) | the rows it keeps |
| ✓ | `mod.expand()` | once per row | each item of a list its own row |
| ✓ | `mod.widen()` | once per row | each key of a dict its own column |
| ✓ | `mod.assign()` | once per row | the input with a new column |
| ✓ | `mod.pipe()` | once, the whole table | its table; a value declared `-> float` lands in one cell (D78) |
| ✓ | `mod.source()` | once, no inputs | its table, or one cell for a declared value (D59) |
| ✓ | `mod.collapse(by=…)` | once per group | one row per group |
| ✓ | `mod.fold(initial=…, by=…)` | row by row, carrying `acc` | running results (D73) |
| ✓ | `mod.transform(by=…)` / `rolling(n)` / `expanding()` | once per row, over its group or window | one value per row |
| ✓ | `mod.sweep(x=[…], y=[…])` | once per combination | one row per combination |
| ✓ | `mod.auto()` | chosen from the types | said |

**On how a call runs:** ✓ `mod.retry(times=…)`, ✓ `mod.try_except()` (the
error kept in its cell, the step completes with a warning, D72), ✓
`mod.breaker(…)`, ✓ `mod.expect(rows=…, columns=…)`, ✓ `mod.cast(temp="float")` (in a tool's brackets),
✓ `mod.name("t2")`; · `mod.timeout(seconds=…)` (its own process, D82; next).

**Tables without a tool:** ✓ `mod.select(columns=[…])`, `mod.drop(columns=[…])`,
`mod.sort(by=…)`, `mod.distinct(columns=[…])`, `mod.rename(columns={…})`,
`mod.pack(columns=[…], name=…)`, `mod.slice(start=, stop=)`; ✓ `join(…, on=…)`
(a repeated key refused, JN9), `zip_` (rows from one origin, else refused saying how), `cross`, `stack`, `pivot(…, index=,
columns=, values=)`, `melt` / `unpivot(…, keep=, names_to=, values_to=)`,
`fill(…, columns=, direction=)`, `copy`.

**Checked before anything runs:** a column that doesn't exist, a step that
doesn't exist or comes later, a cycle, a gap into a parameter that isn't
`Optional`, a whole float into an `int` (D68; 3.5 fails, never rounded), an
argument hiding a column (D72), a column named like a defaulted parameter
(R6), too many by position (R8). Each said, with its fix.

## 3. Running

| | Spelling | |
|---|---|---|
| ✓ run one step | `w["f"].run()` | what it reads first; returns its status |
| ✓ run everything | `w.run()` | in order, carrying on past a failure (D50) |
| ✓ only what changed | (always) | a call is made only for new or changed arguments: append a row, 1 call; edit a cell, 1 call (D58) |
| ✓ only the failed cells | `w["f"].run(only="failed")`, `w.run(only="failed")` | failed, caught and blocked cells again, the rest kept; readers stale (D77) |
| ✓ call again anyway | `w["f"].refresh()` | a world that changed (an API, a file replaced) |
| ✓ forget outputs | `w["f"].clear()`, `w.clear()` | staged again, undoable |
| ✓ start again | `k.restart()` | every expression kept, every output dropped (D76) |
| ✓ a section | `w.sections["s"].run()` | its steps only; inputs outside read as they are |
| ✓ in the background | `job = w.run(wait=False)`, `w["f"].run(wait=False)` | a job at once: `.state`, `.progress`, `.wait()`, `.cancel()`; `k.jobs`; one run at a time (D82) |
| ✓ hear it | `k.subscribe(fn, json=False)` | pushed: `JobStarted`, `CellsFilled`, `StatusChanged`, `JobEnded` |
| ✓ stop it | `k.cancel(job)`, `k.cancel()` | between calls; the cells done kept, the rest called on the next run |
| ✓ type while it runs | (always) | edits never wait; a run that read the old value ends stale |

**Statuses:** `staged` (not run), `completed`, `failed` (a cell failed or
is blocked, the commonest reason said: *"1 of 3 cells failed: ValueError…"*),
`stale` (and why: the step, its tool, an input, a file changed), `invalid`
(can't run, each problem with its fix). A failure stays in its cell and flows
downstream as *blocked*, row by row; the rest computes.

## 4. Reading

✓ `w["f"].status` (`.why`, `.problems`, `.warnings`) · `w["f"].expression`
(`.text`, `.written`, `.said`, `.reads`) · `w["f"].data.sheet` (values and
markers: failed, blocked, gap, pending) · `.data.cell(r, c)` (value, state,
why, the call, the cells it came from) · `.data.where(state="failed")` ·
`.data.came_from` / `.used_by` · `.data.ledger` (runs, calls, cells, history)
· cell types and summaries (`"64×64 RGB image"`, `"bar chart · 1 trace"`,
`Kernel(cell_types=[…])`, M11) · `w.history`, `w.version`.

## 5. Changing

✓ set a cell where you see it: `w["p"][1]["temp"] = 30.0` (data steps only;
a computed cell refused, naming the fix; a value its column's type can't hold
refused plainly, D75, D78) · `w.edit(name, lambda t: …)` (insert, delete,
reorder rows; add, drop, rename columns; ids kept) · `w.insert`, `w.move`,
`w.rename` (readers rewritten, nothing re-run, D46), `w.remove` (refused while
read, `force=True`) · **`k.undo()` / `k.redo()`: the last thing done anywhere, as Ctrl-Z**
(a cell, a run, a step added; one message or call is one undo, D80); `undo` /
`redo` per step and the workflow's own (`undo_limit`, D49, D57) · pasted
rows line up by column name · notes on steps and the workflow · sections: `w.section(name, first=,
last=)`, `unsection`, `rename_section`.

## 6. Resources

✓ `@simple_step_resource` types; `w.define("db", ClinicalDB, **settings)`;
secrets by name, `env("KEY")`, never in the text; ready-made `Loaded(…)`;
methods as tools, `res["db"].query[mod.map()](…)`; built on first use.

## 7. Keeping it

✓ `k.save(folder)` / `Kernel.load(folder)`: exact values, ids, states and
lineage, nothing re-run · `Kernel(folder=…)`: written as it goes, in the
background (`k.flush()` waits); `Kernel.open(folder, tools=…)` carries on
(D74) · big cells (images, charts, anything over 1 MB) on disk as handles,
read when a call needs them · tables in cells saved as Parquet (D79) · a
reload is the session as it is now, its undo gone (D76).

## 8. For the agent

✓ `k.catalog.describe()` (every tool: summary, doc, parameters) ·
`w.check(text)`: one step checked, nothing recorded · `w.check_proposal(steps,
remove)`: several steps and removals in their final order, a removal leaving a
reader said (CP1–CP5).

## 9. For the app: `k.handle(message)`

✓ JSON messages by step id, each change on a version (an older one
`Refused`); each field the type the schema says, or `MessageError` (D81);
after any change `Done.statuses` has every step's status; what core chose
(`said`) in the Snapshot and `Checked`; every reply strict JSON (an infinity or
a whole number past 2**53 as `{"kind": "number", "text"}`); a generated JSON
Schema; the contract version the app pins.

- **Read:** `Snapshot`, `GetStatus`, `GetSheet`, `GetCell`, `Describe`, `Check`, `CheckProposal`
- **Change:** `SetExpression`, `AddStep`, `RemoveStep`, `RenameStep`, `MoveStep`, `SetCell`, `SetNotes`, `DefineResource`, `Undo`, `Redo` (no step: the last thing done anywhere; `only: "workflow"`: the workflow's own)
- **Run:** `Run {target, only, wait}` (`wait: false`: `Queued {job}`, events pushed), `Cancel {job}`, `Refresh`, `Clear`, `Restart`, `RunSection`
- **Sections:** `SetSection`, `RemoveSection`, `RenameSection`
- **Events** (to `k.subscribe`): `JobStarted`, `CellsFilled`, `StatusChanged`, `JobEnded`
- **Replies:** `Queued`, `Done`, `Refused`, `StatusOf`, `SnapshotOf`, `Sheet`, `CellOf`, `Description`, `Checked`, `CheckedProposal`

The app's examples are core's (`simple_steps_core.examples`, 20 workflows,
574 tool-and-verb combinations swept), each with its recorded answer, and five
scenarios (data entry, sections, rename, agent proposal, reload) to replay
through the app.

## 10. Not yet

| | What | When |
|---|---|---|
| · | `mod.timeout` (its own process, D82) | phase 7, next |
| · | `mod.label(…)`; `.to_dict()`, `.to_frame()`, `.each()`; a plain call as a step (X1); shape × type checks (pieces 2–3); unknown columns shown (piece 7) | the grammar items, after the model is airtight (each named with the owner first) |
| · | lazy runs remembering calls across a reload; byte budgets (MQ1–MQ7) | after the MVP |
| · | each step owning its history; values by id (pieces 9–10) | after the MVP |
| · | the old engine leaves; `2.0.0` | phases 8–9 |
