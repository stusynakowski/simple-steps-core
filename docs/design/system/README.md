# The system: a model of what we're building

*Draft, 2026-12-01, for the owner: "can we build a model of the system we are
building, with the components in their own markdown and what they interact
with?" Built from [the object-model draft](../expression-grammar/object-model.md)
and the owner's answers in it. Nothing here replaces step.md, components.md
or the code yet: it's the model they'll be brought to, once confirmed.*

Every page has the same parts: **is**, **part of**, **owns**, **works out**,
**never knows**, **interacts with** (a table: who, which way, what), **rules**,
**today** (what the code has, checked 2026-12-01), **open**.

## The map

```
Kernel  (one per workflow: the SERVICES, which do work and keep no record of the objects)
├── parse        written text → canonical expression
├── plan         expression + input grids → the plan
├── run          jobs · queue · worker · runner
├── notify       "I changed" between ledgers; events out to you
└── save/load    the workflow to a folder and back
│
└── workflow  wf  (the OBJECTS, which decide and record; and the MANAGERS, which hold)
    ├── its ledger            structure: add, remove, rename, move; sections; resources
    ├── steps                 wf["f"]
    │   └── step              identity · name · notes · status · expression · data
    │       └── data
    │           ├── ledger    history · runs · frame stack (cursor = pointer) · status
    │           └── sheet     a view: grid + block; cells
    ├── sections              consecutive steps, run and shown as one
    ├── resources             definitions (outside the steps)
    ├── data manager          values, by address; small in place, big on disk; budgets
    └── resource manager      live resources, built on first use

outside the workflow, never recorded: references held in variables, blocks, exploring
```

## Who talks to whom

```
            you (Python, the UI)
             │                ▲
             ▼                │ status · sheets · events
   workflow ──► step ──► LEDGER ◄──────── notify ◄─── other ledgers
                           │  ▲
               requests    │  │ reports
                           ▼  │
            parse · plan · run · save/load          (kernel services)
                           │
                           ▼
             data manager · resource manager        (workflow managers)
```

## The pages

| Kind | Page | One line |
|---|---|---|
| **objects** | [workflow](objects/workflow.md) | the steps in order, their sections and resources; the front door for structure |
| | [step](objects/step.md) | an expression, its metadata, its data; the front door for one step |
| | [expression](objects/expression.md) | what a step does, in its canonical form ([explained, with Excel](expression-explained.md)) |
| | [ledger](objects/ledger.md) | the step's manager: history, runs, the frame stack, status |
| | [run](objects/run.md) | one running of a step: what it read, its grid, its row facts, its value addresses |
| | [sheet and cell](objects/sheet.md) | views the ledger makes of the frame under the cursor |
| | [reference and block](objects/reference.md) | addresses (pick, resource, storage) and what a pick resolves to |
| | [lineage](objects/lineage.md) | what `trace` builds, from expressions, row facts and hashes |
| | [section](objects/section.md) | consecutive steps, run and shown as one |
| | [resource](objects/resource.md) | a definition a tool may use |
| **kernel services** | [kernel](kernel/kernel.md) | the engine: the services, one kernel per workflow |
| | [parse](kernel/parse.md) | written → canonical, what was said, problems |
| | [plan](kernel/plan.md) | expression + input grids → the plan |
| | [run](kernel/run.md) | jobs, the queue, the worker, the runner |
| | [notify](kernel/notify.md) | changes between ledgers; events to you |
| | [save/load](kernel/save-load.md) | to a folder and back |
| | [handle](kernel/handle.md) | the kernel as mediator: one entry point, the catalogue of messages |
| **workflow managers** | [data manager](managers/data-manager.md) | values by address, memory and disk, budgets |
| | [resource manager](managers/resource-manager.md) | live resources |
| **keeping it apart** | [encapsulation](encapsulation.md) | the layers, the import ratchet, one interface per component, every syntax in parse, the gates |
| **proposed rules** | [cell processing](cell-processing.md) | how a tool processes the cells it's given: element-wise by type, everything picked is passed, named or just values, Excel's strategy |
| **a kind of action** | [exploring](exploring.md) | trying things outside the workflow, never recorded |
| **the UI's API** | [interface](interface.md) | the public messages as JSON: the same API for the UI as for Python |

## The rules every page follows

| # | Rule |
|---|---|
| I1 | You talk only to the objects (the workflow and its steps); kernel-wide things on `k` are the exception |
| I2 | A step passes everything to its ledger; it holds nothing |
| I3 | A ledger is the only thing that changes its step's record, and the only source of its status and sheet |
| I4 | Objects never call each other: they go through a service, or ask a manager |
| I5 | Services do the work and keep no record of the objects; managers hold things (values, live resources) and never know what they mean |
| I6 | Services report; ledgers record |
| I7 | Values move only between the runner, the data manager and the views; everywhere else, addresses and ids |
| I8 | Parse and plan stay pure (`lang`): the browser runs them with no kernel |
| I9 | Everything you're told comes from a ledger, carried by notify |

**Three kinds of action:** a **change** (recorded in one ledger), **access**
(reads only), **exploring** (computes, never recorded). Housekeeping (the
data manager moving values) is never recorded.

**The words:** [glossary](../expression-grammar/glossary.md). **The open
decisions:** [object-model.md §0](../expression-grammar/object-model.md),
OM1–OM54, and each page's own.
