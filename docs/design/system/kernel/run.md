# Run (service)

**Does:** takes a request to run, makes a job, queues it, runs it, cancels it,
reports progress.

| Owns | |
|---|---|
| **job** | one request: the step and every step before it that isn't current, in order; who; its cancel; its progress |
| **queue** | the kernel's jobs, oldest first |
| **worker** | one per kernel; one job at a time |
| **runner** | one step's calls: deliver a block → the tool → land the result |

**Never knows:** history; status (it reports, the ledger decides).

## Interacts with

| With | Way | What |
|---|---|---|
| a [ledger](../objects/ledger.md) | ← / → | "run me", "cancel me" / queued, started, each call's outcome, ended |
| [data manager](../managers/data-manager.md) | ↔ | values read at pinned versions; results stored, addresses back |
| [resource manager](../managers/resource-manager.md) | → | the live object for `res["db"]` |
| your tools | → | called with plain values |
| [exploring](../exploring.md) | ← | unrecorded jobs |
| you | ← | `job.status`, `.progress`, `.cancel()`, `.wait()`, `.events()`; `k.jobs` |
| [expression](../objects/expression.md) | ← | its components say how to deliver, call and land |
| [reference](../objects/reference.md)s | ← | a pick resolved to a block is what's delivered |
| a [run](../objects/run.md) record | → | filled in as calls finish |
| [section](../objects/section.md)s | ← | one job for a section's steps |

## Rules

RN1–RN7 (draft §6): one job at a time per kernel; a current step is skipped;
inputs read at pinned versions; edits never wait; only started and ended are
history entries; cancel between calls; failed inputs don't stop readers,
invalid or cancelled ones do. Big values handed read-only (OS4).

## Today

The runner only (`canonical/run.py`): `Cancel` and `Event` exist but aren't
reachable (`Step.run()` takes no arguments); no queue, no worker; time limits
and pace refused, "comes with phase 5" (plan.md says phase 7).

## Open

OM35–OM39, OQ3.
