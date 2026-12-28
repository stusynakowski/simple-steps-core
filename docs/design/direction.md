# Direction: how 2.0 gets built from here

*Owner, 2026-12-07. This is the one page to read before touching code. It
fits in one sitting. Everything else under docs/ is reference, opened only
when a piece below names it.*

## 0. Status, 2026-12-21 (read this first)

**Where we are, and the next step** (kept current after each piece; a new
session starts here). Target: **`2.0.0a1` by 12-31** (D69). Branches:
core `core-handover`, the app `core-2.0-a1` (pins core by commit; its
`main` stays on 1.x, v1.0.3). The owner is changing the app's UI on that
branch at the same time: commit only your own files there, never `git stash`.

| a1 item | State |
|---|---|
| D68 in 2.0 (a whole float reaches an int parameter as an int) | built `fee4ace` |
| D52 (a refused step kept, `invalid`; only non-Python raises) | built `d0dd470` |
| `k.handle` (D70: messages by id, versioned changes, `Run` synchronous, JSON Schema, contract `2.0.0a1`) | built `d02ad79`, `5d33287` |
| D71 (a 2.0 file says `"core": "2.0"`) | built `d017866`; the app's flag asks for it |
| The app: adapter over messages; `/api/workflow/sync` and `/api/run` with `core: "2.0"` go to 2.0 | built (app `896065f`); the UI must send the file's `core` on those two calls and keep it on save (the owner's side) |
| Robustness: every app example and test workflow in `simple_steps_core.examples` (20), all agree through the adapter; the switch sweep (574 switches, none raises) | built `38ba21c` |
| D72 (an argument hiding a column refused; `try_except()` = `on_failure(catch=True)`: the error stays in its cell, the step completes, warning) | built `22a2ef7` |
| Vocabulary checked against names.md, the glossary, rules.md (a fold's step isn't a *reducer*; `catch=`, `calls.fold` added to names.md) | `fae0c73` |
| Lazy runs (D51, D58, D60): a per-step memo in the kernel, handed to `run()`; a unit whose arguments are unchanged is reused, no call; failed or caught never reused; keyed on the tool's code and function, modifiers, literals, resource settings and the files read (not where picks point, D51); a clear or a refresh forgets it. A run's `calls` in its record and `ledger.runs`. `Clear`, `Refresh` messages | built (this session's commits after `fae0c73`). Append a row: 1 call per reading step; edit a cell: 1; insert above a pick: 0 |
| Scenarios: workflows changed over time, as `k.handle` messages with each stage's record and calls (`examples.scenarios()`, `play`, `compare_scenario`): first row then every row; the data grows and is updated; run again, it fetches more | built; the app replays them through its adapter |
| Folds (D65, D73: `mod.fold(initial=, by=)`, stored `mod.calls.fold(…)`; `collapse` with an `acc` tool and `auto` open into it): planned as `each_group`/`once`, called row by row carrying `acc`, each call through the memo (append a row: 1 call; an edit at row *i*: from *i* on). The app's waiting steps run: the bar chart, the film strip, orders' `collapse(by=, initial=0)` | built |
| Tag `2.0.0a1` | **tagged `v2.0.0a1`** (2026-12-21): every check green, the stress run (500 examples, 1.x's and core's property tests), version `2.0.0a1`, capabilities (16 ✓, 3 ✗ planned) in the tag message |
| The app on a1 (app `5846cb0`): 2.0 files open, edit, run and save through the routes the browser calls; all 20 examples checked through them (2026-12-22) | the owner's; asks A1, A2 in the app's 016 |
| A2: a rename keeps its readers (D46): the text you wrote says the new name (`wf["old"]`, its column, `row["old"]`), each reader and its readers stay completed, nothing called | built |
| A1: sections by message (owner, 2026-12-22): `SetSection {name, first, last}` (ids; a name again replaces it), `RemoveSection`, `RenameSection`, `RunSection {name}` (synchronous, every member's status); `SnapshotOf.sections` (`{name, steps, status, why, needs_run}`); the D71 file's `sections: {name: [step names]}`, read back by `examples.from_saved` | built |
| Check a whole proposal (owner, 2026-12-22): `w.check_proposal(steps, remove)`, `CheckProposal {steps: [{name, text}], remove: [ids]}` → `CheckedProposal {order, steps, problems, ok}`; the app's final order (a step that exists changes in place, a new one after the step listed before it); each read in that order; a removal leaving a reader said (CP5), with CP1–CP4 (a name twice, not a name, changed and removed, no such step); nothing recorded, nothing runs | built |
| Cell summaries (M11; owner, 2026-12-22: name and summary in core, the app keeps drawing; new fields, nothing changes shape): `canonical/cell_types.py`, `CellType(name, matches, summary)`, `Kernel(cell_types=[…])` ahead of the built-ins `image`, `chart`, `table`, `json`, `text`; the app's own texts (all 1,172 cells of the 20 examples agree with its `cell_types.py`; its `plotly` is core's `chart`); `Cell.cell_type`/`.summary` (known cells), `CellOf.cell_type`/`.summary`, `Sheet.summaries` `[{row, column, cell_type, summary}]` | built |
| Tag `2.0.0a2` (2026-12-22): the four above, contract `2.0.0a2` | **tagged `v2.0.0a2`** |
| D74 A, kept on disk as it goes (owner, 2026-12-22): `Kernel(folder=…)` writes each output as it lands and the workflow after every change; `Kernel.open(folder, tools=…)` carries on, nothing re-run; one message or run one write, a check none, unused tables removed, the workflow file replaced atomically | built |
| D74 (reconciled with object-model §18 and data-manager.md, 2026-12-22) | built: writes in the background (`b2739d3`), big cells as `Stored` handles, old runs past `undo_limit` dropped, `w.edit` undone (`4a2a688`); the app pinned to `4a2a688` |
| Tag `2.0.0a3` (2026-12-22): D74 storage on disk, D75 set one cell; contract `2.0.0a3`; capabilities 19 ✓ of 19 | **tagged `v2.0.0a3`** |
| Tag `2.0.0a4` (2026-12-22): D76 reload and restart, D77 re-run only the failed cells, D78 no silent errors (first pass), D79 a Series is a column and `cell()`; contract `2.0.0a4`; the spec sheet (`docs/spec-sheet.md`) | **tagged `v2.0.0a4`** |
| Airtight pass 2 (owner, 2026-12-22): 23 whole-session sequences run (paste, sort then type, undo across steps, rename and undo, remove and undo, reload mid-session, save-load-save); two found and fixed, D80: one undo as Ctrl-Z (`k.undo()`, `Undo` with no step), pasted rows by name | built |
| Tag `2.0.0a5` (2026-12-23): D80 one undo as Ctrl-Z (`k.undo()` / `k.redo()`; `Undo` / `Redo` with no step now mean the last thing done anywhere, the workflow's own is `only: "workflow"`), pasted rows by name; contract `2.0.0a5`; capabilities 20 ✓ of 20 | **tagged `v2.0.0a5`** |
| Airtight pass 3 (2026-12-23, while the app migrates): through `k.handle`, the app's way in; each public message's each field given 14 wrong values (9 crashes, 91 wrong types accepted, no refusal leaving a change) and ten sessions run as JSON; fixed, D81: fields checked against the schema, `Done.statuses` after every change, `said` in replies, strict JSON numbers, `Run {wait: false}` refused | built |
| Phase 7, piece 1 (D82, owner 2026-12-23): runs in the background (`wait=False`, `Run {wait: false}`, jobs, one worker), events pushed (`k.subscribe`), cancel keeping the cells done (`k.cancel`, `Cancel`), edits never waiting (the kernel's lock let go while a tool is called; inputs as they were at the start) | built |
| Phase 7, piece 2 (D83, owner 2026-12-26): time limits, `mod.timeout` and `mod.run.time_limit(per="call" or "step")`, each call in its own process (cloudpickle, a new dependency); an overrun call stopped, its cell failed, the rest kept | built |
| Tag `2.0.0a6` (2026-12-28): D81 the messages airtight (fields checked by type, `Done.statuses` after every change, `said`, strict JSON), D82 runs in the background (`Run {wait: false}` → `Queued`, events pushed to `k.subscribe`, `Cancel`), D83 time limits in their own process (`cloudpickle`, a new dependency); contract `2.0.0a6`; capabilities 22 ✓ of 22 | **tagged `v2.0.0a6`** |
| **Next** (owner, 2026-12-22) | the app's side is a note: [016's answers](core-asks/016-app-on-new-core.md), six pieces it wires. Each piece has a scenario (`examples`: data-entry, sections, rename-keeps-readers, agent-proposal, reload; `Scenario.wires`). D76 (2026-12-22): reload (`Kernel.open`) is the session as it is now, its undo gone; restart (`k.restart()`, `Restart`) keeps every expression and drops every output; `w.clear()` / `Clear` with no step. Lazy runs' memory of each call isn't kept across a reload (after the MVP). Core: re-run only the failed cells built (D77: `run(only="failed")`, caught and blocked cells too, readers stale; `w.run(only=…)`, `Run {only}`); the grammar items (X1, plan.md pieces 2–3, D53–D55, piece 7, D66–D67) are **the off-ramp** (owner, 2026-12-22): first make sure the canonical model works, and works well (**the goal now: "an airtight framework that works as expected and is easy to use, no silent errors… as easy as excel"**; pass 1, D78: 32 everyday actions run, four fixed); then each item gets its operation and shorthand term defined with the owner before it's built; the byte budgets (MQ1–MQ7) after the MVP; then pieces 9–10 |


**The Python API is complete: `scripts/reference_probe.py` reads 54 ✓ of 54.**
Pieces 1–8 below are built (2026-12-07 to 12-14, 24 commits on `core-handover`),
each with its tests; decisions D46–D66 were made on the way (decisions.md). Every
check is green: 1,980 tests, the tutorial, the probes, the 500-example stress test.

**The app's examples are core's acceptance tests now** (D13, D61), in
`tests/acceptance/`: basic, resource_kinds, the 10 saved fixtures, dummy_llm,
orders (agent_demo without its agent), images, charts, mistakes (bad_examples).
They found 8 bugs, all fixed. Thirteen tests are marked waiting (xfail), each
saying on what: folds (D65), X1 (a plain call reading the workflow is a step),
and the two owner questions below.

**The layout is one file per box of the tree** (D63, 2026-12-15, five commits):
`step.py` (Step, Expression, Status), `data.py` (Data, Cell, Lineage, the
view they read), `ledger.py` (the Ledger tables, history, one `Chain` for every
undo chain, a step's and the workflow's), `store.py` (Record, Store,
MemoryStore), `view.py` (Ran, Check, Section); `kernel.py` and `workflow.py`
under 1,000 lines each. **D62 is built**: `Step.state` and the kernel's
`StepState` are gone; `f.run()`, `f.refresh()`, `f.clear()` return the
`Status`, as reference.md says (`w["f"].run() == "completed"`).

**Dev pins for the app** (owner, 2026-12-15): `v2.0.0.dev1` is tagged at the
end of the restructure, for the app's `core-2.0-a1` branch to integrate and
test against (no contract; `2.0.0a1` stays the first). A new `.devN` only at
the end of an item below, every check green, the stress run too if behaviour
changed; the version set to it and `scripts/capabilities.py`'s output in the
tag's message. Never halfway through an item.

**Planned features say so** (owner, 2026-12-15): `simple_steps_core/planned.py`
lists what core means to build, each with its decision and the piece that
brings it. A decided name has a stub where it will live (`k.handle`,
`mod.label`, `.to_dict()`, …) that stops with `NotBuiltYet`, in Python and
in a step's text; an undecided one is listed only. `planned.is_built(name)`
for the app. Building a feature: mark it built and remove its stub in the same
commit (`tests/canonical/test_planned.py` fails otherwise).

**The examples are core's, and the app imports them** (owner, 2026-12-17):
`simple_steps_core.examples` holds the app's example workflows as Python, each
with what every step should give (recorded by `scripts/examples.py --record`,
reviewed as a diff). Core checks them (`tests/canonical/test_examples.py`);
the app opens the same ones through its adapter and hands what it reads to
`examples.compare(name, got)`, so a wrong answer lands in one layer: core,
the adapter, or the screen. All of the app's example workflows are in: `basic` (table-tools,
all-orchestrations), `charts` (a rich value recorded by its kind; the app's
grid withholds it, so there it matches by kind until M11), `dummy_llm` and
`resource_kinds` (an example carries its resource types and ready-made ones;
the saved form its `resources`, read by `examples.from_saved`), `images` (its
PNGs ship as package data), `orders` (the agent's reference workflow; the
agent stays in the app), `mistakes` (each case beside its fix, and the
corrected workflow), the app's ten fixture workflows (selecting and
expanding tables), `run-feedback` (what a run reports: failed and caught
rows), and the shared `standard.to_rows`: 20 examples. And the app's switch
sweep for 2.0, `tests/canonical/test_switch_sweep.py`: every example's tools
under every verb (574 switches) complete, fail saying why, or are refused
saying why; none raises. The app's remaining tests are its own (the server,
sessions, files, the 1.x formula editor, the agent).

