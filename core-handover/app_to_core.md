# 016 — The app on the new core: what moves to core, and the interface it needs

> **For simple-steps-core.** From the Simple Steps app, 2026-11-30, after
> reviewing [app-surface.md](https://github.com/stusynakowski/simple-steps-core/blob/core-handover/docs/design/expression-grammar/app-surface.md)
> on `core-handover` (`8c56cef`). Every "ran" below was produced by running
> that commit alone (Python 3.13, a clean venv, `pip install -e .`); every
> "read" is from its source. IDs here (M1…) are local to this document: core
> gives them its own.
>
> **Status of each item.** *Decided* = the owner said yes in conversation
> (quoted). *Recommended* = the app's proposal, to be confirmed by the owner
> before it is built, the way core works (names before building; each
> behaviour confirmed, in small pieces).

## Summary

The app today keeps about 2,500 lines that do core's job: declaring tools and
resources, the catalog, groups of steps, the run lock and cancel, formula
parsing, the data store and progress. On the new core they belong in core,
so that a script, an IPython session and the UI declare and run a workflow
the same way (app-surface.md §1, "one library, three ways in").

| # | Ask | Status | Priority |
|---|---|---|---|
| **M1** | Language and engine importable apart; the language layer pandas-free | recommended | **1** |
| **M2** | `@tool`: docs from the docstring, `extras`, a name | recommended | **1** |
| **M3** | Resource types; their methods as tools (`res["db"].query[…]`) | recommended | **1** |
| **M4** | Resource specs: settings, `env()` secrets, ready-made (`loaded`) resources | recommended | **1** |
| **M5** | `Catalog`, and its description as plain data | recommended | 2 |
| **M6** | Sections (the app's groups) | **decided** | 2 |
| **M7** | The kernel's edits: insert, move, remove, rename | recommended | 2 |
| **M8** | One app-facing interface: snapshot, view, recipe, versioned edits, events, cancel | recommended | 2 |
| **M9** | `stage(text, …)`, and spans on errors and problems | recommended | 3 |
| **M10** | A store kept on disk | recommended | 3 |
| **M11** | Cell types: the registry and a cell's summary | recommended | 3 |
| M12 | A failed step says why; a pick on an unrun step says its columns are unknown | recommended | small |
| M13 | The old engine leaves at 2.0; the new core is the top-level API | recommended | at the switch |
| M14 | The contract and how the app pins core | recommended | with M8 |

The order: M1–M4 first, because the three ways in can't agree until a tool and
a resource are declared the same way everywhere. Pyodide staging (§5 of
app-surface.md) last: nothing depends on it, and the same `stage` can run on
the server first, as §5 already allows.

---

## What the new core already does well (ran)

- `read` takes shorthand, longhand and methods on picks, and the kernel takes
  the text: `k["f"] = 'to_f[mod.map()](wf["r"]["temp"])'` gives
  `to_f[mod.calls.each_row(), mod.output.place("row")](temp=wf["r"]["temp"])`.
- Hostile or wrong text is refused, naming what and where:
  `__import__("os").system("id")` → *"a tool is a name, or core.<name>"*;
  `mod.mapp()` → *"no shorthand 'mapp': they are map, filter, …"*.
- A wrong column, once the step it reads has run: `C2`, *"'r' has no column
  'tmp'"*, fix *"its columns: temp"*.
- Running reads upstream: `k.run("f")` runs `r` first.
- Events per call (`Event(kind='call', call=1, calls=2, state='failed', …)`).
- Saving and loading a session folder.
- `tests/canonical`: all pass.

---

## M1. Language and engine importable apart

**Ran:** `import simple_steps_core.canonical.surface` loads **pandas, numpy and
every module of the old engine**: `simple_steps_core/__init__` imports its
whole `_LOAD_ORDER` on any submodule import.

**Ask:** the language layer (components, text, `read`, conditions, plan from
schemas, the catalog's description, the messages) importable with no pandas,
with a test that says so (app-surface.md §9 piece 4). Concretely:

- a lazy top-level `__init__` (PEP 562 `__getattr__`);
- `simple_steps_core.lang` (pure) and `simple_steps_core.engine` (data,
  running, the store), or names to that effect;
- `simple_steps_core` at the top re-exports exactly what a user types in a
  terminal: `Kernel, tool, resource, Catalog, mod, wf, res, cols, row, read, env`.

The app will import only those top-level names, never a module (a test in the
app enforces it). `canonical` is a working name and shouldn't reach users.

## M2. `@tool`: docs, `extras`, a name

**Read:** the new `Tool` holds `name, parameters, returns, fn, core, open`;
`Parameter` holds `name, type, default`. No docstring, no per-parameter docs,
no `extras`. `Tool.of(fn, name=)` exists; there is no decorator.

**The app today** (`decorators.py`, `core_bridge.py`): `@simple_step_tool`
wraps 1.x's `tool(id=, extras={"simple_steps.ui": {...}})`, plus two shims:
the description is the docstring's first paragraph (C18), and
`inspect.signature(tool)` must look like the function's (C33).

**Ask:**

```python
@tool                                   # or @tool(name="scale", extras={...})
def scale(x: float, by: float = 2) -> float:
    """Multiply a number.

    Args:
        x: the number
        by: the factor
    """
```

- `Tool.doc` (the summary and the body), `Parameter.doc` from `Args:`;
- `Tool.extras`: a mapping core carries and never reads; the app keeps its UI
  keys there (label, category);
- the tool reads like its function (`inspect.signature`, `__doc__`,
  `__name__`), and calling it plainly calls the function.

**Recommended (app side):** the app drops `operation_type`, the suggested
verb in its UI extras. Core's `auto` chooses the verb from the signature;
two ways of choosing would disagree.

## M3. Resource types, and their methods as tools

**Ran:**

```python
read('res["db"].query[mod.map()](wf["r"]["x"])', tools)
# TextError: a tool is a name, or core.<name>: found attribute "res['db'].query"
```

**The app today** uses this: its ready-made `res["workspace"]` (a `Folder`)
is read with `res["workspace"].files[mod.source()](pattern="*.csv")`. 1.x
has it (`@resource`, `bound_tool`).

**Ask:** `@resource` on a class declares a resource type; its methods marked
as tools are called `res["name"].method[…](…)`, read by `read`, checked by the
conditions (the resource's type has that method), and run on the live object.
A tool parameter typed with a resource type takes `res["name"]` (this already
works, ran: `uses(…, db=res["db"])`).

## M4. Resource specs: settings, secrets, ready-made resources

**Ran:** `Kernel(tools, resources={"db": DB()})` takes built objects. There is
no resource type, no settings, no secret. A kernel saved and loaded without
the object comes back with the step `stale` (its run key holds the object's
class name).

**The app today** (`resources.py`, 383 lines): a workflow declares a resource
as text, `Claude(model="claude-opus-5-5")`; settings may be `env("API_KEY")`,
read when the object is built and never written to the workflow (only
`env:API_KEY`); a deployment provides ready-made resources,
`Loaded(ClinicalDB, url=…, api_key=env("DB_KEY"), locked=["url"])`; one live
object per (type, settings), built on first use.

**Ask:** core owns the spec, so a script and the UI define a resource the same
way and a saved session can rebuild it:

```python
k.define_resource("db", ClinicalDB, url="postgres://study", api_key=env("DB_KEY"))
res["db"]                               # in any expression
```

- the spec (type, settings, which settings are `env` pointers) is saved; the
  secret never is;
- a catalog may carry ready-made resources with locked settings;
- the kernel builds the live object on first use and keeps it, keyed by its
  spec; the run key holds the spec, not the object's class name;
- saving and loading rebuild the object from the spec.

## M5. `Catalog`, and its description

**Read:** no catalog object; `Kernel` takes a list of tools.

**The app today** (`catalog.py`, `environment.py`): one catalog per process
from every declared tool and resource type; `freeze`; which resource types
fit a parameter's type; a description the palette and the agent read.

**Ask:** `Catalog(tools=, resources=, loaded=)` shared by many kernels
(app-surface.md §3: one per server, read-only), and `catalog.describe()` as
plain data: each tool's name, parameters (type, default, doc), return, doc,
extras; each resource type with its settings and methods; core's words. This
is §9 piece 5, and what `hello`/`catalog` send (§4).

## M6. Sections (the app's groups) — decided

The owner, 2026-11-30: groups are *"a core component. we will be migrating
this"*; the name in the new core is **section** (the app keeps saying
"group" in its UI). Not "group": the new core's `Group`/`group(by=…)` is
group-by.

**1.x's behaviour (ran, v1.0.3), to carry over:**

- `k.stage(name, first=, last=)`: consecutive steps; a step in one stage only
  (*"'c' is already in stage 'clean'; a step is in one stage…"*); first after
  last refused; redefining a name replaces it.
- Kept valid through edits: a step inserted inside joins; one inserted just
  after the last doesn't; moved out leaves, moved in joins; removing the first
  or last shrinks it; renaming a step keeps it in.
- `unstage`, `rename_stage`, `stage_of`, `run_stage` (only its steps, never
  upstream: the app's C54), `stage_status` (one state: its worst step's; what
  needs a run; the step it ends with).
- Saved in the spec (`stages: [{name, steps}]`), in no run id.

**Decided changes** (owner, 2026-11-30, "sounds good"):

1. A move to the position a step already has keeps it in its section. 1.x
   drops it (ran: `k.move("b", 1)` with `b` already at 1 →
   `{'clean': ['c', 'd']}`).
2. Removing a section's last step removes the section, and says so in the
   warnings (1.x does it silently).
3. The edge rules above stay.

**Names, proposed:** `k.section(name, first=, last=)`, `k.unsection`,
`k.rename_section`, `k.sections`, `k.section_of`, `k.run_section`,
`k.section_state`. Each is also an edit message (M8).

## M7. The kernel's edits

**Read:** the new `Kernel` has `__setitem__`, `edit`, `table`, `expression`,
`text`, `plan`, `state`, `run`, `save`, `load`. No `__delitem__`, no insert,
move, rename.

**The app calls today, on 1.x:** `insert`, `move`, `remove`, `rename`,
`define`, `stage*`, `needs_run`, `view`, `cell`, `to_json`/`from_json`.

**Ask:** `k.insert(index, name, value)`, `k.move(step, index)`,
`del k[name]` / `k.remove`, `k.rename(old, new)` (rewriting the picks that
read it), with 1.x's refusals (*"cannot remove 'b': 'c' read it"*) and the
sections kept valid (M6).

## M8. One app-facing interface

app-surface.md §6 lists the messages; the app asks that **each is one method
of the kernel**, so the server is a transport and a Python session uses the
same calls:

| Kind | Methods |
|---|---|
| edits (carry the version they were made on; an older one is refused) | set a step's text, insert, move, remove, rename, define a resource, edit a cell, clear, sections |
| runs | `run(step)`, `run_all()`, `run_section(name)`, `cancel()` |
| reads | `snapshot()` (version; each step's text, canonical text, what the resolver said, state, problems, warnings, schema; resources without secrets; sections), `view(step, rows, columns)`, `cell(step, row, column)` (recipe, lineage) |
| events | a step changed (by whom), a state changed, progress per call, a schema observed, the new version |

and that the kernel holds its own lock (a run in one kernel never blocks
another; reads during a run answer from the last state).

**`cancel` (the app's K23).** Today the app stops a run by raising in its
thread (`core_bridge.interrupt`), the one shim it can't drop on its own.
Phase 5 already puts progress and cancel first.

## M9. `stage`, and spans

**Ran:** `TextError` carries only `column` (`{'column': 5}`). `Problem` has
`condition, message, fix` and no position.

**Ask:**

- `stage(text, catalog description, schemas)` (§9 piece 3): pure, the staged
  columns, types and rows, the problems, what was chosen and why.
- A span `(start, end)` on `TextError` and on each `Problem` that comes from a
  place in the text, so the UI underlines it. Multi-line text: line too.
- The parts the step editor edits are the `Expression` itself (tool,
  modifiers, bindings), with the span of each in the text it was read from.

With these, the app deletes its own formula module (`operation_formula.py`,
531 lines: reading, the editor's parts, spans, references).

## M10. A store kept on disk

**The app today** (`engine.py`, 199 lines) keeps outputs in memory and a
Parquet cache per session. The new core's `Store` is swappable (hook 6) with
`MemoryStore` only (read).

**Ask:** a store kept on disk, in core, the app choosing its folder. The
session folder (`saving.py`) may already be most of it.

## M11. Cell types: the registry and a cell's summary

**The app today** (`cell_types.py`, 353 lines): a value richer than text or a
number (an image array, a PIL image, a Plotly figure, a table, a dict) gets a
cell type: a **summary** (`"64×64 RGB image"`, `"bar chart · 1 trace"`), an
optional small **preview**, and a full **view**; users may register their own.

**Recommended split:** core owns the registry and the summary (and a preview
as plain data): it is what the agent and a Python session read, and the
roadmap's step 2 lists media. The app keeps rendering (PNG encoding, the HTML
viewer). 1.x's `MediaHandle` (bulky cells on disk) is the other half.

## M12. Two small ones

- **A failed step says why. Ran:** a step whose every call raised
  `RuntimeError("boom")` has `StepState(state='failed', reason=None,
  problems=())`; the error is only in each cell's `CellState.reason`. Ask: the
  step's state summarises its cells' errors (*"2 of 2 calls failed:
  RuntimeError: boom"*).
- **A pick on an unrun step is silent. Ran:** `wf["r"]["tmp"]` where `r` is a
  source not yet run: `staged`, no problem, no warning. Once `r` has run:
  `C2`. Ask: a warning that `r`'s columns are unknown until it runs, so
  "never silent" holds before the run too.

## M13. At 2.0, the old engine leaves

The new and old APIs both export `Kernel`, `Tool`, `mod`, `wf`, `res` with
different meanings, so the app can't use both. This fits the owner's "all at
once; this will be a full version change". Recommended: at 2.0 core's
top-level names are the new core's (M1), the old engine is removed from the
package, and the core-asks probe ported to the new core (§9 piece 7) is the
gate.

## M14. The contract, and how the app pins core

How the app will consume what core produces (§7 of app-surface.md); listed
so core knows what the app depends on:

- **Decided** (owner): core, backend and frontend stay isolated. Core stays a
  read-only submodule of the app (`external/simple-steps-core`); its commit is
  the pin.
- The app adds `scripts/bump_core.py <tag>`: checks the submodule out at the
  tag, writes the same commit into `pyproject.toml`, regenerates
  `frontend/src/contract/` from core (TypeScript types from the messages' JSON
  Schema, the corpus, a `VERSION` stamp), rebuilds the UI, runs both test
  suites. Preflight checks the stamp against the submodule.
- So the app asks of core: the messages as dataclasses with a generated JSON
  Schema and a **contract version** (§7.1); the corpus as files (§7.2); a
  tagged release per version the app may pin.
- The browser's language layer (Pyodide) is the wheel of the core the server
  has installed, served by the server, so it can't disagree with it.

---

## What stays in the app

Sessions (the cookie), the kernel manager (which kernels are live, freeing
idle ones, per user), the server (WebSocket, files, auth), the workspace and
file manager, UI settings and palettes, the agent, the CLIs, and the UI
rendering of cells. Its `App(…)` keeps serving; its declaring half becomes
core's `Catalog` (M5). The `Folder` resource (`res["workspace"]`) stays in the
app, declared with core's API (M3).

## The app's standard tools

`operations.py` declares eleven. Recommended: retire the seven core now does
or that run text:

| App tool | Core instead |
|---|---|
| `filter_rows` | `mod.filter` / row conditions |
| `cast_column` | `convert` |
| `unpivot` | `unpivot` |
| `sample_rows` | `core.take` |
| `load_csv` | `load_table` |
| `to_rows` | a data step, `k["x"] = [...]` |
| `add_column` | a pick method or a `map`; it runs `DataFrame.eval` on user text, which core's "never run" rule excludes |

`extract_json`, `flatten_json` and `format_string` move to the app's examples.
Nothing here asks anything of core.

## The app's shims this closes

| Shim | Closed by |
|---|---|
| C18 (description from the docstring) | M2 |
| C33 (the tool's signature) | M2 |
| C34 (`check_modifier`, `shape_verbs` internal) | M5, M9 |
| C36 (a retired `name=` setting listed) | M5 |
| C45 (a selection error raised as the wrong class) | M9 |
| K23 (cancel) | M8 |
