# What the UI must let someone do: tools, resources, data

> **Status (owner, 2026-12-01): wanted, details still to be worked out.**
> *"I know I will want this but the details still need to be hashed out;
> for now we need placeholders."* Until then core builds **placeholders
> only**: `ui=` and `panel=` accepted and carried by the decorators (literals
> under `extras["simple_steps.ui"]`, a panel held by the catalog), never
> hashed and not yet checked; an empty cell-type registry hook. The rules and
> the requirements below are the direction, not yet the specification.

> **2026-12-01, a draft for the owner** (*"I'm not exactly sure what
> requirements are needed for the tool UI, resource UI and data UI … this
> needs to be hashed out, but have a solid intuitive scope"*). What a
> person can do, before how it's built: [ui-components.md](ui-components.md)
> says how components are declared, the app's 137 and 139 how they're drawn.
> Each requirement is a sentence a user could say, with **done when** (how
> we'd know) and a first priority: **must** (the first version), **should**
> (soon after), **later**. **Scoped by the owner, 2026-12-01**: every "should" of
> tools, resources and data is in the first version (marked "must (owner)");
> D12 added as a should.

## 0. Rules for all three

| # | Rule | Done when |
|---|---|---|
| **G1** | **The text is the truth.** Whatever the UI does to the workflow, it does by writing a step's text, the same text a person could type | for every UI action that changes the workflow, typing its text by hand gives the same step |
| **G2** | **It works with nothing declared.** A plain function and a plain class get a usable UI from their types and docstrings alone | the `basic` example's tools, undecorated, are fully usable |
| **G3** | **The same from Python.** Every UI action is a kernel call a Python session can make, and a change from either shows in the other | a Python session and the UI on one kernel see each other's edits |
| **G4** | **Nothing blocks.** Anything slow (running, trying a tool, loading a resource, a panel) runs as a job, shows progress and can be cancelled | the app stays responsive during a 30-second tool call |
| **G5** | **Nothing costs until it's opened.** No resource loads, no value is fetched, no panel runs until the person opens it | opening a workflow loads no resource |
| **G6** | **Secrets never show.** A secret is never displayed, saved, logged or sent to the browser | no secret's value appears in a saved session, a log or a message |
| **G7** | **Never silent.** Every problem shows where it happens, with its reason and, where there is one, the fix | a failed cell, a refused formula and a broken declaration each say why |

## 1. Tools: using a function as a step

| # | I can… | Done when | Priority |
|---|---|---|---|
| **T1** | **find a tool**: browse by category, search by name or words in its docs | the palette lists every catalog tool, grouped, and search finds a tool by a word in its docstring | must |
| **T2** | **read what it does**: its summary, each parameter's meaning, type, default, and allowed values | a tool's card shows its docstring and each parameter's doc, type, default and choices (D5) | must |
| **T3** | **fill its arguments in a form**, each with an input that fits its type: a number, a toggle, a dropdown of choices, a slider for a range, a date, a file | a `Literal` parameter is a dropdown, an `Annotated` range a slider, with no declaration (G2) | must |
| **T4** | **point an argument at data** by selecting cells or a column, not typing its address | selecting a column in the grid fills `x=wf["p"]["x"]` | must |
| **T5** | **switch between the form and the text**, editing either | editing the text updates the form and the reverse; both round-trip exactly | must |
| **T6** | **see what the step would give before running it**: its columns, types, how many rows, and any problem, underlined where it is | typing a formula shows its plan (`w.check`) and problems with their spans | must |
| **T7** | **try the tool on a few rows** without making a step, and change the arguments until it's right | trying shows the result for the selected rows; no step exists until I add it (`k.explore`) | must |
| **T8** | **add it as a step**, then edit it later in the same form | "add as a step" writes the text; reopening the step shows the form filled from it | must |
| **T9** | **see why a call failed**, per cell, and which cells were affected downstream | a failed cell shows its error; a blocked cell names the cell it waited on | must |
| **T10** | **get a better input than the type gives**: a slider's step, a file pattern, a code editor, a colour | a declared widget overrides the type's input, within what the type allows (UD3) | **must** (owner) |
| **T11** | **see the result shown the right way**, e.g. an array as an image | a tool can say how its result is viewed when the value's type can't | **must** (owner) |
| **T12** | **tune a tool in its own panel**: controls, a live result, then add as a step | a panel with a slider and a live view adds a step with the chosen value (UD5) | **must** (owner) |
| **T13** | **use a control nobody built yet** | a developer's registered component or sandboxed HTML appears in a panel (UD4) | later |

## 2. Resources: things tools use (a database, a model, a folder)

| # | I can… | Done when | Priority |
|---|---|---|---|
| **R1** | **see which kinds of resource exist**, and what each is for | the catalog lists each resource type with its docstring | must |
| **R2** | **create one by filling in its settings**, each with an input fitting its type | a resource's settings form comes from its `__init__`, with no declaration (G2) | must |
| **R3** | **give it a secret safely**, by naming an environment variable, never typing it into the workflow | a setting `env("API_KEY")` is shown as a secret, never its value (G6, D6) | must |
| **R4** | **use a ready-made one** the deployment provides, without seeing or changing its locked settings | a ready-made database is usable; its locked URL is shown read-only | must |
| **R5** | **know its state**: not loaded, loading, ready, or failed with why | the resource shows its state and, failed, the reason (G7) | must |
| **R6** | **use its tools** (its methods marked as tools) like any other tool | `res["db"].query[mod.source()](sql=…)` is offered in the palette under the resource (M3) | must |
| **R7** | **see which steps use it**, and that changing its settings makes them stale | the resource lists its steps; a settings change marks them stale | must |
| **R8** | **browse what it holds**: a database's tables, a folder's files, a model's details | a resource can show a view of what it holds when opened (G5) | **must** (owner) |
| **R9** | **work with it interactively before making a step**: chat with a model, run a query, pick files, then make it a step | a resource's panel does it, and "make it a step" writes the text (UD5) | **must** (owner) |
| **R10** | **check it connects** before relying on it | a resource can be loaded on demand and say whether it's ready | **must** (owner) |

## 3. Data: the values in the cells

| # | I can… | Done when | Priority |
|---|---|---|---|
| **D1** | **read every cell at a glance**: plain values as they are, rich ones as a short summary | the grid shows `42`, `"Ann"`, and `64×64 RGB image` for an image | must |
| **D2** | **open a cell to see all of it**: text, a table, JSON, an image, a plot | opening a cell shows its full view, by its kind | must |
| **D3** | **see a cell's state**: failed, blocked, pending, a gap, and why | each non-plain state is marked in the grid and explained when opened | must |
| **D4** | **see where a value came from**, and what it fed | opening a cell shows the cells it came from, through every step (lineage) | must |
| **D5** | **select cells and use the selection** in a formula, as an address that follows its rows | selecting rows 1–3 of `x` gives `wf["p"][1:3]["x"]`, and it still points at the same rows after a sort upstream | must |
| **D6** | **page through a large table** without loading all of it | a million-row step scrolls, fetching only the rows shown | must |
| **D7** | **edit a value in a data step**, and see what depends on it go stale | editing a cell of a loaded table updates its text (inline or file, D16) and marks readers stale | must |
| **D8** | **look at a selection without making a step**: plot it, describe it, count values | plotting two selected columns shows a scatter; nothing is added to the workflow | **must** (owner) |
| **D9** | **see numeric arrays as images** (a heat map with a scale) | a 2-D float array shows as a colour-mapped image | **must** (owner) |
| **D12** | **keep a selection as a solid reference other steps read**: name the rows I chose, so several steps use the same ones, and they follow those rows through edits upstream | a named selection is read by two steps; after a sort upstream both still read the chosen rows (owner: *"possibly pass solid references for other steps if needed"*; D5 already makes one selection an address that follows its rows) | should |
| **D10** | **inspect a rich value in its own panel**: page a big image, adjust contrast | a cell type's panel opens on the value (UD5) | later |
| **D11** | **show my own kind of value my own way** | a developer's view kind draws a custom type | later |

## 4. Not in scope

- Building workflows by dragging boxes: the workflow is steps of text.
- Editing a computed step's cells by hand: only data steps are edited (D7); a computed value changes by changing its step.
- Dashboards or reports for people outside the workflow.
- Running a developer's code in the browser: panels and tools run on the server (G4).

## 5. What it needs from core, by phase

| Needs | From core | Phase |
|---|---|---|
| T1–T3, R1–R3, G2 | the catalog's description: docs, parameter types, choices, ranges, secrets (M2, M4, M5, D5) | 4 |
| R4, R6, R7 | resource specs, ready-made resources, resource tools (M3, M4) | 4 |
| T5, T6, T8 | `read`, `surface_text`, `w.check` with spans (built; M9) | 6 |
| T7, D8 | `k.explore` | 6 |
| G3, G4, R5, R7, D3, D6 | the app's interface: snapshot, view pages, events, versions, the run worker, cancel (M8) | 6–7 |
| D4, D5, D7, T9 | lineage, picks held by identity, data steps (built) | — |
| D1, D2, D9, T11 | cell types: summary, preview, view kinds (M11) | 7 |
| T10, T12, R8, R9, D10 | `ui=` and `panel=` (ui-components.md) | 4 and 7 |