**The target: `2.0.0a1` by 12-31** (D69): the table at the top of §0 is
its checklist. The list below continues after a1, less what a1 took.

**After a1, in order** (each a piece as §3 says; the owner confirms behaviour in sessions):
1. **The rest of pieces 9–10**: the layout moved code, it didn't yet change
   who owns what. Still to do: one `Ledger` per step *owning* its history,
   runs and pointer (today it reads them off the workflow's log and the
   kernel's store), tested with a fake kernel; the data manager holding values
   by id (piece 10). Done when `test_boundaries.py`'s list shrinks (16 pairs
   today; `kernel`↔`workflow` and `kernel`↔`saving` are the ones in this box).
2. *(Lazy runs and folds moved into a1, D69.)*
3. **The grammar items**: X1 (plain calls), plan.md pieces 2–3 (shape × type,
   X2–X8; with piece 3, D68's gap into a plain `int` refused when written),
   D53 (drop as a drop), D54/D55 (`.to_dict()`, `.to_frame()`, `.each()`;
   fixes lightest first), piece 7 (unknowns shown), piece 10 (re-run only
   failed cells), naming and labelling outputs (D66, D67: `mod.name(...)`,
   `mod.label(...)`). (D52 and D68 moved into a1.)
4. **Tidy**: the 3 handover ✗, 1.x leftovers in the docs.

Then phases 6–9 (plan.md): **6** the app's interface, the UI's extras and the
agent (an optional `simple_steps_core.agent`, its model a resource) →
**2.0.0a1**, when the app starts moving over (D48); **7** storage on disk,
cancel, progress; **8** the gate for the switch; **9** 2.0.0.

**Open for the owner** (show each as a running session; one left):
- O8, the methods model (choosing a run, pinning, comparing): the next model.

## 1. What we are building, in one breath

Simple Steps is a spreadsheet for people who think in Python. A workflow is
a list of steps; each step is a sheet. A step's formula is a Python function
applied over cells of the sheets before it, and a cell can hold any Python
value. The loop a user lives in: **write a step, see what it will make, run
it, look, ask any cell why.** Change anything and the system says what's
stale. Undo anything that changed a sheet.

This repo is the engine. The claim it must keep: **everything the app can do
to a workflow can be done in a plain Python terminal with only core
installed.**

## 2. The commitments (decided; don't reopen)

| # | Commitment |
|---|---|
| 1 | One kernel per workflow. The kernel is the engine; the workflow is what it runs. `k = Kernel(catalog)`, `w = k.workflow` |
| 2 | A step is an identity with a name as its label, an expression, notes and data. Everything refers to the identity; a rename changes a label |
| 3 | Expression → ledger → sheet. The ledger is the step's record: history (append-only), runs by key, a pointer to the run the sheet shows. Undo moves the pointer |
| 4 | The ledger holds references, never values. A data manager holds the values |
| 5 | Three kinds of action: **change** (recorded, undoable), **access** (reads, never recorded), **exploring** (computes, records nothing) |
| 6 | A sheet is a grid (the outline) plus a block (the contents). A tool sees the block; names cross only when a parameter asks for them |
| 7 | One canonical form. Every shorthand opens into it in *parse*; nothing after parse sees a shorthand |
| 8 | Never silent: every problem says where, why, and the fix when there is one |
| 9 | The same objects serve Python and, later, the UI |

The tree, once, for orientation. Do not redraw it anywhere else; link here.

```
Kernel (one per workflow)        services: parse · plan · run · save/load
└── workflow  w
    ├── ledger                   the workflow's own changes: add, remove, rename, move, sections, resources
    ├── steps  w["f"]
    │   ├── identity · name · notes
    │   ├── expression           written · text (canonical) · said · tool · arguments · reads
    │   ├── status               staged · completed · failed · stale · invalid, with why
    │   └── data
    │       ├── ledger           history · runs · pointer; tables: runs, read, columns, rows, calls, cells
    │       └── sheet            what you see
    ├── sections
    └── data manager             values by id: memory, disk
```

## 3. How we work now

**Code first, docs after.** A decision exists when a test shows it. Until
then it's a proposal and lives in one place: [plan.md](expression-grammar/plan.md)'s parking lot.

**The best code is no code.** Each piece wraps or renames what already works
before it adds anything. Delete what a piece replaces in the same commit. No
module, class or message type is added for a client that doesn't exist yet.

**One piece at a time, each small.** A piece is: a probe line that fails,
the smallest change that makes it pass, every check green, the docs touched
only where the piece changed behaviour, one commit. If a piece needs more
than about 300 lines of src, split it.

**Questions to the owner, one at a time, as a running example.** Never a
numbered list of terms. Show the session, show the two behaviours, ask which.
If the owner hasn't answered, take the recommended option, mark it
*provisional* in [decisions.md](expression-grammar/decisions.md), and keep
building; the owner can overturn it when they see it run.

**Context for the agent.** Read this page, then only what the piece names.
Do not read docs/old. Do not read object-model.md, glossary.md or
components.md unless a piece sends you to a section of one.

**Not allowed without the owner asking:** a new design page; a new ID
prefix (we use D-numbers only from here; OM, S, Q, O are being folded in);
a new syntax; anything from phase 7 (time limits, threads, disk tiers,
message catalogue); redrawing the tree.

## 4. The gate: `scripts/reference_probe.py`

[docs/reference.md](../reference.md) is the target API. The probe runs each
of its names against the code and prints ✓ or ✗. **A piece is done when its
lines flip to ✓ and nothing else flips back.** The reference gets no new
rows until the probe is all ✓.

Run before and after every piece:

```bash
.venv/bin/python scripts/reference_probe.py
.venv/bin/python -m pytest
```

## 5. The pieces, in order

Each is behaviour the owner has already decided (D39–D45, OM1–OM28). None
waits on an unanswered question. Today's name is what the code has; the
piece gives it the decided name and shape, by wrapping first.

| # | Piece | Today | Gives | Done when |
|---|---|---|---|---|
| **0** | Point the agent here | CLAUDE.md names pages that no longer exist | CLAUDE.md and docs/design/README.md open with this page | a fresh session finds this page first |
| **1** | `Step.status` | `.state` returns a `StepState` with `state`, `reason`, `problems`, `warnings` | `Status`: compares equal to its word; `.why`, `.problems`, `.warnings`. `.state` stays for one release with a deprecation | probe §Step: `f.status` lines ✓ |
| **2** | `Step.expression` | `.recipe` returns `Recipe(step, expression, text, written, said, reads, section)` | `Expression` with `.written`, `.text`, `.said`, `.tool`, `.modifiers`, `.arguments`, `.reads`; printing shows `.text`. `.recipe` removed | `f.expression.*` ✓ |
| **3** | `Step.name`, `Step.notes` | the name is the dict key; no notes | `.name`; `.notes` settable, recorded in the workflow's log as a change | those two ✓ |
| **4** | `Step.data` as an object | `.data` is the DataFrame or None | `Data` with `.sheet` (the DataFrame, markers in it), `.block`, `.cell(r, c)` (value, state, why, call), `.where(state=…)`; narrowing carries through. Built on `view.py`, which already has the pieces | `f.data.*` ✓ except ledger and lineage |
| **5** | `Data.ledger` tables | the log on the workflow, the store on the kernel, the plan in `_plans`, all filed by name | first, each step gets an identity and the log and store are filed by it, so a rename keeps the step's history and runs (D46); then `Ledger` with `runs`, `read`, `columns`, `rows`, `calls`, `cells`, `history` as DataFrames, read from where they are today. No storage move yet | `f.data.ledger.*` ✓; D46's session passes |
| **6** | `Step.undo()` / `redo()` | every change is in the log, every run in the store, keyed | a pointer per step kept on the kernel; undo moves it to the previous frame (expression, run key); the sheet shows that run without re-running. D44's table says what each kind of undo restores | `f.undo()`, `f.redo()` ✓, plus a test per row of D44's undo table |
| **7** | The workflow's side | `.log`, `run_all()`, `k.run_section`, `sections` as dict of lists | `w.history` (DataFrame), `w.run()`, `w.undo()`/`redo()` over the structural log, `w.notes`, `w.check(text)` (parse and plan, record nothing), `Section` objects with `.steps`, `.status`, `.run()`. `.log`, `run_all`, `k.run_section` removed | probe §Workflow ✓ |
| **8** | Lineage on data | `trace` exists in `table.py` | `Data.came_from`, `Data.used_by`, `Cell.came_from`, `Cell.used_by` | the last ✗ lines |
| **9** | The ledger as its own object | pieces 5–6 read from three places | one `Ledger` per step owns history, runs and pointer; the workflow's log and the kernel's store shrink to what isn't a step's. Tested alone with a fake kernel | behaviour unchanged, `test_boundaries.py` list shorter |
| **10** | The data manager | values live in `Table` and the store | values by id behind one interface; the ledger holds ids. Memory only; disk is phase 7 | behaviour unchanged, one more pair off the ratchet |

Decided since this list was written (decisions.md D49–D52), and where each lands:
D49, undo keeping the last 100 changes per step (`undo_limit`), in piece 6;
D50, `w.run()` carrying on and listing why, in piece 7; D51 with D58 and D65 (a picked
cell stays with its cell; runs lazy, only what changed is computed; folds), D52 (a refusal always keeps the step, `invalid`) and D53 (a
drop stored as a drop), each a piece of its own after 8, shown to the owner first;
D54 and D55 (how a reference arrives, said on it; fixes lightest first) after them,
as plan.md's piece 4. D60 (`[-1]` is the last row now) with D51; D62 (`.state` removed) and D63 (one
file per box of the tree, the undo chains in the ledger) are pieces 9–10; D61: the app's
examples ported with their extras, skipped without them.

