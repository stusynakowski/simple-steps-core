# The app's surface on the new core

> **2026-12-01, the design for roadmap step 2**, agreed with the owner in
> conversation ("yes. please."). Each piece still lands small, its behaviour
> confirmed first (CLAUDE.md).

## 1. What the owner wants

- **One library, three ways in**: the UI, an interactive Python session
  (IPython, a notebook), and a Python script. The same workflow, the same
  answers.
- **The app pulls the parser from core.** A formula typed in the UI means
  exactly what the same line means in a terminal; the app keeps no parser of
  its own (its `operation_formula.py` goes).
- **Shorthand and longhand.** The reader takes both: `to_f[mod.map()](wf["p"])`
  and `to_f[mod.calls.each_row(), mod.output.place("row")](temp=wf["p"]["temp"])`.
- **Changes in core reach the frontend** without being reimplemented: tool
  docs, the words, the parser, the rules.
- **Most computation on the server**; checking (what a step would be before
  it runs) in the browser, so typing and selecting never wait on the API.
- **Many kernels**: many workflows, many users.
- Tools and resources are declared in Python on the server; the browser never
  needs their code, only their description.

## 2. Three layers

| Layer | Holds | Runs |
|---|---|---|
| **Core's language** | the words and components, the reader (shorthand and longhand, by Python's grammar, never run), the printer, the resolver, the conditions, the plan from schemas, the catalog's description. **No pandas, no data, no tool code** | the browser (Pyodide, in a worker) **and** the server: the same Python |
| **Core's engine** | tables, running, the store, lineage, saving and loading, users' tools, pandas | the server |
| **The app** | the UI; a thin server: sessions, the kernel manager, the WebSocket, files, auth, the agent | each in its own place |

The server is the authority: the browser checks, the server re-reads every
edit with the same core and its answer stands.

## 3. The server: many kernels

```
App (the server; the app's code)
 ├─ Catalog: tools, resource types, ready-made resources (shared, read-only)   core
 ├─ Kernel manager: which kernels are live, per user and session              the app
 │   └─ Kernel(catalog): one workflow's running state                         core
 │        results (the store) · live resources · runs · version · events
 │        └─ its Workflow: the recipe                                         core
 │             steps (canonical) · resource specs · sections · staged state · log
 └─ Transport, auth, files, the UI                                            the app
         clients attached to a kernel: browser tabs, other users, Python sessions
```

*Updated 2026-12-01 (D28, D33, D37): the kernel is the parent, made from a
catalog, and creates its workflow; one workflow per kernel.*

- Kernels are isolated; a run in one never blocks another.
- Each kernel has a **version**; every edit carries the version it was made
  on, and an edit on an older one is refused: the client re-checks on the
  new state and retries. Two users, or a user and a Python session, edit one
  workflow safely.
- Events go to the clients attached to that kernel only.
- A Python session attaches like any client: in the server's process
  (`app.kernel("study")`, with `app.serve(background=True)`), or over the
  network by URL.

## 4. On boot: what the server sends

| When | Sent | Size, caching |
|---|---|---|
| page load | the app's JS; core's language layer as a wheel for Pyodide, versioned by core's version | a few MB once, cached |
| the socket connects (after auth) | `hello`: server, core and contract versions; who you are; the workflows you may open | small |
| a workflow is opened | `catalog`: each tool and resource type (name, parameters, types, defaults, docstring, extras) | once per catalog hash |
| | `snapshot`: the kernel's version; each step's name, its text as typed, its canonical text, what the resolver said, state, problems, warnings, and **schema** (columns, types, rows, `rows_of`, `rows_from`); the resources defined (no secrets) | small: no data |
| scrolling | `view`: the visible rows and columns of a step, with their cells' states and lineage | on demand |

## 5. What the browser computes, with no API call

| While the user… | Core's language layer in the browser |
|---|---|
| types a formula | reads it (shorthand or longhand), opens it, checks it, plans it from the schemas: **what assigning it would give** (columns, types, rows), problems underlined at their column, what was chosen and why |
| types, in the editor | completions (the words, the catalog's tools, the steps, each step's columns); a tool's docs on hover |
| selects cells | builds the `Pick` and prints it (`wf["p"][0:3]["x"]`), for a formula |
| changes a step | re-plans the steps after it: which would turn invalid, before committing |
| looks at loaded data | sorts and filters for display; highlights lineage from what is loaded |

Until the worker is ready, checking is asked of the server: the same function.

## 6. What is sent to the server

