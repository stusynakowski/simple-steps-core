"""Set one cell where you see it (owner, 2026-12-22): ``w["p"][row]["column"]
= value``, and ``SetCell`` for the app. Only a data step takes typed values
(the app's 135 E1); a computed step's cells are its expression's, refused
saying how to change it or to edit a copy of its values (135 E8, "copy as
values": ``w["f_values"] = w["f"].data.sheet``, a new data step, no link)."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import simple_step_tool
from simple_steps_core.messages import SetCell, Snapshot

CALLS: list = []


@simple_step_tool
def double(n: int) -> int:
    CALLS.append(n)
    return n * 2


def session():
    k = Kernel(tools=[double])
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1, 2, 3]})
    w["d"] = 'double[mod.map()](wf["p"])'
    w.run()
    CALLS.clear()
    return k, w


def test_a_data_cell_is_set_in_one_line_and_its_readers_go_stale():
    k, w = session()
    w["p"][1]["n"] = 20
    assert w["p"].data.sheet["n"].tolist() == [1, 20, 3] and w["d"].status == "stale"
    w.run()
    assert CALLS == [20] and w["d"].data.sheet["d"].tolist() == [2, 40, 6]      # only that cell


def test_its_undo_takes_it_back():
    k, w = session()
    w["p"][1]["n"] = 20
    w["p"].undo()
    assert w["p"].data.sheet["n"].tolist() == [1, 2, 3] and w["d"].status == "completed"


def test_a_computed_cell_is_refused_saying_how_to_edit_a_copy():
    k, w = session()
    with pytest.raises(ValueError, match=r'computed.*w\["d_values"\] = w\["d"\]\.data\.sheet'):
        w["d"][0]["d"] = 99
    w["d_values"] = w["d"].data.sheet                             # copy as values: a data step
    w["d_values"][0]["d"] = 99
    assert w["d_values"].data.sheet["d"].tolist() == [99, 4, 6] and w["d"].data.sheet["d"].tolist() == [2, 4, 6]


@pytest.mark.parametrize("change, error, says", [
    (lambda w: w["p"].__getitem__(9).__setitem__("n", 1), IndexError, "no row 9"),
    (lambda w: w["p"].__getitem__(0).__setitem__("nope", 1), KeyError, "no column 'nope'"),
    (lambda w: w["p"].__setitem__("n", 1), TypeError, 'w["p"][row]["column"] = value'),
    (lambda w: w["p"].__getitem__(slice(0, 2)).__setitem__("n", 1), TypeError, "one cell"),
])
def test_what_isn_t_one_cell_is_said(change, error, says):
    k, w = session()
    with pytest.raises(error, match=says.replace("[", r"\[").replace("]", r"\]")):
        change(w)


def test_through_k_handle():
    k, w = session()
    v = k.handle(Snapshot()).version
    done = k.handle(SetCell(version=v, step=w["p"].identity, row=0, column="n", value=10))
    assert type(done).__name__ == "Done" and w["p"].data.sheet["n"].tolist() == [10, 2, 3]
    refused = k.handle({"type": "SetCell", "version": k.handle(Snapshot()).version,
                        "step": w["d"].identity, "row": 0, "column": "d", "value": 1})
    assert refused["type"] == "Refused" and "computed" in refused["problems"][0]["message"]


def test_its_text_says_the_edit():
    """Found 2026-12-22: a data step written as text kept its old text after
    a cell edit, so the formula bar showed the old values (135 E2)."""
    k = Kernel()
    w = k.workflow
    w["p"] = "load_table(data='{\"n\": [1, 2, 3]}')"
    w["p"][1]["n"] = 20
    assert w["p"].expression.written == "load_table(data='{\"n\": [1, 20, 3]}')"
    w["p"].undo()
    assert w["p"].expression.written == "load_table(data='{\"n\": [1, 2, 3]}')"