After 10, the probe is all ✓ and 2.0's Python API exists. Then, and only
then, phase 6 (the app's interface) is planned from what exists. The app moves over then, not
earlier (D48). Phase 6 includes the UI's extras: what `ui=`, `panel=` and
`category=` (D64), carried and unchecked until then, do in the app.

## 6. What to do with the design pages (piece 0, docs only)

| Page | Becomes |
|---|---|
| [step.md](expression-grammar/step.md) | stays the model. Its §0 tree is replaced by a link to §2 above |
| [decisions.md](expression-grammar/decisions.md) | the 28 answered OM items entered as D46 onward; the rest listed once as *open*, no recommendation text |
| [object-model.md](expression-grammar/object-model.md), [glossary.md](expression-grammar/glossary.md), [components.md](expression-grammar/components.md) | moved to docs/old/new-core/. Their decided content is already in step.md and decisions.md after the row above |
| [system/](system/) | kept as the target for pieces 9–10 and phase 6; its README's tree replaced by a link to §2 |
| [reference.md](../reference.md), [guide.md](../guide.md) | a *built / target* column, generated by the probe, until it's all built |
| [core-asks/016](core-asks/016-app-on-new-core.md) | unchanged: it's the app's contract |

## 7. For the owner

You don't need to know every detail in advance. You need to recognise the
right behaviour when you see it run. So the agent's job is to show you a
session, one piece at a time, and yours is to say yes, no, or "like this
instead". Anything you don't have an answer for yet gets the recommended
answer, marked provisional, and you'll see it run before it's final.
