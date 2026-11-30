"""Every cell's identity, held with its state (identity.md, decided
2026-11-29; foundation 3 of the new core)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical import Pick
from simple_steps_core.canonical.table import CellId, CellState, Table, hold, resolve

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402


def patients(key: str | None = None) -> Table:
    return Table.of(pd.DataFrame({"name": ["Ann", "Bob", "Cy"], "dose": [1.0, None, 3.0]}),
                    key=key, id="T")


# ── a cell id: table, row, column ───────────────────────────────────────────
def test_a_cell_id_is_its_tables_rows_and_columns():
    t = patients()
    assert t.cell(1, "dose") == CellId("T", 1, 1)
    assert Table.of(pd.DataFrame({"a": [1]})).id != Table.of(pd.DataFrame({"a": [1]})).id


def test_the_state_table_is_sparse_known_and_absent_need_no_entry():
    t = patients()
    assert t.state(t.cell(0, "dose")) == CellState("known")
    assert t.state(t.cell(1, "dose")) == CellState("absent")
    failed = CellState("failed", "ValueError: no dose", came_from=(CellId("S", 0, 0),))
    t2 = t.with_states({t.cell(2, "dose"): failed})
    assert t2.state(t2.cell(2, "dose")) == failed and t.states == {}       # a new table
    with pytest.raises(KeyError):
        t.with_states({CellId("other", 0, 0): failed})


# ── edits keep every identity they can ──────────────────────────────────────
def test_an_insert_or_a_reorder_moves_numbers_never_ids():
    t = patients()
    bob = t.cell(1, "name")
    t2 = t.insert_rows(0, pd.DataFrame({"name": ["Zed"], "dose": [9.0]})).reorder([3, 2, 1, 0])
    assert t2.value(bob) == "Bob" and t2.row_number(bob.row) == 1
    assert t2.row_id(3) == 3                                     # Zed's row: a new id


def test_a_rename_keeps_the_column_id():
    t = patients().rename_column("dose", "mg")
    assert t.column_id("mg") == 1 and t.value(CellId("T", 0, 1)) == 1.0


def test_a_deleted_row_is_gone_its_id_never_reused():
    t = patients().delete_rows([0]).insert_rows(0, pd.DataFrame({"name": ["Di"], "dose": [4.0]}))
    assert t.row_number(0) is None and t.row_id(0) == 3


def test_an_edit_keeps_the_ids_and_clears_the_cells_state():
    t = patients()
    c = t.cell(2, "dose")
    t = t.with_states({c: CellState("failed", "x")}).set_value(2, "dose", 5.0)
    assert t.state(c) == CellState("known") and t.value(c) == 5.0


def test_an_added_column_gets_a_new_id_a_dropped_ones_states_go():
    t = patients()
    t2 = t.with_states({t.cell(0, "dose"): CellState("failed", "x")}).add_column("ward", ["a", "b", "a"])
    assert t2.column_id("ward") == 2
    assert t2.drop_column("dose").states == {}


# ── a pick of particular rows follows them (identity.md §3) ─────────────────
def test_a_pick_follows_its_row_through_edits_and_its_column_through_a_rename():
    t = patients()
    held = hold(Pick("p", rows=1, columns="dose"), t)
    t2 = t.insert_rows(0, pd.DataFrame({"name": ["Zed"], "dose": [9.0]})).rename_column("dose", "mg")
    r = resolve(held, t2)
    assert r.pick == Pick("p", rows=2, columns="mg") and r.warnings == ()
    assert t2.frame().at[r.pick.rows, "name"] == "Bob"


def test_a_pick_whose_row_was_deleted_says_so():
    t = patients()
    r = resolve(hold(Pick("p", rows=(0, 2)), t), t.delete_rows([2]))
    assert r.pick is None and r.problems[0].condition == "ID1" and "row 2" in str(r.problems[0])


def test_a_pick_whose_column_was_dropped_says_so():
    t = patients()
    r = resolve(hold(Pick("p", columns="dose"), t), t.drop_column("dose"))
    assert r.problems[0].condition == "ID2"


def test_a_pick_by_a_rule_re_applies():
    t = patients()
    held = hold(Pick("p", rows=slice(0, 2), columns="name"), t)
    assert resolve(held, t.delete_rows([0])).pick == Pick("p", rows=slice(0, 2), columns="name")


def test_a_pick_held_in_another_table_is_refused():
    r = resolve(hold(Pick("p", rows=0), patients()), Table.of(pd.DataFrame({"a": [1]})))
    assert r.problems[0].condition == "ID3"


def test_a_row_the_table_doesnt_have_cant_be_held():
    with pytest.raises(IndexError, match="row 5"):
        hold(Pick("p", rows=5), patients())


# ── a replaced table ────────────────────────────────────────────────────────
NEW = pd.DataFrame({"name": ["Di", "Ann", "Bob"], "dose": [7.0, 1.0, 2.0]})


def test_replaced_with_no_key_a_pick_re_applies_its_numbers_and_says_so():
    t = patients()
    r = resolve(hold(Pick("p", rows=1, columns="dose"), t), t.replace(NEW))
    assert r.pick == Pick("p", rows=1, columns="dose")
    assert "was replaced" in r.warnings[0]
    r2 = resolve(r.held, t.replace(NEW).reorder([1, 0, 2]))      # held again: it follows now
    assert r2.pick.rows == 0 and r2.warnings == ()


def test_replaced_with_no_key_and_fewer_rows_a_missing_number_is_refused():
    t = patients()
    r = resolve(hold(Pick("p", rows=2), t), t.replace(NEW.iloc[:1]))
    assert r.problems[0].condition == "ID1" and "replaced" in str(r.problems[0])


def test_replaced_with_a_key_a_pick_follows_its_key():
    t = patients(key="name")
    t2 = t.replace(NEW)
    r = resolve(hold(Pick("p", rows=1, columns="dose"), t), t2)          # Bob
    assert r.pick.rows == 2 and r.warnings == () and t2.id == t.id
    gone = resolve(hold(Pick("p", rows=2), t), t2)                        # Cy: not in the new one
    assert gone.problems[0].condition == "ID1"


def test_replaced_with_a_key_states_stay_only_on_unchanged_cells():
    t = patients(key="name")
    t = t.with_states({t.cell(0, "dose"): CellState("failed", "a"),
                       t.cell(1, "dose"): CellState("failed", "b")})
    t2 = t.replace(NEW)                     # Ann's dose 1.0 unchanged; Bob's gap now 2.0
    assert set(t2.states) == {CellId("T", 0, 1)}


def test_a_key_is_unique_and_never_a_gap():
    with pytest.raises(ValueError, match="unique"):
        Table.of(pd.DataFrame({"k": [1, 1]}), key="k")
    with pytest.raises(ValueError, match="unique"):
        patients(key="name").set_value(0, "name", "Bob")


# ── the property: through any edits, a held pick finds the same cells ───────
@st.composite
def edits(draw):
    ops = []
    for _ in range(draw(st.integers(0, 8))):
        ops.append(draw(st.sampled_from(["insert", "delete", "reorder", "set", "rename", "add"])))
    return ops, draw(st.randoms(use_true_random=False))


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.integers(1, 6), edits())
def test_through_any_edits_a_held_pick_finds_the_same_cells_or_says_its_row_is_gone(n, plan):
    ops, rnd = plan
    t = Table.of(pd.DataFrame({"tag": [f"r{i}" for i in range(n)], "v": list(range(n))}), id="T")
    number = rnd.randrange(n)
    held = hold(Pick("p", rows=number, columns="tag"), t)
    tag, fresh, deleted = f"r{number}", n, False
    for op in ops:
        tag_col, v_col = t.name_of(0), t.name_of(1)       # found by column id, as core does
        if op == "insert":
            row = {c: [0] for c in t.names}
            row[tag_col], row[v_col] = [f"r{fresh}"], [fresh]
            t = t.insert_rows(rnd.randrange(len(t) + 1), pd.DataFrame(row))
            fresh += 1
        elif op == "delete" and len(t):
            k = rnd.randrange(len(t))
            deleted |= t.frame()[tag_col].iat[k] == tag
            t = t.delete_rows([k])
        elif op == "reorder":
            order = list(range(len(t)))
            rnd.shuffle(order)
            t = t.reorder(order)
        elif op == "set" and len(t):
            t = t.set_value(rnd.randrange(len(t)), v_col, rnd.randrange(100))
        elif op == "rename":
            t = t.rename_column(tag_col, tag_col + "x")
        elif op == "add":
            t = t.add_column(f"c{fresh}", [0] * len(t), at=rnd.randrange(len(t.names) + 1))
            fresh += 1
    r = resolve(held, t)
    if deleted:
        assert r.pick is None and r.problems[0].condition == "ID1"
    else:
        assert r.problems == () and r.warnings == ()
        assert t.frame().at[r.pick.rows, r.pick.columns] == tag
