# Handle: the kernel as mediator

**Is:** the kernel's one entry point, `k.handle(message)`. Components never
hold each other, only the kernel; everything that crosses between them is a
**message**, a small dataclass, which the kernel delivers to the one
component that handles its kind. The same messages are the UI's API
([interface](../interface.md)).
**Part of:** the [kernel](kernel.md).

*Owner, 2026-12-01: "should the kernel have a system object that allows an
easy interface between components, an object that consolidates all of the
handling?" Recommended: the kernel itself, rules K1–K4.*

| Owns | |
|---|---|
| the registry | which ledger is which step id; which services and managers exist |
| the routing table | each message type → its one handler |

**Never knows:** what a message means. Status, history, plans stay in the ledgers and services.

## Rules

| # | Rule |
|---|---|
| K1 | **Routes, never decides**: it knows each message's handler, nothing about its meaning |
| K2 | **A fixed catalogue of message types** (below), each a dataclass with **one** handler. A new interaction is a new message type, written here first |
| K3 | **No state about the objects**: only the registry |
| K4 | **Everything that crosses goes through it**; nothing calls around it (I4, made concrete) |
| K5 | The methods you type (`wf["f"].run()`, `job.cancel()`) build a message and hand it to `k.handle`: there is one way in |

## The catalogue

**Public**: what Python and the UI send. **Internal**: only components send
them. **Events**: what goes out.

### Changes (public; recorded in one ledger)

| Message | Handler | Replies |
|---|---|---|
| `SetExpression(step, text)` | the step's ledger | `Done(version, status)` or `Refused(problems)` |
| `SetNotes(step, text)` | the step's ledger | `Done` |
| `AddStep(name, text, at)`, `RemoveStep(step)`, `RenameStep(step, name)`, `MoveStep(step, at)` | the workflow's ledger | `Done`, `Refused` |
| `SetSection(name, first, last)`, `RemoveSection(name)`, `RenameSection(name, new)` | the workflow's ledger | `Done`, `Refused` |
| `DefineResource(name, type, settings)`, `RemoveResource(name)` | the workflow's ledger | `Done`, `Refused` |
| `Run(target, wait)` (a step or the workflow; `only="failed"`), `RunSection(name)` | run | `JobStarted(job)` (a1: `Done(statuses)`, synchronous) |
| `Cancel(job or step)` | run | `Done` |
| `Clear(step)`, `Refresh(step)` | the step's ledger | `Done(status)` |
| `Undo(step or workflow)`, `Redo(…)` | that ledger | `Done(status)` |
| `SetLimits(memory, disk, depth, …)` | the data manager | `Done` |

### Access (public; never recorded)

| Message | Handler | Replies |
|---|---|---|
| `GetStatus(target)` (cell, step, section, workflow, resource) | that ledger | `Status(word, why, problems, warnings)` |
| `GetSheet(step or pick, page)` | the step's ledger | `Sheet(grid, cells)`: a page of cells; big values as `Stored(…)` with a preview |
| `GetCell(cell)` | the step's ledger | `Cell(status, value or Stored, why, call)` |
| `GetHistory(step or workflow)`, `GetRuns(step)` | that ledger | their tables |
| `Trace(pick, depth, forward)` | lineage | `Lineage(rows)` |
| `GetMemory(target)`, `GetJobs()` | data manager; run | sizes; jobs |
| `Describe()` | the catalog | tools, resource types, ready-made resources, as data |

### Exploring (public; never recorded)

| Message | Handler | Replies |
|---|---|---|
| `Check(text)` | parse, plan | `Checked(canonical, said, problems with spans, plan)` |
| `Explore(text, rows)` | parse, plan, run (unrecorded) | `Explored(sheet)` |
| `TryResource(name)` | the resource manager | `Tried(ok, why)` |

### Internal (components only)

| Message | From → handler |
|---|---|
| `Open(text)`, `Plan(expression, grids)` | ledger → parse, plan |
| `Queued`, `Started`, `CallFinished`, `Ended` | run → ledger |
| `Changed(step, version)`, `InputChanged(step, input)` | ledger → notify → reader ledgers |
| `Moved(address)`, `Dropped(address)` | data manager → ledger |
| `Built(resource)`, `Failed(resource, why)` | resource manager → the workflow's ledger |

### Events (out, to whoever subscribed)

| Event | When |
|---|---|
| `StatusChanged(target, status)` | any ledger's status changes |
| `CellsFilled(step, rows)` | calls finish during a run |
| `JobProgress(job, done, total, failed)` | during a job |
| `StructureChanged(version)` | a step added, removed, renamed, moved |
| `Warning(target, text)` | something worth knowing |

## Interacts with

| With | Way | What |
|---|---|---|
| every component | ↔ | delivers their messages |
| the [interface](../interface.md) | ← / → | public messages in; replies and events out |
| [notify](notify.md) | → | events to subscribers |
| the [kernel](kernel.md) | ← | it's the kernel's one entry point |

## Today

**Built for 2.0.0a1 (D69, D70; 2026-12-21):** `k.handle(message)`, the
public messages as dataclasses (`canonical/messages.py`, public as
`simple_steps_core.messages`) and their router (`canonical/handle.py`, which
imports nothing of the kernel). Access: `Snapshot`, `GetStatus`, `GetSheet`,
`GetCell`, `Describe`; exploring: `Check`, `CheckProposal` (a whole proposal, 2026-12-22); changes, each on a version (UI3):
`SetExpression`, `AddStep`, `RemoveStep`, `RenameStep`, `MoveStep`,
`SetNotes`, `DefineResource`, `Undo`, `Redo`, `Clear`, `Refresh`, `SetCell` (D75), `Restart` and `Clear` with no step (D76); `Run`, synchronous (D70).
Sections (the app's 016 A1, 2026-12-22): `SetSection`, `RemoveSection`,
`RenameSection`, `RunSection {name}` (synchronous, every member's status),
`SnapshotOf.sections`, and the D71 file's `sections`.
Replies: `Done`, `Refused`, `StatusOf`, `SnapshotOf`, `Sheet`, `CellOf`,
`Description`, `Checked`, `CheckedProposal`. A typed cell's type and summary
(M11, 2026-12-22): `CellOf.cell_type`, `CellOf.summary`, `Sheet.summaries`. KQ1 is closed: steps by id (D70).

Not yet: the Python methods don't build messages (K5: they call the kernel
directly, and `handle` calls the same code); the internal messages and the
ledgers' own handlers (pieces 9–10); events, `Cancel`, `Trace`, `GetHistory`,
`GetRuns`, `Explore`, `TryResource`, `SetLimits` (phase 7 or later).

## Open

| # | Question | Proposed |
|---|---|---|
| KQ1 | messages name steps by id or name? | by id; names are labels the UI shows |
| KQ2 | internal messages synchronous or queued? | synchronous, except run's (queued) |
