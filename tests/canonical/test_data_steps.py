"""Data steps (owner, 2026-12-01: D0, D14-D16): assigning a value is loading
it, in the canonical form, replicable from the text. Inline JSON up to about
1,000 cells when JSON keeps it exactly: core.load_table(data='...'); a table
only in memory makes its step invalid (a valid workflow starts only from
literals or resources), and its readers with it, until the session is saved:
then the step reads its file, load_table(path=...)."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.canonical import Tool, core, mod, to_text, wf
from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.canonical.workflow import Workflow
from simple_steps_core.canonical.loading import load_table

SMALL = pd.DataFrame({"n": [1, 2, 3], "x": [1.5, None, 2.0], "s": ["a", "b", None]})
DATES = pd.DataFrame({"when": pd.to_datetime(["2026-01-01", "2026-01-02"])})
LOAD = 'core.load_table[mod.calls.once(), mod.output.unnest(into="table")]'


def double(n: int) -> int:
    return 2 * n


def test_a_small_exact_table_is_its_own_text():
    k = Kernel()
    k.workflow["p"] = SMALL
    json_text = '{"n": [1, 2, 3], "x": [1.5, null, 2.0], "s": ["a", "b", null]}'
    assert k._text("p") == to_text(core.load_table[mod.calls.once(), mod.output.unnest(into="table")](
        data=json_text))
    assert k._state("p") == "completed"
    again = Kernel()
    again.workflow["p"] = k._text("p")                                    # the text gives the same data step
    assert again._state("p") == "completed"
    pd.testing.assert_frame_equal(again._table("p").frame(), k._table("p").frame())


def test_load_table_reads_inline_json():
    pd.testing.assert_frame_equal(load_table(data='{"n": [1, 2]}'), pd.DataFrame({"n": [1, 2]}))
    with pytest.raises(ValueError, match="path= or data="):
        load_table()


def test_python_spelling_is_the_same_step():
    k, j = Kernel(), Kernel()
    k.workflow["p"] = pd.DataFrame({"n": [1, 2]})
    j.workflow["p"] = core.load_table[mod.calls.once(), mod.output.unnest(into="table")](data='{"n": [1, 2]}')
    assert k._text("p") == j._text("p")


@pytest.mark.parametrize("frame", [DATES, pd.DataFrame({"n": range(1001)})], ids=["dates", "large"])
def test_not_inline_is_read_from_the_scratch_folder_until_saved(frame, tmp_path):
    """D16 with D78: a table that can't be inline is read from a file: the
    kernel's scratch folder until it's saved, then the folder's."""
    k = Kernel(tools=[double])
    k.workflow["p"] = frame
    k.workflow["q"] = 'double[mod.map()](wf["p"]["n"])' if "n" in frame else 'mod.sort(by="when")(wf["p"])'
    assert k._state("p") == "completed" and k._state("q") == "staged"
    assert k._text("p").startswith(LOAD + f'(path="{k._scratch_folder}')
    k.save(tmp_path)                                            # written to the folder: now read from it
    assert k._state("p") == "completed" and k._state("q") == "staged"
    assert k._text("p").startswith(LOAD + '(path="tables/') and k._text("p").endswith('table.parquet")')
    loaded = Kernel.load(tmp_path, tools=[double])
    assert loaded._text("p") == k._text("p") and loaded._state("p") == "completed"
    pd.testing.assert_frame_equal(loaded._table("p").frame(), k._table("p").frame())


def test_a_saved_table_file_is_read_exactly_by_load_table(tmp_path):
    k = Kernel()
    k.workflow["p"] = DATES
    k.save(tmp_path)
    path = k._text("p").split('path="')[1].split('"')[0]
    pd.testing.assert_frame_equal(load_table(path=str(tmp_path / path)), DATES)


def test_an_edit_keeps_the_text_in_step():
    k = Kernel()
    k.workflow["p"] = pd.DataFrame({"n": [1, 2]})
    k.workflow.edit("p", lambda t: t.set_value(0, "n", 5))
    assert '\\"n\\": [5, 2]' in k._text("p")
