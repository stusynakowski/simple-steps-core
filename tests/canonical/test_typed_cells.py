"""A value typed into a column with a hard type (numbers, whole numbers,
true or false, dates, text) that it can't hold is refused, said plainly,
the column unchanged (owner, 2026-12-22: "refuse if there is a hard typing
restriction"). A column without one (object) takes anything."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.canonical.messages import Refused, SetCell
from simple_steps_core.engine import Kernel


def step(tmp_path, values):
    k = Kernel(folder=tmp_path)
    k.workflow["p"] = pd.DataFrame({"c": values})
    return k, k.workflow


@pytest.mark.parametrize("values, typed, said", [
    ([1.0, 2.0], "hot", "'c' holds numbers, and 'hot' is text"),
    ([1, 2], 3.5, "'c' holds whole numbers, and 3.5 is a number"),
    ([True, False], "x", "'c' holds true or false, and 'x' is text"),
    (["a", "b"], 5, "'c' holds text, and 5 is a whole number"),
    (pd.to_datetime(["2026-01-01", "2026-01-02"]), "x", "'c' holds dates, and 'x' is text"),
])
def test_refused_said_plainly(tmp_path, values, typed, said):
    k, w = step(tmp_path, values)
    before = w["p"].data.sheet["c"].tolist()
    with pytest.raises(TypeError) as e:
        w["p"][0]["c"] = typed
    assert str(e.value).startswith(said)
    assert w["p"].data.sheet["c"].tolist() == before


def test_a_number_into_a_number_column(tmp_path):
    k, w = step(tmp_path, [1.0, 2.0])
    w["p"][0]["c"] = 3
    assert w["p"].data.sheet["c"].tolist() == [3.0, 2.0]


def test_a_column_without_a_hard_type_takes_anything(tmp_path):
    k, w = step(tmp_path, pd.Series([1, "a"], dtype=object))
    w["p"][0]["c"] = "hot"
    assert w["p"].data.sheet["c"].tolist() == ["hot", "a"]


def test_by_message_refused_saying_why(tmp_path):
    k, w = step(tmp_path, [1.0, 2.0])
    reply = k.handle(SetCell(w.version, w["p"].identity, 0, "c", "hot"))
    assert isinstance(reply, Refused) and "'c' holds numbers" in str(reply)
