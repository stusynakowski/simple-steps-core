# The tests: what each covers, and how to run them

*Written 2026-12-04 for the owner: "I need a really good understanding of the
tests." Counts and times measured that day on the owner's machine.*

Two engines live here until 2.0 (see [../CLAUDE.md](../CLAUDE.md)), so there
are two test suites, plus acceptance tests and a set of check scripts.

## At a glance

| Folder | Tests | Time | Covers |
|---|---|---|---|
| [canonical/](canonical/) | 41 files, **406 tests** (more cases when parametrised) | ~16 s with acceptance | **the new core (2.0)**: what's being built |
| [acceptance/basic/](acceptance/basic/) | 2 files, 8 tests | (in the above) | the app's own examples (from `simple_steps_core.examples`), run three ways that must agree (D13) |
| [unit/](unit/) | 43 files, 900 tests | ~39 s with integration, without the property test | **the old engine (1.x)**: what the app runs today |
| [integration/](integration/) | 2 files, 51 tests | (in the above) | the old engine end to end |

Measured 2026-12-04: new core + acceptance **545 passed** in 16 s; old
engine + integration **1,283 passed, 4 expected failures** in 39 s.

**The old engine's tests leave with it at 2.0** (plan phase 9, the app's
M13). New work is tested in `canonical/`.

## How to run them

| What | Command | When |
|---|---|---|
| one file, stop at the first failure | `.venv/bin/python -m pytest tests/canonical/test_run.py -x` | while writing (seconds) |
| the new core | `.venv/bin/python -m pytest tests/canonical tests/acceptance` | before each commit on the new core (~16 s) |
| everything but the property test | `.venv/bin/python -m pytest --ignore=tests/unit/test_reshape_properties.py` | before each commit (~55 s) |
| every check, under coverage | `.venv/bin/python scripts/sweep.py` | once per piece (~2 min) |
| the property test, 500 examples | `STRESS=1 .venv/bin/python -m pytest tests/unit/test_reshape_properties.py` | only before pushing a change in behaviour, watched by CPU time |

## The new core's tests, by what they cover

*Grouped by the part of the [system model](../docs/design/system/README.md)
each tests. Today the files follow the code's modules, not the model's
components: see "Gaps" below.*

### Reading what's written (the *parse* service)

| File | Tests | Covers |
|---|---|---|
| `test_read.py` | 7 | text read by Python's grammar, never run; builds exactly what Python builds |
| `test_text.py` | 9 | the canonical text printed and read back exactly |
| `test_python_names.py` | 2 | `wf[…][…]` and `res[…]` in Python build what the reader reads |
| `test_one_canonical_form.py` | 2 | **D38**: each case written four ways gives one canonical form |
| `test_surface.py`, `test_surface_more.py` | 7, 15 | each shorthand opens into exactly one canonical form, and runs as the old engine does |
| `test_surface_auto.py` | 4 | `mod.auto()`: decided from the tool's signature, never the data |
| `test_surface_windows.py`, `test_surface_reshape.py` | 5, 3 | transform, rolling, expanding; pivot, melt, unpivot, fill |
| `test_surface_roundtrip.py` | 1 | every shorthand round-trips (generated arguments) |
| `test_pick_methods.py` | 19 | methods on picks: `.tolist()` and the computed methods |
| `test_components.py` | 12 | the expression's parts as values |

### Checking and planning (the *plan* service)

| File | Tests | Covers |
|---|---|---|
| `test_conditions.py` | 20 | the conditions an expression meets on its own (R…, RF…): each refusal names its fix |
| `test_plan.py` | 25 | the plan: the output's shape and types stated from the tools' types (RP0–RP6) |
| `test_provisional.py` | 8 | a step declared on an input that hasn't run: bound by name, re-checked later (D12) |
| `test_types.py` | 9 | core's column types over pandas |

### Running (the *run* service)

