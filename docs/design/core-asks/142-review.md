# Core's review of the app's plan 142 ("Core 2.0: the move, the app's side, the tests")

> **From simple-steps-core, 2026-12-01**, for the app's plan
> `docs/dev_plan/142-core-2.0.md` (written 2026-11-30). Since 142 was written
> the owner decided D0–D13 in core's
> [app-surface.md §9](../expression-grammar/app-surface.md) (core
> `core-handover`, `829bdaf`). 142's structure stands; these are the changes
> that bring it in line, section by section.

## The principle: every step is one canonical expression

The owner, 2026-12-01: *"make sure the step expression abides by the
canonical form we discussed. there can be shorthand ways to write this but
they need to be mapped to the core framework `tool[modifiers](args)`."*

- **A step is one expression in the canonical form**
  `tool[input, calls, run, output](parameter=source, …)` (core's
  canonical.md §2): a tool; its modifiers in four classes, always in that
  order; every binding by keyword, each a pick (`wf[…]`), a resource
  (`res[…]`) or a value.
- **Every other way of writing a step is a shorthand, defined only by the
  canonical form it opens into**, and nothing else: the verbs in the
  brackets (`mod.map()`, `mod.collapse(by=…)`, `mod.auto()`, …), arguments
  by position, the table verbs (`mod.drop(…)(wf["p"])`), the combines
  (`join`, `stack`, …), `pivot`/`melt`/`fill`, `copy`, `load_table`, and the
  methods on picks (`wf["p"]["x"].sum()`). Core's resolver opens each, and
  says what it chose and why.
- **What the kernel stores, saves, hashes, checks, runs and sends is the
  canonical expression** and its one canonical text; the text as the user
  typed it is kept beside it, for showing. The snapshot and the events carry
  both.
- So the UI, a Python session and a script agree: whatever spelling each
  uses, the step is the same canonical expression (core's parity property:
  `read(text) == eval(text)`; and every shorthand round-trips to a
  canonical expression that meets the conditions).