| Kind | Messages | The server |
|---|---|---|
| **edits** (with the kernel's version) | declare a step `{name, text}`; delete, rename, move; define a resource `{type, settings}`; edit a cell; clear | reads the text with core, applies it, bumps the version, sends an event to every client attached |
| **runs** | run a step, run all, cancel | runs on the kernel's worker, progress cell by cell |
| **reads** | `view` a page; a cell's detail (recipe, lineage); upload a file; save, load | answers from the store and the data |

**From the server, to every client attached:** a step changed (by whom: a
user, another user, a Python session), a state changed, progress per cell, a
schema observed after a run, the new version.

## 7. Keeping the two in step

1. **The messages are dataclasses in core**, with a JSON Schema generated from
   them and a contract version. The app generates its TypeScript types from
   it: a field renamed in core stops the frontend compiling.
2. **A corpus of cases, written by core's tests**: this text, these schemas,
   this catalog → exactly this checked result. The frontend's tests read the
   same files. A change in core's answers shows as a diff in the corpus.
3. **The core-asks probe, ported to the new core**, gains the contract's
   tests and runs in `scripts/sweep.py`: a change in core that would break
   the app fails in core.
4. **One script in the app** bumps the core pin, regenerates the types and
   the corpus, and runs the app's tests, with one end-to-end test (start the
   server, type a formula, see what it would give).
5. **Versions in `hello`**: a frontend built for another contract says so.

## 8. Exactly as in a terminal

- **Python names in core** for everything the reader reads: `wf`, `res`,
  `cols`, `row`, `mod`, `core`, `group`, `window`, `key`, the combines and
  table verbs, the methods on picks.
- **`read(text, catalog)`** builds the object Python builds for the same line
  (an expression, or a shorthand as written), by Python's grammar, never
  running it; anything else refused, naming what and where.
- **The parity property**: for generated surface text,
  `read(text) == eval(text)` with core's names in scope. Any disagreement
  fails core's checks.

## 9. Decided (owner, 2026-12-01), on the app's asks (016, `core-handover/app_to_core.md`)

