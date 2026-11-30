# Identity: every cell's, held with its state

> **Decided, 2026-11-29** (owner: "yes make sure cell identity is defined
> in the core change"). Foundation 3 of the new core (roadmap phase 3).
> Built in `src/simple_steps_core/canonical/table.py`.

*Owner, 2026-11-29: "why isn't the identity tied to the cells where the
actual data is stored? couldn't we use the state table to store the
identity?"* It is: a cell's identity sits with its state. And: "you can
[use] the row and columns and table ids to help organize this": a cell id
is all three.

## 1. What a cell is

| Word | Is | Shown? |
|---|---|---|
| **table id** | core's identity for a table: a step's data, **kept when its data is replaced** (its rows are what change). So a cell id is unique across a kernel, and lineage names cells, never steps: a step renamed keeps its lineage | never |
| **row id** | core's identity for a row of a table: assigned when the row comes in, never reused in that table | never (model.md §2) |
| **column id** | core's identity for a column: assigned when the column comes in, **kept through a rename** | never |
| **cell id** | a cell's identity: **its table id, row id and column id** | never |
| **row number**, **column name** | where the cell is now, what it is called now | always |
| **the state table** | beside the data, one entry per cell: its **state** (absent, known, failed, blocked, …), its **reason**, and, for a cell a step made, **the input cells it came from** (its lineage) | the state and reason |

**A cell id is three parts, never one id per cell.** A cell doesn't move
on its own: a sort or a filter moves its whole row, and a rename keeps its
column. So the parts say everything one id per cell would, at the cost of
one id per table, per row and per column (a million rows by twenty
columns: a million and twenty-one ids, not twenty million). Where a step does move a
value to a new place (unnest, unpivot), the value is **a new cell**, and its
lineage names the cell it came from: identity says which cell, lineage says
from where.

**The state table is sparse**: a cell with a value is `known` and a gap is
`absent` without an entry; only the others (failed, blocked, pending, …)
are written, each with its reason. It goes wherever the data goes, saved
with it.

## 2. How identity is kept

| What happens | Its rows | Its columns |
|---|---|---|
| **data comes in** (a step's table is given) | each row a new row id | each column a new column id |
| **a cell is edited** | the row keeps its id; the cell's state is its new value's | kept |
| **a row is inserted** | a new row id; the others keep theirs, whatever their row numbers become | kept |
| **a row is deleted** | its id is gone, never reused | kept |
| **rows are reordered** (a sort of the table itself) | every row keeps its id; only row numbers change | kept |
| **a column is renamed** | kept | **kept**: a pick or lineage naming it still finds it, under its new name |
| **a column is added, or dropped** | kept | a new column id; a dropped one gone |
| **a step is renamed** | kept: its table id is its own, not its name | kept |
| **the whole table is replaced**, with a **key** declared (`key="patient_id"`) | a row whose key was there keeps its row id; a new key, a new row id; a key no longer there, gone | matched by name |
| **the whole table is replaced**, no key | every row new: no old row is known | matched by name |

**A step's output, rerun** (a computed step's table): each output row
records where it came from, its **row key**: its input row (each row, a
group's value beside its rows, keep_if), its group's key (one per group),
the one call, and, unnested into rows, its item (by key for a mapping, by
place for a list). A rerun given the step's previous output gives a row
from the same place the same row id, and a column of the same name the same
column id; the table keeps its table id. So a pick of a computed step's rows
follows them across reruns, as a pick of data follows its rows through
edits.

## 3. What a pick does

A pick defined **by a rule** re-applies to the table as it is now, whatever
happened: `wf["p"]["dose"]` is the dose column now; `wf["p"][cols["age"] >
60]` is whoever is over 60 now; `wf["p"][0:10]` the first ten rows now.

A pick of **particular rows** (`wf["p"][3]`, a row clicked in the app)
**follows its rows by their row ids** (roadmap's keep list: "they follow
their rows"):

| The table | The pick |
|---|---|
| edited, rows inserted or reordered | **follows its row**: the pick is shown with the row's number now (`wf["p"][4]`), the same cells |
| its row deleted | **refused, saying the row is gone** (which row, as it was) |
| replaced, with a key | follows its row by its key; a key no longer there: gone, as deleted |
| replaced, no key | **re-applies its row numbers to the new table, and says so**: "the table was replaced; row 3 is the new table's row 3" (owner, 2026-11-29: "I understand if we have a new table the pick changes") |

A pick by column follows its column through a rename, by its column id.

## 4. Why

The flaw it fixes (observations.md F2, the old plan's P4, W9, W18): a
source's rows were identified by position, so a row inserted at the top
made a saved pick return another patient, silently. Identity also lets a
rerun after an edit redo **only the cells whose inputs changed** (the
app's K15), and keeps lineage true after a sort.
