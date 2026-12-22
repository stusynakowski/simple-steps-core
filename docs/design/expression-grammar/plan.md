# The plan: the order of work

*The one order of work for the new core (owner, 2026-12-01: "make sure we
sort out the dev plan exactly").* What is being built is defined in
[step.md](step.md) (the model) and [rules.md](rules.md) (the conventions);
the contradictions found are in [cleanup.md](cleanup.md), each with a probe
(`scripts/contradictions.py`). This page supersedes [the order of work as it was](../../old/new-core/app-surface-order-of-work.md) and cleanup.md §6, which stay as the
record of what was built.

**Every piece:** a failing test first; the change; every check
(`.venv/bin/python scripts/sweep.py`) and the model check
(`scripts/model_check.py`: every claim step.md and rules.md make, run; a
piece that builds a target flips its claim to built); the docs brought in line (this page,
step.md or rules.md, cleanup.md, the roadmap's test count); the 500-example
stress test before pushing a change in behaviour; then commit and push. A
behaviour change waits for the owner's answer to the decision it names.

## Where we are

Built (2026-12-01): the canonical form and its reader; the resolver and every
shorthand; the plan; the kernel, store, run keys, outputs with cell states
and lineage; saving and loading; resources and the catalog; sections; the
workflow and its log; the step object with one way in (`.recipe`, `.state`,
`.data`, `.history`, `.run()`, `.clear()`, `.refresh()`); the cleanup
items X9, X10, X12, X17–X25. Every check green: see the roadmap's count.

## The pieces, in order

| # | Piece | Closes | Needs first |
|---|---|---|---|
| **1** | **The step, to the owner's model** ([step.md](step.md) §0, §4–§5; D43, D44): the step's identity, its `name` a label, `notes`, `expression` (`written`, `text`, `said`, …); `data` with its `ledger` (its chain of actions, runs by key, the plan as the run not yet made, the pointer; the sheet's state and mappings as tables) and its `sheet`; `undo()`/`redo()`; the workflow's own ledger and `w.undo()`; references bound to identity; one kernel per workflow (retire `Kernel(workflow=w)` and the standalone workflow); the sheet printed | the move from today's `.recipe`/`.state`/`.data`; today's split ledger (the workflow's log, the kernel's store) into one per step | O8 |
| **2** | **The canonical form, always explicit** (D42): a binding names its cells (`temp=wf["p"]["temp"]`, not the whole one-column table); a take written in a tool's brackets (sort, select, slice, distinct, drop) opens into a take step before it; rename, widen and pack there refused, naming the fix; an expression with no modifiers prints as text that reads back; `w.check(expr)` | X6, X29, X30 | — |
| **3** | **The grid conventions** (D41, [rules.md](rules.md) §0): a plain call reading the workflow is a step; the shape × type table; collections as aggregators (list, tuple, set, Sequence, Iterable, ndarray, Series); the element type checked; a row as a dict; a list returned per row stays one cell; no type or `Any` refused, naming the readings; a window into a one-value parameter refused when written; `load_table(data={…})` refused when written | X1, X2, X3, X4, X5, X7, X8 | — |
| **4** | **Ways to say it lightly:** `.to_dict()`, `.to_frame()`, `.each()` on a reference; every refusal lists the lightest fix first | — | O4, O5 |
| **5** | **References:** one rule for every reference, or numbers and lists following their rows | — | O1 |
| **6** | **Data:** the same data given again keeps its row ids (Q4); a big DataFrame written to a file at once (Q8); a rename keeps the output, its column renamed (W8); `drop` stored as a drop | X11, X15, X16 | O3 |
| **7** | **Unknowns shown:** columns unknown until a run said, and why; observing never erases a declared type (`Optional[float]` stays); zero rows keep the plan's types | X26, X27, X28 | — |
| **9** | **Refused one way:** every refusal kept on the step as `invalid`, never raised at assignment | — | O7 |
| **10** | **Re-run only what failed:** `w["f"].run(only="failed")` keeps the good cells and calls the failed ones again, one output (the app's K15). **Built** 2026-12-22 (D77) | — | — |
| **8** | **The words:** "result" → "output" in core's docstrings, comments and messages (the save report says "an output"). **Built** 2026-12-01 | — | — |

Then the phases from [the order of work as it was](../../old/new-core/app-surface-order-of-work.md), unchanged in
scope:

| Phase | What | Built on |
|---|---|---|
| **6** | the app's interface: `k.check` and spans, `k.explore`, the messages and `handle()`, JSON Schema, snapshot and view, pages of cells with big ones as references, versioned edits, events, the lock; the UI's extras (`ui=`, `panel=`, `category=`, D64); **the agent** (owner, 2026-12-14: "an extra but important feature"): an optional `simple_steps_core.agent`, the model a resource the user defines (`w.define("copilot", OpenAICompatible, …, key=env(…))`), `w.propose(request, using=res[…])` reading the workflow and checking each change with `w.check`, nothing applied, and `p.apply()` recorded as by "agent", undoable; the app keeps its chat pane and sessions → **2.0.0a1**, the first version the app can move onto, feature by feature | pieces 1–4 |
| **7** | running and storage: the run worker, cancel, progress, time limits; the ledger on disk (chunks, references, the memory limit, the list of data); lineage as Parquet (the 26 MB of JSON); streaming and folds for big data; cell types and media | piece 1 |
| **8** | the core-asks probe ported to the new core: the gate | 6, 7 |
| **9** | the switch: **2.0.0** | 8 |

## Proposed, not yet decided (owner)

Things that would make it feel more like Excel, raised in review; none is
planned until the owner decides:

| Idea | Like Excel's |
|---|---|
| a step's readers and what it reads, `w["f"].expression.reads` and `w["f"].read_by` | trace precedents / dependents |
| going back to a version of the workflow from its log | undo |
| cheap steps re-running by themselves when an input changes (they're marked `run_at_declaration` today) | automatic calculation |
| re-running only the failed cells of a step (the app's K15) | — |
| how a column's values are shown (decimals, dates) | number formats |
| copying a step under a new name | copy a sheet |
| tools with side effects declared (`effects=True`): never reused, never run while staging | — |
| a workflow used as a tool | `LAMBDA` |
| checks on values (`temp` between −50 and 60) | data validation |
| named inputs for what-if | named cells |