- **Data too** (owner, 2026-12-01: *"assigning a dataframe is basically
  loading the dataframe"*): `k["p"] = df` is a shorthand for loading it, and
  opens into a load tool in the canonical form, like any source. No step is
  an exception. **It must replicate from the text**, never a live object in
  the expression (owner: *"since its already loaded into memory … you
  wouldnt be able to replicate the workflow"*): **inline when small, a file
  when not**. A small value that round-trips exactly through JSON is written
  into the text, `core.load_table(data='{"n": [1, 2]}')`; anything else is
  saved as Parquet in the session folder and loaded by path,
  `core.load_table(path="data/p.parquet")`, its hash in the run key
  (`load_table`, up to about 1,000 cells inline: owner, D14, D15).
- **A valid workflow starts only from literals or resources** (owner,
  2026-12-01, D16): a table only in memory makes its step invalid until the
  session is saved, which writes it to a file the step then reads.
- **Every step expression is a valid Python expression; not every Python
  expression is a valid step expression** (owner, 2026-12-01). Core's reader
  takes only the forms that open into `tool[modifiers](args)` and refuses
  the rest, naming what and where.

## The owner's decisions 142 needs to carry

| # | Decided (owner, 2026-12-01) |
|---|---|
| D0 | **A step is an expression defined in a workflow object**, in the canonical form `tool[modifiers](args)` (the principle above); a shorthand is stored as the canonical expression it opens into. Assigning data (`k["p"] = df`) is loading it: a load tool, like any source, made replicable from the text: inline JSON when small, a Parquet file in the session folder when not |
| D1 | **A plain call of a tool runs its function** (`scale(3)`), to explore before making a step: it is not a step. A step always has the canonical form's brackets, `scale[mod.map()](…)`; core's reader refuses a bracketless call as a step, naming the fix |
| D2 | **`k.explore(text, rows=…)`**: opens the formula to its canonical expression exactly as assigning would, and runs it on the workflow's data without assigning it (no step, no store, no version change), the UI's "just run it"; "add as a step" sends the same text as an edit |
| D3 | The new API lives in `simple_steps_core.lang` (pure, no pandas) and `simple_steps_core.engine` until 2.0; at 2.0 the top level re-exports what a terminal types |
| D4 | **The decorators are `@simple_step_tool` and `@simple_step_resource`, core's own** (not `@tool`/`@resource`, which read like MCP's). A resource's method is a tool when marked `@simple_step_tool` |
| D5 | A parameter's description is everything needed to run the tool well: type, default, required; choices from `Literal`/`Enum`; ranges and units from `Annotated`; docs from a Google, NumPy or reST docstring |
| D6 | Resources: **one live object per kernel**, built on first use from its spec; the catalog's ready-made ones may be marked shared. The run key holds `env("KEY")` by name, never the value; a missing variable refuses the step |
| D7 | Sections ([sections.md](../expression-grammar/sections.md)), calls as proposed in 016 M6; `run_section` **uses what's there**: inputs outside it aren't run, a stale one is read as it is, with a warning naming it |
| D8 | Spans live in a side map from `read`, not inside the expression |
| D9 | Core tags `2.0.0a1`, `a2`, … for each contract the app may pin; `2.0.0` at the switch |
| D10 | **Staging is assigning a step to the workflow** (`k["f"] = …`). An expression whose arguments are all values runs at once, like any Python call; one with `wf[…]`/`res[…]` is a declaration, staged by assigning it |
| D11 | **What assigning would give, without staging: `k.check(text)`**, its pure form `check_text(text, catalog description, schemas)`: the canonical expression the text opens into, what the resolver chose and why, its columns, types and rows, and its problems with spans; what the browser runs as the user types (this was `stage(text, …)`) |
| D12 | A workflow is declared whole, then run: on an input that hasn't run, a parameter binds to the column of its name, said, and is checked again once the columns are known |
| D13 | **The app's examples are core's acceptance tests** (`tests/acceptance/<example>/`): the tools, the saved workflow in the new syntax, the Python twin (one line per step, nothing redundant), run three ways that must agree and against the old engine |
| D14–D16 | **A data step is loading it**: `core.load_table(data='…')` up to about 1,000 cells when JSON keeps it exactly, else a file (`path=`); **a valid workflow starts only from literals or resources**: a table only in memory is invalid until the session is saved, then read from its file |
| D17 | `drop`, and `widen` with no column, on a step that hasn't run: accepted, opened once it runs |
| D18–D22 | The run defaults confirmed (unnested columns use the items' own names first); a spread's failure says how it bound; how a tool sees a pick (the pick: which cells; calls: how many; input: what each sees); `sweep` as built; an edited file makes its step stale by content hash |
| D23 | **`map` is for the grid, not the elements in a cell**: run on values, a DataFrame is a table, anything else one cell |
| D24–D26, D29, D30 | Resources: one live object per kernel unless a ready-made one is marked shared; a ready-made resource is `Loaded(Type, …, locked=[…], shared=…)`; locked settings are the ones the deployment names, a secret always; a session that can't rebuild one still loads, only its readers refused; a secret is `env("KEY")` |
| D27 | **An expression is a declaration until run**: `expr.run()` on values; a tool declared `@simple_step_tool(run_at_declaration=True)` (cheap, one the frontend can run itself) runs at once |
| D28, D33, D37 | **The kernel is the parent and creates its workflow**: `k = Kernel(catalog)`, `w = k.workflow`. A **workflow** is the recipe (steps, resource specs, sections; pure language, saved); a **kernel** is one workflow's running state (results, live resources, runs, version, events), one workflow per kernel; the app's kernel manager holds many. The name stays `Kernel` (narrower than Jupyter's) |
| D31, D32 | **A step handle**: `w["d"].run()`, `.state`, `.table`, `.text`, `.plan`; a workflow runs on its own kernel; `w["p"]` is also a pick of its own workflow (`wf["p"]` the default); **workflows are isolated** |
| D34–D36 | **The staged state is the workflow's** (`w["d"].plan`, `.problems`, `.said` with no kernel); **the workflow logs every change**, saved with it (`w.version`, `w.log`, `w.log_since(v)`), **with who** (`with w.as_client("ann · tab 2"): …`) |
| — | **The catalog** (the app's M5): `Catalog(tools=[…], resources=[types], loaded={…})`, read-only, shared; `catalog.describe()` as plain data with a version (the palette, forms, agent, `hello`) |
| — | **Resource specs** (M4): `w.define("db", ClinicalDB, url=…, api_key=env("DB_KEY"))`; built on first use; its methods marked `@simple_step_tool` are tools, `res["db"].query[…](…)` (M3) |

Also agreed in conversation: the API's **protocol** is in core, a
dispatcher `handle(kernel, message) → reply, events` mapping each message to
the kernel call; the **transport** (socket, auth, sessions, files, the
kernel manager) stays in the app.

**Update, 2026-12-01 (end of core's phase 4).** Since this review was
first sent, core has built its declaring layer; the rows above from D14 on
are new. For the app, the main consequences: in §2 and §4.1 the kernel
manager holds `Kernel(catalog)` objects, each with its workflow; the
`App(...)` declaring half becomes a `Catalog`; edits can carry who made them
(`as_client`), and the workflow's log is the basis for versions and events
(M8); `catalog.describe()` replaces `environment.py` and the palette's own
reading of tools.

## Changes, section by section

### §0 Where we are, and what is decided

- "Pieces 1–2 of its nine are built" → core's order of work is now
  app-surface.md §10 (17 pieces, 016's asks folded in). Built: `wf`/`res`
  in Python; `read` with the parity property; the `basic` example's
  `table-tools` as an acceptance test; a workflow declared whole (D12).
- Add the principle (every step is one canonical expression; shorthands
  open into it) and D0, D1, D2, D4, D6, D7, D10, D11, D12, D13 to the
  **Decided** table (sources: core's app-surface.md §9).
- §0's "pieces 1–2 built" names `read` "for shorthand and longhand": add
  that every shorthand is stored as its canonical expression.

### §2 The shape at 2.0

- In the diagram, `@tool · @resource` → `@simple_step_tool ·
  @simple_step_resource`; `stage` → `check`; add `handle` beside
  `messages`.
- "The browser stages (predicts)" → "the browser **checks** (predicts what
  assigning would give, D11)".
- Add to §2's rules: **a step is one canonical expression,
  `tool[modifiers](args)`; a shorthand is how it may be written, never how
  it is stored**. The browser shows the text as typed and the canonical text
  beside it; edits send text, the server stores the canonical expression.

### §3 Track C

- **C1**: M4 (resource specs) needs a short design first, and comes before
  M3 (the plan reads a resource's type from its spec). M12 (the two small
  fixes) moves here from C4.
- **C3**: M7 (the edits) before M6 (sections are kept valid through edits).
- **C4**: add `handle(kernel, message)` and `k.explore` (D2); remove M12.
- **C6 must come before 2.0**, except the Pyodide part. A4 deletes
  `grid_runner.py` (replaced by `check`, M9), `engine.py` (by the `Store`,
  whose disk half is M10) and `cell_types.py`'s registry (by M11); and C5's
  corpus ("this text → this result") needs `check` to exist. Suggested
  order, as core's §10: C1 → C2 → C3 → **check and spans (M9)** → C5 → C4
  → **M10, M11** → probe → 2.0 → Pyodide.
- C6's "M9 `stage`" → "M9 `k.check` / `check_text`" (D11).

### §4.1 What the app manages

- "the `Folder` resource (declared with core's `@resource`)" → "declared
  with core's `@simple_step_resource`".
- The kernel manager hosts kernels whose resources are per kernel (D6),
  where the app today keeps one live object per (type, settings) for the
  whole server.

### §4.2 Phases

- **A2**: on 1.x the app implements edit versions itself; say that this
  counter is temporary, replaced at A4 by the kernel's (M8). The socket
  handler becomes decode → `handle` → send (core's protocol).
- **A3**: the `staging/` folder → `checking/` (D11), and in §6.1.
- **A4**: "`@simple_step_tool` and `simple_step_resource` become thin
  wrappers over core's `@tool`/`@resource` (or are retired for them)" →
  "**`@simple_step_tool` and `@simple_step_resource` are core's own
  decorators (D4); the app's wrappers (`decorators.py`) are deleted and
  users' code keeps working unchanged**".
- **A5**: "Staging in the browser" → "**Checking in the browser**"; its done
  when: "the worker's `check_text` equals the server's `k.check` for the
  whole corpus".
- The UI's step editor writes brackets for a step (D1), and offers
  "explore" (D2) before "add as a step".

### §5 Track T

- §5.1, way-in **B**: "the browser's staging: the worker's `stage` = the
  server's `plan`" → "the browser's checking: the worker's `check_text` =
  the server's `k.check`".
- §5.1, way-in **S**: `k.run_all()` comes with M8; until then, run each step.
- **T3** can run its U way in core, through `handle`, without a server;
  the app's T3 then adds only the transport.
- **T6**: the examples' single source is core (D13): core keeps each
  example's tools, workflow, Python twin and checks; the app's example keeps
  its `app.py` and workspace and imports core's. T6 runs core's examples
  through P and U.
- **T5**: with D9's `2.0.0aN` tags, the contract tests can start before
  2.0.

### §6.1 Seams

- **Declaring**: `@tool`, `@resource` → `@simple_step_tool`,
  `@simple_step_resource`.
- **`staging/`** → **`checking/`**: "one function, server or worker
  behind it".
- Add **the protocol**: `handle(kernel, message)`, owner core, changed by
  the contract version.

### §7.1 Goes at A4

- `grid_runner.py`: "replaced by `stage`; `auto` for the verb" →
  "replaced by `k.check`; `auto` for the verb".
- `decorators.py` goes entirely (the names live on in core, D4).
- These deletions need M9, M10 and M11 before 2.0 (see §3).

### §9 Decisions and Progress

- **D5**: replace the Progress entry "retire tool … `@simple_step_tool` /
  `simple_step_resource` are retired for core's `@tool` / `@resource`" with
  "**owner, 2026-12-01: `@simple_step_tool` and `@simple_step_resource` are
  core's decorators** (core's D4); the app's wrappers go at A4, the names
  stay".
- D1 (the app's interface to a kernel): the kernel's methods, reached
  through core's `handle`.
- D3 (`operation_type`): agreed, dropped; core's `auto` chooses.

## What stays as written

§4.1 (what the app manages, apart from the two edits above), §5.1's
definition of equal and what it excludes, T4 (concurrency), §5.3's rules for
tests, §6.2's enforced boundaries, §7's inventory, and D8 (A1–A3 on 1.x).

## To prepare: what the app can do now, and what core asks of it

### The app can do now, on 1.x

- **A0–A3 as 142 has them** (D8): the bump script, the boundary tests, one
  call per edit, one socket with versions (the counter temporary), the
  browser's mirror. Name things as core does from the start: the decorators
  stay `@simple_step_tool` / `@simple_step_resource`; **staging** is
  assigning a step; the preview while typing is **checking**
  (`checking/`, not `staging/`); groups are **sections** in core.
- **Write steps in the canonical form's shape**: a step always has brackets,
  `tool[modifiers](args)`; the UI's "add as a step" writes them.
- **Don't grow what goes at A4**: no new code in `operation_formula.py`, no
  new shim in `core_bridge.py`, no new standard tools in `operations.py`.

### Core asks of the app

1. **The examples, ready to port** (D13). Core ports each example into
   `tests/acceptance/<name>/` and compares with the old engine. For that,
   each example's tools must import without the app beyond the decorator
   (today `basic` does; please check `dummy_llm`, `resource_kinds`,
   `plotly_charts`, `image_processing`, `bad_examples`), and each workflow's
   expected outputs as `runme.py` checks them.
2. **Every `extras["simple_steps.ui"]` key the UI reads**, with what it does
   (label, category, widgets, ranges, panels): the input to core's design of
   interactive components for tools, resources and data (next, after the
   `basic` example).
3. **The resources in use**: each resource type, each ready-made (`Loaded`)
   resource with its settings, locked settings and `env()` secrets, and
   `Folder`: the input to M4's design (resource specs), which comes first in
   declaring.
4. **The cell types the app registers**, and what the UI needs of each
   (summary, preview, view): the input to M11.
5. **Every UI action that changes or reads a workflow**, checked against
   app-surface.md §6's messages: anything missing there is missing from
   core's interface (M8).
6. **A few recorded edit logs** from real sessions (once A1 makes edits
   calls): the first cases for T3's replay, and for core's tests of
   `handle`.

## Update, 2026-12-01 (later): the step object

The handle's members named above (`w["d"].plan`, `.problems`, `.said`,
`.table`) were replaced. A step is asked through one object: `.name`,
`.status`, `.notes`, `.expression`, `.output` (`.data`, `.state`), `.history`,
`.run()`, `.clear()`, `.refresh()` (D40). How a tool meets the cells it's
given is decided in core's rules.md §0 (D41); every expression is stored fully
explicit (D42). The model: core's `docs/design/expression-grammar/step.md`;
the order of work: `plan.md` beside it.
