# Sheet and cell

**Is:** what you see of a step. A **view**: made by the ledger when asked,
never kept. Its grid (the axes: rows and columns, their labels, ids, types)
plus its block (the cells).
**Part of:** a step's data.

| A cell shows | When its status is |
|---|---|
| the value | known, in memory |
| `Stored(…)`, opened on request | known, on disk |
| a marker: `Absent`, `Pending`, `Maybe`, `Failed(why)`, `Blocked(why)` | the rest |

**A cell** is one crossing of the grid: its cell id (step, row id, column id),
its status, and its content.
**Never knows:** how anything was run.

## Interacts with

| With | Way | What |
|---|---|---|
| its [ledger](ledger.md) | ← | made from the frame under the cursor |
| [data manager](../managers/data-manager.md) | ← | values for the cells shown |
| you | → | looked at; a cell opened; a cell's why |

## Rules

- The sheet is the frame under the cursor, laid out: nothing else changes it.
- One marker per status but known; nothing else draws a marker.
- Unknowns are the grid's (a `?` column, a `?` row), never a cell's.

## Today

`w["f"].data` is a DataFrame of values only; no stored values or markers
(`view.py`, partial).

## Open

OM9 (the cell statuses), OM10 (the staged sheet), RI3 ("view").
