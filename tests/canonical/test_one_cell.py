"""A pandas Series assigned as a step is a one-column table, named by its
name (or the step's); ``cell(value)`` keeps any value whole as the step's
one cell (owner, 2026-12-22). A table or Series in a cell is kept in a file
as Parquet, so it saves and loads back."""

from __future__ import annotations

import pandas as pd

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import cell

DF = pd.DataFrame({"n": [1, 2, 3]}, index=[10, 20, 30])


def test_a_series_is_a_one_column_table():
    w = Kernel().workflow
    w["s"] = DF["n"]
    assert w["s"].status == "completed"
    assert w["s"].data.sheet.columns.tolist() == ["n"] and w["s"].data.sheet["n"].tolist() == [1, 2, 3]


def test_a_series_without_a_name_takes_the_step_s():
    w = Kernel().workflow
    w["s"] = pd.Series([1.5, 2.5])
    assert w["s"].data.sheet.columns.tolist() == ["s"]


def test_cell_keeps_a_series_whole():
    w = Kernel().workflow
    w["c"] = cell(DF["n"])
    assert w["c"].status == "completed" and w["c"].data.sheet.shape == (1, 1)
    assert w["c"].data.sheet.iloc[0, 0].tolist() == [1, 2, 3]


def test_cell_keeps_a_table_and_a_list_whole():
    w = Kernel().workflow
    w["t"], w["l"] = cell(DF), cell([1, 2])
    assert isinstance(w["t"].data.sheet.iloc[0, 0], pd.DataFrame)
    assert w["l"].data.sheet.iloc[0, 0] == [1, 2]


def test_cells_holding_tables_save_and_load(tmp_path):
    k = Kernel()
    k.workflow["t"], k.workflow["c"] = cell(DF), cell(DF["n"].rename("n"))
    k.save(tmp_path)
    back = Kernel.load(tmp_path).workflow
    assert back["t"].status == "completed"
    pd.testing.assert_frame_equal(back["t"].data.sheet.iloc[0, 0], DF)
    pd.testing.assert_series_equal(back["c"].data.sheet.iloc[0, 0], DF["n"])