| File | Tests | Covers |
|---|---|---|
| `test_run.py` | 27 | each cell's state and lineage; the run loop; the output checked against its plan |
| `test_take.py`, `test_rows.py`, `test_windows.py` | 11, 10, 4 | choosing rows and columns (TK…); row conditions; windows and sampling |
| `test_combines.py`, `test_same_rows.py` | 17, 10 | stack, zip, join, cross, lookup (JN…); matching rows |
| `test_percolumn.py`, `test_sweep.py`, `test_spreads.py`, `test_keys.py` | 10, 6, 5, 6 | one call per column; per combination; a cell spread into arguments; keys holding lists |
| `test_steps.py`, `test_copy.py` | 14, 6 | core's table tools as steps, against pandas; copy (lineage made data) |

### The objects: workflow, step, data

| File | Tests | Covers |
|---|---|---|
| `test_workflow.py` | 10 | the workflow (the recipe) and the kernel apart |
| `test_step_object.py` | 22 | the step object: one way in; a step and its pick; never a value |
| `test_editing.py`, `test_sections.py` | 5, 7 | insert, move, remove, rename; sections kept valid |
| `test_data_steps.py` | 6 | assigning data is loading it (D0, D14–D16) |
| `test_state_holds.py` | 8 | the state never lies until something it depends on changes |
| `test_table.py` | 19 | every cell's identity, held with its state |

### The kernel, saving, resources, the catalog, the boundary

| File | Tests | Covers |
|---|---|---|
| `test_canonical_kernel.py` | 17 | every state read off the workflow and the store |
| `test_canonical_saving.py` | 5 | saving a session as a folder, and loading it |
| `test_resources.py`, `test_declaring.py` | 14, 11 | resource specs and secrets; `@simple_step_tool` described from types and docstrings |
| `test_canonical_catalog.py` | 4 | the catalog: shared, read-only, described as data |
| `test_packages.py` | 4 | **a boundary, enforced**: the `lang` layer never loads pandas, numpy or the old engine |
| `test_boundaries.py` | — | **the import contract**: no new pair of modules importing each other (see the encapsulation page) |

### Acceptance (`acceptance/basic/`)

The app's examples (`table-tools`, `all-orchestrations`, 44 steps), each run
three ways that must agree: built in Python, from the saved formulas, and
saved and loaded (D13). The app's examples are core's acceptance tests.

The examples themselves live in the package, `simple_steps_core.examples`
(owner, 2026-12-17), so the app imports the same ones: each is Python (its
tools, one assignment per step) with what every step should give, recorded by
`scripts/examples.py --record` and reviewed as a diff.
`tests/canonical/test_examples.py` checks each in core; the app checks its
adapter against the same record with `examples.compare(name, got)`.
`tests/canonical/test_switch_sweep.py` writes every example's tools under
every verb and runs each: complete, failed or refused, saying why; never a
raise from inside core.

## The check scripts: tests of the docs and the asks

| Script | Checks | Prints |
|---|---|---|
| `scripts/examples.py` | each example in `simple_steps_core.examples`, run in core against its record (`--record` rewrites it) | ✓ / ✗ per example |
| `scripts/model_check.py` | every claim step.md and rules.md §0 make, run | ✓ built · · target · ✗ wrong |
| `scripts/contradictions.py` | each contradiction found by running (cleanup.md X…) | OPEN / DONE |
| `scripts/core_asks.py`, `docs/design/core-asks/probe.py` | what the app asked of core | OPEN / DONE; PASS / FAIL / SKIP |
| `docs/design/grid-probes/*.py` | evidence for a design page: each case beside pandas, or today beside a proposal | a table |
| `scripts/sweep.py` | all of the above and the tests, under coverage | counts; any that move must be explained |

## Gaps

| Gap | Why it matters | Planned |
|---|---|---|
| **No property test for the new core.** `test_reshape_properties.py` tests the old engine | closure.md CL3: generate expressions from the grammar; each runs or is refused, never crashes | after plan piece 3 |
| **Files follow code modules, not the model's components.** No test is named after a rule (ST1, RN3, F2, …) | you can't see which rules are tested | as each component is built, its tests go in `canonical/<component>/`, named after its rules |
| **No component is tested alone, with fakes** | a part that needs the whole system to be tested isn't encapsulated | the ledger first (plan piece 1), with a fake kernel |
