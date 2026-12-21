# Interface: the UI's API

**Is:** how the UI (or any client) manages the components: the **public
messages** of [handle](kernel/handle.md), sent as JSON, with the same replies
and events back. One vocabulary for Python, the UI and the internals.

*Owner, 2026-12-01: "I will want an analogous API for the UI to manage these
components. This will make the UI frontend–backend interface much easier."*

```
Python      wf["f"].run()                    ─┐
UI          {"type": "Run", "target": …}     ─┼──►  k.handle(Run(target=…))  ──►  run
internals   ledger: Run(…)                   ─┘
                                                    replies, events (the same dataclasses, as JSON)
```

## The rules

| # | Rule |
|---|---|
| UI1 | **The UI sends only public messages**: changes, access, exploring. Internal messages are never accepted from outside |
| UI2 | **One message, one meaning**, in Python and over the wire: a JSON message is the dataclass, field for field |
| UI3 | **A change carries the workflow version it was made on**; one made on an older version is refused, and the UI checks again on the new state (app-surface.md §3: two users, or a user and Python, edit safely) |
| UI4 | **The server is the authority**: the browser may check with the same `lang` code, but the server reads every message again, and its answer stands |
| UI5 | **Steps by id, shown by name**: messages carry ids, so a rename never breaks a message in flight |
| UI6 | **Big data never crosses whole**: sheets come in pages; big values as `Stored(…)` with a preview, opened by a `GetCell` |
| UI7 | **Events by subscription**: the UI subscribes to a workflow, a step or a pick, and gets only those events |
| UI8 | **The schema is generated** from the dataclasses (JSON Schema), with a contract version the app pins (D9: `2.0.0a1`, …) |

## An exchange

```json
→ {"type": "SetExpression", "version": 41, "step": "7c2e", "text": "to_f(temp=wf['p']['temp'])"}
← {"type": "Done", "version": 42, "status": {"word": "staged", "why": null}}

→ {"type": "Run", "version": 42, "target": {"step": "7c2e"}, "wait": false}
← {"type": "JobStarted", "job": "j9"}
← {"type": "StatusChanged", "target": {"step": "7c2e"}, "status": {"word": "running"}}
← {"type": "CellsFilled", "step": "7c2e", "rows": [0, 139]}
← {"type": "StatusChanged", "target": {"step": "7c2e"}, "status": {"word": "failed", "why": "2 of 300 cells failed: ValueError: too hot"}}

→ {"type": "GetSheet", "target": {"step": "7c2e"}, "page": {"rows": [0, 100]}}
← {"type": "Sheet", "grid": {…}, "cells": [[50.0], [{"marker": "Failed", "why": "too hot"}], …]}
```

## Python stays as it is: its methods are the API

*Owner, 2026-12-01: "I will still want to be able to program like I have, but
we would also be building the API with it?" Yes: "awesome, love it."*

You program exactly as now. **Each Python method is a thin wrapper that
builds a public message and hands it to `k.handle`**: one implementation,
two ways in. Writing a method is writing its message; the UI gets it free.

| You type | It sends |
|---|---|
| `wf["f"] = to_f(temp=wf["p"]["temp"])` | `SetExpression(step=f, text=…)` |
| `wf["f"].run()` | `Run(target=f, wait=True)` |
| `wf["f"].status` | `GetStatus(target=f)` |
| `wf["f"].data.sheet` | `GetSheet(target=f)` |
| `wf["f"][3]["z"].trace()` | `Trace(pick=…)` |
| `wf.check(expr)` | `Check(text=…)` |

| # | Rule |
|---|---|
| PY1 | **No JSON in Python**: messages are dataclasses passed in memory; JSON is only on the wire |
| PY2 | **Plain Python stays plain**: a tool called with values, a reference held in a variable, a block taken: local, no message unless it reads the workflow |
| PY3 | **Replies become Python**: `Refused` shows on the step as `invalid` (OM53); only Python's own mistakes raise |
| PY4 | **The parity test** (app-surface.md's parity property): every public message has a Python method and every method a public message; the same action both ways gives the same history entry, status and sheet |

## Interacts with

| With | Way | What |
|---|---|---|
| [handle](kernel/handle.md) | → / ← | public messages / replies and events |
| the app (transport, auth, sessions) | ↔ | carries the JSON; who the client is (`as_client`, D36) |

## Today

**Built for 2.0.0a1 (2026-12-21):** the public messages as dataclasses and
JSON field for field (UI1, UI2), versioned changes (UI3), steps by id (UI5,
D70), pages and rich values described by kind (UI6), and the generated JSON
Schema with its contract version, `simple_steps_core.messages.schema()`
(UI8). The list is in [handle](kernel/handle.md)'s Today. Not yet: events by
subscription (UI7, phase 7) and Python's methods as messages (PY4's parity
test). The app reaches it through its adapter (`core2.py`).

## Open

| # | Question | Proposed |
|---|---|---|
| IQ1 | transport | WebSocket (the app's today), one per client per kernel |
| IQ2 | a snapshot on connect: the whole workflow's structure and statuses, then events | yes (phase 6's "snapshot and view") |
| IQ3 | does the UI's exploring (`Check` as the user types) run in the browser (`lang`) and only `Explore` go to the server? | yes (D11, I8) |
