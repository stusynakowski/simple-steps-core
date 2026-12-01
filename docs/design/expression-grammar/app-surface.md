# The app's surface on the new core

> **2026-12-01, the design for roadmap step 2**, agreed with the owner in
> conversation ("yes. please."). Each piece still lands small, its behaviour
> confirmed first (CLAUDE.md).


*Written before the step model (D39–D45). Sections 1–8 still name `k.check`,
`k.explore`, `run_section`, `run_all` and a second kernel per workflow; read
them with [../../reference.md](../../reference.md) (`w.check`, running a
selection, `Section`, `w.run()`, one kernel per workflow). Reworked in phase 6.*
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

## 9. Decided

The decisions are in **[decisions.md](decisions.md)** (D0–D45), moved there
2026-12-01.

## 10. The order of work

Now [plan.md](plan.md); what phases 1–5 built is recorded in
[docs/old/new-core/app-surface-order-of-work.md](../../old/new-core/app-surface-order-of-work.md).
