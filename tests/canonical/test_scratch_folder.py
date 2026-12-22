"""Without a folder, a table that can't be written in its step's text (a
date column, thousands of rows) is kept in the kernel's scratch folder and
read from there, as an unsaved spreadsheet works (owner, 2026-12-22). D16
holds: the step reads a file. k.save(folder) moves it into the folder."""

from __future__ import annotations

import gc
from pathlib import Path

import pandas as pd

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import mod, simple_step_tool, wf


@simple_step_tool
def year(when: pd.Timestamp) -> int:
    return when.year


DATES = pd.DataFrame({"when": pd.to_datetime(["2026-01-01", "2027-02-01"])})


def test_a_date_table_works_without_a_folder():
    k = Kernel(tools=[year])
    w = k.workflow
    w["q"] = DATES
    w["y"] = year[mod.map()](wf["q"]["when"])
    assert w["q"].status == "completed"
    assert w["y"].run() == "completed" and w["y"].data.sheet["y"].tolist() == [2026, 2027]


def test_a_big_table_works_without_a_folder():
    k = Kernel()
    k.workflow["big"] = pd.DataFrame({"n": range(5000)})
    assert k.workflow["big"].status == "completed"


def test_a_small_table_stays_in_its_text():
    k = Kernel()
    k.workflow["p"] = pd.DataFrame({"n": [1, 2]})
    assert k.workflow._steps["p"].source == "inline" and getattr(k, "_scratch_folder", None) is None


def test_an_edit_keeps_it_readable():
    k = Kernel()
    k.workflow["q"] = DATES
    k.workflow["q"][0]["when"] = pd.Timestamp("2030-01-01")
    assert k.workflow["q"].status == "completed"
    assert Path(k.workflow._steps["q"].source).exists()


def test_save_moves_it_into_the_folder(tmp_path):
    k = Kernel(tools=[year])
    k.workflow["q"] = DATES
    k.save(tmp_path)
    back = Kernel.load(tmp_path, tools=[year])
    assert back.workflow["q"].status == "completed"
    assert back.workflow["q"].data.sheet["when"].tolist() == DATES["when"].tolist()
    assert not Path(back.workflow._steps["q"].source).is_absolute()


def test_the_scratch_folder_goes_with_the_kernel():
    k = Kernel()
    k.workflow["q"] = DATES
    scratch = k._scratch_folder
    assert scratch.exists()
    del k
    gc.collect()
    assert not scratch.exists()