| # | Decided | So |
|---|---|---|
| D1 | **A plain call of a tool runs its function**: "users might want to invoke a function but just want to explore before they decide to make it a step" | `scale(3)` → the function's answer; a step always has brackets, `scale[mod.map()](…)`; `read` refuses a bracketless call, naming the fix |
| D0 | **A step is an expression defined in a workflow object, in the canonical form `tool[modifiers](args)`** (owner, 2026-12-01: "there can be shorthand ways to write this but they need to be mapped to the core framework") | the kernel stores, saves, checks, runs and sends the canonical expression; the text as typed is kept beside it. **Assigning data is loading it** ("assigning a dataframe is basically loading the dataframe"): `k["p"] = df` opens into a load tool like any source, replacing canonical.md §4's "the value itself"; the value is made replicable from the text (owner, 2026-12-01: "since its already loaded into memory … you wouldnt be able to replicate the workflow. you could export it to a json string and load or save the dataframe and load it"; "inline when small, a file when not"): a small value that round-trips exactly through JSON is written into the text, `core.load_table(data='{"n": [1, 2]}')`; anything else is saved as Parquet in the session folder and loaded by path, `core.load_table(path="data/p.parquet")`, the file's hash in the run key. Never a live object bound in the expression. The tool's name and the size limit (proposed: about 100 cells) confirmed when built. **Every step expression is valid Python; not every Python expression is a valid step expression**: the reader takes only what opens into the canonical form |
| D10 | *(its "runs at once" refined by D27)* **Staging is assigning** (owner, 2026-12-01: "assigning the workflow stages it… if you dont assign it to a workflow object the expression would just be like any other expression you would run in python") | the kernel records the named expressions; `k["f"] = expr` stages it; then `k.run("f")`, `k.run_all()`, `k.run_section(…)`. **An expression whose arguments are all values runs at once**, like any Python call, attached to no workflow; **one with `wf[…]` or `res[…]` is a declaration**, staged by assigning it. Accepted edge: `k["f"] = to_f[mod.map()](temp=[1.0, 2.0])` typed in Python stores the result as data (Python ran it first), where the same text in the UI stages a recipe |
| D2 | **Exploring on the workflow's data: `k.explore(text, rows=…)`**, in the API (owner: "it might be needed in the api"; "both, as named") | the UI's "just run it": runs a formula with `wf[…]` picks on a few rows and returns the result; no step, no store, no version change. "Add as a step" sends the same text as an edit |
| D11 | **What assigning would give: `k.check(text)`** (owner: "both, as named"), its pure form `check_text(text, catalog description, schemas)` | the columns, types, rows, problems with spans, what was chosen and why, without staging; what the browser runs as the user types. (Was `stage(text, …)`: "staging" is assigning, D10) |
| D3 | **The new API lives in `simple_steps_core.lang`** (pure, no pandas) **and `simple_steps_core.engine`** until 2.0 | at 2.0 the top level re-exports what a terminal types; the old engine leaves (M13) |
| D4 | **The decorators are the app's: `@simple_step_tool` and `@simple_step_resource`** (owner: not `@tool`, which could be taken for MCP's; "core to use the app's existing spelling") | a resource's method is a tool when marked `@simple_step_tool` (M3); the app renames nothing |
| D5 | **A parameter's description is everything needed to run the tool well** | its type, default, required; choices from `Literal` and `Enum`; ranges and units from `Annotated`; its doc from a Google, NumPy or reST docstring; the tool's summary and body |
| D6 | **Resources: one live object per kernel**, built on first use from its spec; the catalog's ready-made ones may be marked shared | the run key holds `env("API_KEY")` by name, never the value (a new secret doesn't make results stale); a missing variable refuses the step, naming it; the spec is saved, the secret never |
| D7 | **Sections**: [sections.md](sections.md), the calls as proposed; `run_section` **uses what's there** | inputs outside it aren't run; a stale one is read as it is, with a warning naming it |
| D8 | **Spans: a side map from `read`** | `Expression` stays equal whether built by Python or read; each part's (line, start, end) beside it; problems point into it |
| D9 | **Tags `2.0.0a1`, `a2`, …** for each contract the app may pin; `2.0.0` at the switch | |
| D12 | **A workflow is declared whole, then run** (owner, 2026-12-01: "bind by name, re-check later") | on an input that hasn't run, each required parameter binds to the column of its name, said; the kernel keeps the shorthand and opens it again once the columns are known, so R5 or R6 shows on the step then; the table tools' column checks wait for the run too. **Not yet**: `drop` and `widen` with no column, which need the columns to open (refused, naming the fix) |
| D14 | **The load tool: `core.load_table(data=…)` inline, `(path=…)` from a file** (owner, 2026-12-01) | one tool, since both load a table; `path=` exists already |
| D15 | **Inline up to about 1,000 cells** (owner: "about 1,000 cells") | a larger value, or one JSON wouldn't keep exactly (dtypes, dates, gaps), is a Parquet file |
| D16 | **A valid workflow starts only from literals or resources** (owner, 2026-12-01: "in order to be a valid workflow we need to start with literals or resources. so we would need to save this first then read[] before the workflow is valid"; replaces "held in memory, written at save") | a step's values come from its text (a literal: inline `load_table(data=…)`, a `path=`) or from a resource (`res[…]`). A table only in memory (`k["p"] = big_df`, past the inline limit or not exact in JSON) is staged but **invalid**, its problem naming the fix: save the session, which writes it to a file; from then on the step reads that file (`load_table(path=…)`) and is valid |
| D17 | **`drop`, and `widen` with no column, on a step that hasn't run: accepted, opened once it runs** | staged and held as written, its state saying it waits for the input; a missing column then shows as a problem on the step (as D12) |
| D18 | **The run defaults of 2026-11-29, confirmed** (owner, 2026-12-01) | `keep_if` on a failed test keeps the row, every cell marked failed; a gap in a group-by column is its own group; a list unnested into columns is named `var0`, `var1`, … **only when its items have no names of their own**: a dict's keys or a record's fields, when valid names, are used |
| D19 | **A spread's errors fail the row**, confirmed ("typically yes and it should be explicit how it was inferred") | the failure says how the binding was inferred: which cell went to which keyword |
| D20 | **How a tool sees a pick: the pick says which cells, the calls how many, the input what each call sees** (owner: "a good question to ask is how the tool interprets pick") | the pick never changes meaning; the parameter's type (or `nest(form=…)`) decides the form each call gets. So `each_column()` takes no argument: its columns are the pick's |
| D21 | **`sweep`, as built, confirmed** | one call per combination of settings; the selection given whole to every call; a row per combination, a column per swept parameter beside the result |
| D22 | **An edited file makes its step stale, by content hash** (owner, 2026-12-01) | the step's spec stays as written; the file's content hash is an input version in the run key, like a data step's (changes today's size and change time in the spec) |
| D23 | **`map` is for the grid, not the elements in a cell** (owner, 2026-12-01: "we would want to prepare a table before we map. map is for the grid. not elements in the cell. unless we prepare the table accordingly") | an expression run at once on values (D10): a DataFrame is a table, its rows the grid; any other value (a list, a dict, a number) is passed whole, one cell. So `to_f[mod.map()](df)` maps over df's rows; `to_f[mod.map()](temp=[1.0, 2.0])` is refused, no rows, naming the fix (make a table first) |
| D24 | **A ready-made resource is per kernel unless the developer marks it shared** (owner, 2026-12-01) | `shared=True` builds it once for every kernel (a connection pool, a read-only client); the user can't change it |
| D25 | **A ready-made resource's locked settings are the ones the deployment names** | `Loaded(ClinicalDB, url=…, api_key=env("DB_KEY"), locked=["url"])`: listed settings shown read-only, an edit changing them refused; a secret (`env`) always locked |
| D26 | **A session that can't rebuild a resource still loads** | the resource shows failed with why (a missing type, a missing variable); only the steps using it are invalid, naming it; `env()` is read when the live object is built, so a variable set later fixes it without reloading |
| D27 | **Whether a values-only expression runs at once depends on the tool: `@simple_step_tool(run_at_declaration=False)`** (owner, 2026-12-01: "it depends on the function. but in some cases like literal definitions it can just run. add to the decorator … run at declaration equal to false. especially during mapping or other long processes"; refines D10) | by default an expression is a declaration and never runs on its own, not even to show itself; `expr.run()` runs one whose arguments are all values (D23: a DataFrame is a table, anything else one cell); assigning it to a kernel stages the recipe, as the UI does, so Python and the UI agree. A tool declared `run_at_declaration=True` (a cheap literal definition) runs at once when called with values only, and its result is what's assigned. With `wf[…]` or `res[…]` an expression is always a declaration. **The flag marks a tool the frontend can run itself** (owner: "if it is built into the frontend and can run it then it's run without staging"): so it must be runnable by the language layer in the browser, a condition to check when the browser runs tools. **Built** 2026-12-01 (5b): `expr.run()` on an expression or a shorthand; a person's `tool[…](…)` runs a marked tool at once; core's own construction and both readers only build (`declare`), never run; the kernel given such a tool's text runs it, as Python does with the line |
| D28 | **The workflow and the kernel are separate** (owner, 2026-12-01: "i want to make sure the kernel and the workflow are separate") | **`Workflow`** is the recipe: the named steps in order, each a canonical expression (data as `load_table`, D0), sections, resource specs (type, settings, `env` names; no secrets, no live objects); pure language (in `lang`), saved and replicated, checkable in the browser. `w["f"] = …` stages a step; `w.define("db", ClinicalDB, …)` a resource spec. **`Kernel(workflow, catalog)`** runs it: the results store, the live resources (built on first use), runs, versions, the lock, events. Several kernels may run one workflow. Changes D0's "the kernel is the workflow object" |
| D29 | **A deployment's ready-made resource is `Loaded(…)`** (owner, 2026-12-01; the app's name) | `Loaded(ClinicalDB, url=…, api_key=env("DB_KEY"), locked=["url"], shared=True)` (D24, D25) |
| D30 | **A secret setting is `env("KEY")`** (owner, 2026-12-01) | read from the environment when the live object is built; saved by its name only (D6) |
| D31 | **A workflow brings its own kernel; `w["d"]` is a step handle** (owner, 2026-12-01: "i would want to potentially run steps in the workflows as well like w[\"example\"].run()") | `w["d"].run()`, `.state`, `.table`, `.text`, `.expression`, `w.run_all()`, on `w.kernel`, built on first use; `Kernel(w)` stays for hosting several, each with its own results |
| D32 | **The handle is a pick of its own workflow; `wf` is the workflow it's assigned to; workflows are isolated** (owner: "wf being the default but the name of its own workflow would work too; the workflows would need to be isolated") | `double[mod.map()](w["p"])` means `double[mod.map()](wf["p"])` and prints so; a step of one workflow used in another is refused, naming it |
| D33 | **One workflow per kernel** (owner, 2026-12-01) | the app's kernel manager holds many kernels; several workflows mean several kernels; a kernel is one workflow's running state (results, live resources, runs, version, events). **The name stays `Kernel`** (owner, 2026-12-01): narrower than Jupyter's kernel (a Python process holding everything); one process holds many of ours |
| D34 | **A step's staged state is the workflow's** (owner: "staging is a part of the state of the workflow") | its canonical text, what was said, its plan from the types, its problems, known with no kernel: `w["d"].plan`, `.problems`, `.said`; a kernel adds what running tells: results, staleness, observed columns (the current state) |
| D35 | **The workflow logs its changes, saved with it** (owner: "we should log the state of staged data") | each change an entry: its version, what changed, the text as written, the canonical text, what was said, the problems then, who, when; `w.version`, `w.log`, `w.log_since(v)`: versions, events, undo and replay from one log |
| D36 | **Who made a change: a label the client gives** | `with w.as_client("ann · tab 2"): …`; "python" by default; recorded, never checked (auth is the app's) |
| D37 | **The kernel is the parent; its workflow comes from it** (owner, 2026-12-01: "the kernel should be the parent class then and I would like to instantiate a workflow from it") | `k = Kernel(tools=[…], resources=[types], loaded={…})`, `w = k.workflow`, `w["d"] = …`, `w["d"].run()` on k; `Kernel(workflow=w)` for another kernel on one workflow (D28); `live=` objects given as they are; `resources=` means types everywhere. One workflow per kernel stays (D33) |
| D38 | **Any way of writing a step is fine when it maps deterministically to one canonical form** (owner, 2026-12-01: "so the python is fine provided there is a clear deterministic mapping between the python expression and the canonical form?" — "yes") | The mapping is decided only from what is known when written: the expression, the tool's declared signature, each pick's shape (a cell, a column, a table); never the data's values (a by-name binding before its input has run is provisional, D12, and checked when it runs). Every choice is said. Python keeps its own meaning: a call with only values runs the function (D1); a call with a `wf[…]` or `res[…]` argument, which can't be a function call, is a step (cleanup.md X1). Python, text, opening twice and reading the canonical text back all give the same canonical text: checked by running (cleanup.md §1). When two readings fit: cleanup.md Q1 |
| D39 | **The step object** (owner, 2026-12-01: "what is our object model of the step? please document it"; "no more contradictions") | `w["f"]` is the step and, inside an expression, the reference to its cells (D32); `.recipe` what it is, `.state` what is known about it (before a run its plan, after its cells: one view), `.data` its values, `.history` what happened to it, `.run()`: the only way to ask about a step (the kernel's and the workflow's per-step getters are core's internals); narrowed, still the step; equal to `wf["f"]` by address; never iterated or computed with (refused, naming the fix); a pick assigned as a step is a linked copy (blocks.md §1). [step.md](step.md) |
| D40 | **The owner's step model** (owner, 2026-12-01: "step_name (key), status, notes, expression just the expression, output: data … state a mirror image that helps us do cell referencing for lineage and other cell wise status; we can run it, we can clear it, we can refresh it"; "history is fine, up to a certain memory") | `w["f"]`: `.name`, `.status` (the overview), `.notes`, `.expression`, `.output` with `.data` and `.state` (the ledger), `.history` (bounded), `.run()`/`.clear()`/`.refresh()`; the output exists from staging and each run overwrites it. Supersedes D39's member names; [step.md](step.md) §4, [plan.md](plan.md) piece 1 |
| D41 | **The grid conventions** (owner, 2026-12-01: "these are the rules i want to edge in stone… ensure it feels like excel when pass a grid"; "this is our convention for inferring the canonical form") | a written verb wins; else the reference's shape × the parameter's type gives the one reading; a row → a dict, a column → a list (or the collection named), a table → a DataFrame; per-row arguments share rows; a returned value lands in one cell unless spreading is written; ambiguity refused, lightest fix first. [rules.md](rules.md) §0 |
| D42 | **The canonical form is always fully explicit** (owner, 2026-12-01: "we can also save canonical form as well to ensure there is no ambiguity" — "yes. it always should") | the stored form names exactly the cells every binding reads; every shorthand (a take in a tool's brackets, a reference assigned as a step) opens into its full form, said; the written form and what was said go to the log. [step.md](step.md) §7, [plan.md](plan.md) piece 2 |
| D43 | **The step's data** (owner, 2026-12-01: "lets do step.data, this will be the component holding all of these components"; "i like ledger being the name of the object containing references and meta data, history…"; "i want the sheet to contain the values loaded now in the cell, or references… it will certainly be a data frame"; "i want the ledger to contain the sheet state; the ledger will be used to present the current sheet"; "I dont like outputs since we dont want to mix terms") | `w["f"]` holds `name`, `notes`, `expression` (`written`, `text`, `said`, `tool`, `modifiers`, `arguments`, `reads`) and `data`: `data.ledger` (the sheet's state and the mappings, never values: state, storage, rows, calls, columns, read, runs with the plan as the run not yet made, status, history; DataFrames, small, always in memory) and `data.sheet` (what's presented: a DataFrame whose cells hold their value, a reference, or a marker; the ledger presents it). "Ledger" takes this meaning (retired in 1.x); "output" isn't a noun; an entry is a run. Supersedes D40's `.status` and `.output`. [step.md](step.md) §4–§5 |
| D44 | **One kernel, its workflow, each step's ledger; everything by identity; undo** (owner, 2026-12-01: "we agreed one instance of a kernel to one workflow; the workflow is contained in the kernel and the ledger will interface with the kernel to actually execute actions"; "each step has its own ledger and that manages the state of the data"; "the workflow object contains all of the step objects… the sections and other meta data"; "a method to undo an action in the step"; "everything we manage is referring to the step's identity") | the kernel contains its workflow; the workflow its steps, sections, resources and its own ledger (add, remove, rename, move; `w.undo()`); each step a ledger (its chain of actions, runs by key, the plan, the pointer) and a sheet; changes are recorded and executed through the ledger, access only reads it; `w["f"].undo()`/`.redo()` for anything that changes its sheet (an expression set, data edited, a run, a refresh, a clear: "it undoes anything that changes the sheet"), each change recording what the sheet shows after it; everything refers to a step's identity, a name being a label; the ledger holds references, never data, and the kernel's data manager holds the data by id (owner: "it shouldn't contain the actual data, unless it's really small, just the references to the data stored in the kernel data manager"), the one exception a small data step inside its expression's text. **Retires** D28's second kernel on one workflow and the standalone workflow with a viewer (D34's means). [step.md](step.md) §0 |
| D45 | **`wf` is like `self`** (owner, 2026-12-01: "note wf is like self, that would be the convention… I want wf to be the generic term, though you could use the workflow's name how you wanted it too… I would treat wf like self in a step expression") | in a step's expression, `wf["p"]` is the convention: "the workflow this step is in"; the workflow's own name works too and is stored as `wf` (D32); outside an expression, the workflow's own name (`w["f"].run()`). Docs and examples write `wf` inside expressions. Settles the naming question left open after D39 |
| D13 | **The app's examples are core's acceptance tests** (owner: "start with the basic python examples… the workflow should be just the minimum script… one line defines the necessary step") | `tests/acceptance/<example>/`: the tools, the saved workflow in the new syntax, its Python twin (one line per step, nothing redundant), run three ways that must agree (Python, text, saved and loaded; the API's `handle` when it exists) and against the old engine running the app's formula |

## 10. The order of work

*Superseded 2026-12-01 by [plan.md](plan.md), the one order of work; this section stays as the record of what was built. Rows below name the step handle's members as they were then (`.table`, `.plan`, `.problems`): today's are in [step.md](step.md) §4.*

The app's asks (016) folded into the pieces above. M3 needs M4 (the plan
reads a resource's type from its spec); M6 needs M7 (sections kept valid
through the edits).

| # | Piece | Asks | Where |
|---|---|---|---|
| 1 | `wf` and `res` in Python. **Built** 2026-12-01 (`tests/canonical/test_python_names.py`) | | core |
| 2 | `read`, shorthand and longhand, the parity property. **Built** 2026-12-01 (`tests/canonical/test_read.py`) | | core |
| 2b | the app's `basic` example, `table-tools`, as an acceptance test (D13); declaring before running (D12); plans kept until the workflow changes (planning was exponential in steps not yet run). **Built** 2026-12-01 | | core |
| 2d | data as a load tool (D0, D14–D16): `load_table(data=…)` up to about 1,000 cells when JSON keeps it exactly; else invalid until saved, then `load_table(path=…)`; every step canonical and replicable from its text, a workflow starting only from literals or resources. **Built** 2026-12-01: a data step's text is `core.load_table[mod.calls.once(), mod.output.unnest(into="table")](data="…")` (the canonical text writes strings in double quotes, so the JSON's quotes are escaped) and assigning that text gives the same step; only in memory, the step and its readers are invalid (RW1) until `k.save`, then `(path="tables/…/table.parquet")`, which `load_table` reads exactly; an edit keeps the text in step | | core |
| 2e | a file's content hash in the run key, not its size and change time in the spec (D22); a spread's failure says how it was bound (D19). **Built** 2026-12-01: a touched but unchanged file keeps its step current; a changed one makes it stale, "the file 'x.csv' changed"; hashes kept on the kernel by (path, size, change time); a failed call through a spread says what the cell gave ("row's cell spread into keywords: weight") | | core |
| 2f | the other `basic` workflow, `all-orchestrations` (44 steps). **Built** 2026-12-01: all 44 complete three ways (Python, text, saved and loaded); against the old engine every step the same, or different for a named, decided reason (lineage isn't data; expand keeps the input beside, V10; a step names its column; the fold is `.sum()`, and refused under `auto`). It found two bugs, fixed: two steps with one expression shared a result; `zip_` didn't follow lineage through another zip | | core |
| 2c | `drop` and `widen` on a step that hasn't run, accepted and opened once it runs (D17). **Built** 2026-12-01: the step is staged, "waits for 'p' to run"; running it runs p first; its text is what was written (`surface_text`, which `read` gives back exactly: a property); saving keeps what was written for it and for a step bound by name (D12), so a loaded session checks them again; the other `basic` workflow, `all-orchestrations` (44 steps) | | core |
| — | **Phase 1 (the `basic` example) done** 2026-12-01; images and plots come with cell types (M11) | | |
| 3 | `lang` and `engine` importable apart, a lazy top level, `lang` pandas-free (`types` split, `plan` from schemas), a test it never imports pandas | M1, D3 | core |
| | **Built** 2026-12-01: `simple_steps_core.lang` (reading, the canonical form and text, the resolver, the conditions, the plan from schemas) imports no pandas, numpy or old engine, tested in a fresh process; `simple_steps_core.engine` (the kernel, tables, running, the store); the top level loads the old engine lazily (PEP 562), whole and in its order on first use or on importing any of its modules, so 1.x is unchanged; the language's modules import pandas only inside the functions that read or make DataFrames | | |
| 4 | a failed step says why; a pick on an unrun step warns its columns are unknown | M12 | core |
| | **Built** 2026-12-01: a failed step's reason, "2 of 2 cells failed: RuntimeError: boom" (the commonest error); a pick of a column on a step that hasn't run is staged with a warning, "'r' hasn't run: its column 'tmp' is checked when it runs", and is C2 once it has. **Phase 2 done** | | |
| — | **Phase 3: the interactive components' direction**, [ui-components.md](ui-components.md) (UD1–UD5) and [ui-requirements.md](ui-requirements.md) (scoped). **Details still to be worked out (owner, 2026-12-01): placeholders only for now**: `ui=` and `panel=` accepted and carried (piece 5), an empty cell-type registry hook (piece 14); the rules UC1–UC8 and the components themselves wait for the details | | |
| 5a | **Built** 2026-12-01: `@simple_step_tool` (in `lang`), with `name=`, `ui=`, `panel=`, `extras=`; a tool reads and runs like its function (`to_f(3.0)`, its `__name__`, `__doc__`, signature), a step always has brackets (both readers refuse `to_f(…)` alone, naming the fix); each parameter described from its types and docstring: Google, NumPy or reST docs, choices from `Literal`/`Enum`, a range from `Annotated` marks with `ge`/`gt`/`le`/`lt` (annotated-types' convention, read by attribute, no dependency); `ui=`/`panel=` carried, not checked; extras under a namespace, literals only, and the tool's code hash skips its decorators so they're never hashed. An expression with no modifiers is written `tool[()](…)` in Python | M2 | core |
| 5 | `@simple_step_tool`: placeholders for `ui=` and `panel=` (carried, unchecked); the description (D5), `extras` under a namespace and never hashed, the plain call (D1), a values-only expression run at once (D10) | M2 | core |
| 5c | **`Workflow` and `Kernel` apart** (D28): the workflow in `lang` (steps as canonical expressions, opened against the schemas the plan states; resource specs; sections later), the kernel in `engine` taking a workflow and a catalog, re-opening what it must once results are known (D12); a workflow saved as text, a kernel's results beside it. A refactor of `kernel.py`; behaviour unchanged, tests moved to the new spelling | D28 | core |
| | **Built** 2026-12-01: `Workflow` (`canonical/workflow.py`, in `lang`, no pandas to import it) holds the steps and stages them (`w["f"] = …`, `w.edit(…)`), opening a step against its kernel's schemas (what has run, else the plans) or, run nowhere yet, the plans alone; `Kernel(w)` (in `engine`) runs it, told of every change, so two kernels on one workflow both see an edit; no editing shortcut on the kernel. The acceptance pipelines are the minimal script: `w = Workflow(tools=…)`, one line per step, `Kernel(w)`. Saving still writes one folder for a kernel (the workflow and its results); a workflow saved on its own comes with the messages (piece 12) | | |
| 5d | the step handle and the workflow's own kernel (D31); the handle as a pick, workflows isolated (D32). **Built** 2026-12-01 | D31, D32 | core |
| 6a | **Built** 2026-12-01: `env("KEY")`, `@simple_step_resource` (a class's settings described from its `__init__`, as a tool's parameters; `ui=`/`panel=` placeholders); `Workflow(tools=…, resources=[types])`; `w.define("db", ClinicalDB, url=…, api_key=env("DB_KEY"))`, its settings checked against the type; the kernel builds the live object on first use, once (`k.resource`, `k.resource_state`: not loaded, ready, failed); a step's run key holds the specs it reads (env by name: a new secret isn't new work), and only those; a missing type or variable makes its readers invalid, named (RN1, RN2), a constructor's failure refuses the run, named (RN3); specs saved, a secret by its name only, and rebuilt on load (`Kernel.load(…, resource_types=[…])`), a type not given leaving only its readers invalid | M4 | core |
| 6b | `Loaded(…)`: ready-made resources, locked settings, `shared=` (D24, D25, D29). **Built** 2026-12-01: `Workflow(…, loaded={"study": Loaded(ClinicalDB, url=…, api_key=env("DB_KEY"), locked=["url"], shared=True)})` (the catalog's, piece 8); `res["study"]` with nothing defined; built per kernel, or once for every kernel when shared (held by the `Loaded`, the deployment's); `w.define("study", schema=…)` sets an unlocked setting, a locked one or any secret refused, a type refused; a ready-made resource never saved, a workflow's changes to it saved; loaded without it, its readers are invalid, named | M4 | core |
| 5e | the staged state on the workflow (D34); its change log, saved (D35), with who (D36). **Built** 2026-12-01: `w["d"].plan`, `.problems`, `.said` and `w.text("d")` from the types alone, no kernel made; every change (set, edit, define) an entry, `w.version`, `w.log`, `w.log_since(v)`, each with the text as written, the canonical text, what was said and refused then, who (`with w.as_client(…)`, "python" by default) and when; saved and loaded with the workflow | D34–D36 | core |
| 6 | resource specs: `@simple_step_resource`, settings, `env()`, ready-made resources, saving and rebuilding, the run key (D6). **A short design first** | M4 | core |
| 7 | a resource's methods as tools, `res["db"].query[…](…)` | M3 | core |
| | **Built** 2026-12-01: a method marked `@simple_step_tool` on a resource's type is a tool on each resource of that type, `res["llm"].ask[mod.map()](wf["p"])`, its parameters without `self`, run on the kernel's live object; its text `res["llm"].ask[…](…)`, read back against the workflow's resources (and on load); its resource counts for staleness. The class still works as plain Python (a marked method binds like any method). A method not marked, or no such resource, refused naming what there is. Names core asks of any value (`value`, `run`, `text`, `tool`, …) can't be used as `res[…].<name>` | | |
| 8 | `Catalog`, shared, read-only; `describe()` as plain data | M5 | core |
| | **Built** 2026-12-01: `Catalog(tools=[…], resources=[types], loaded={…})` in `lang`, read-only once made; `Kernel(catalog)` creates its workflow from it (`tools=`/`resources=`/`loaded=` build one on the spot); `k.catalog`, shared by every kernel made from it. `describe()`: plain, JSON-safe data: each tool (summary, docs, each parameter's type, default, required, docs, choices, range; its return; extras; whether it has a panel or runs at declaration), each resource type (its settings, its tools), each ready-made resource (a secret by its name only, what's locked, whether shared), core's words, and a version that changes when any of it does. **Phase 4 (declaring) done** | | |
| 9 | the edits: insert, move, remove, rename (rewriting the picks) | M7 | core |
| | **Built** 2026-12-01, methods of the workflow (owner: "make these methods in the wf object"): `w.insert(i, name, value)` (never before what it reads), `w.move(name, i)` (never breaking an order), `w.remove(name)` / `del w[name]` (refused while read, naming the readers; `force=True` leaves them invalid, naming it), `w.rename(old, new)` (every pick that reads it rewritten, its own column with it: `wf["d"]["d"]` → `wf["e"]["e"]`; it runs again, its column renamed); each logged. A property: any edits give the workflow written fresh in its order, the same texts, states and outputs | | |
| 10 | sections ([sections.md](sections.md)) | M6, D7 | core |
| | **Built** 2026-12-01, methods of the workflow: `w.section(name, first=, last=)`, `w.unsection`, `w.rename_section`, `w.sections`, `w.section_of`; kept consecutive through every edit (inserted or moved between two members joins, moved elsewhere leaves, the same place stays, removed shrinks, its last removed takes the section with it, said in the log; renamed stays), each logged, saved. The kernel's `k.run_section(name)` runs only its steps, an input outside read as it is (a stale one said in the warnings, one that never ran stopping its reader, named), its results kept under the versions read; `k.section_state(name)`: its worst state, what needs a run, the step it ends with. A property: any edits keep every section consecutive, each step in one. **Phase 5 (editing) done** | | |
| 11 | `k.check(text)` and its pure form `check_text(text, catalog description, schemas)` (D11), spans (D8), `k.explore` (D2) | M9 | core |
| 12 | the messages as dataclasses, the JSON Schema, the corpus; tags (D9) | M14 | core |
| 13 | one app-facing interface: snapshot, view, a cell's recipe, versioned edits with who made them, events, the lock, the run worker, cancel | M8 | core |
| 14 | cell types: the registry (on the catalog, never module state), a summary, a preview | M11 | core |
| 15 | a store kept on disk | M10 | core |
| 16 | the core-asks probe ported, with the contract's tests: the gate for 2.0 | M13 | core |
| 17 | the server as a thin adapter; the kernel manager; the bump script; checking in the browser (Pyodide) | | the app |
