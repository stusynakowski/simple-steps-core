"""Big cells on disk, a handle in memory (D74; object-model §18 OS4, OS5;
owner, 2026-12-22: "we write [to disk] the raw data but keep all of the
necessary info to retrieve it in memory"; media by type and anything over
1 MB). In a kernel kept in a folder, an image or a chart, and any value
over ``inline`` bytes, is written once to ``media/`` by its content; the
cell holds a ``Stored``; a tool, and ``cell.value``, get the value."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from simple_steps_core import examples
from simple_steps_core.canonical.kernel import data_version
from simple_steps_core.canonical.messages import jsonable
from simple_steps_core.canonical.stored import Stored
from simple_steps_core.canonical.table import Table
from simple_steps_core.engine import Kernel
from simple_steps_core.lang import simple_step_tool

SEEN: list = []


@simple_step_tool
def image(n: int) -> np.ndarray:
    return np.full((64, 64, 3), n, np.uint8)


@simple_step_tool
def brightness(im: np.ndarray) -> float:
    SEEN.append(type(im))
    return float(im.mean())


@simple_step_tool
def make(n: int) -> object:
    return {1: np.zeros(200_000),                       # 1.6 MB: over 1 MB
            2: np.zeros(100),                           # small: stays
            3: "x" * 2_000_000,                         # big text
            4: (1, 2),                                  # a tuple: as it is
            }[n]


TOOLS = [image, brightness, make]


@pytest.fixture(autouse=True)
def _clear():
    SEEN.clear()


def kept(folder, **settings):
    k = Kernel(tools=TOOLS, folder=folder, **settings)
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1, 2, 3]})
    w["im"] = 'image[mod.map()](wf["p"])'
    w["b"] = 'brightness[mod.map()](wf["im"])'
    w.run()
    return k, w


def test_an_image_is_kept_on_disk_and_its_cell_holds_a_handle(tmp_path):
    k, w = kept(tmp_path / "wf")
    held = w["im"].data.sheet["im"].tolist()
    assert all(isinstance(h, Stored) for h in held)
    c = w["im"].data.cell(0, "im")
    assert (c.cell_type, c.summary) == ("image", "64×64 RGB image") and isinstance(c.value, np.ndarray)
    assert w["b"].data.sheet["b"].tolist() == [1.0, 2.0, 3.0] and SEEN == [np.ndarray] * 3
    k.flush()
    assert len(list((tmp_path / "wf" / "media").iterdir())) == 3
    assert all(h.written for h in held)                               # their values let go


def test_reopened_it_reads_them_from_disk_read_only_and_runs_nothing(tmp_path):
    k, w = kept(tmp_path / "wf")
    k.flush()
    back = Kernel.open(tmp_path / "wf", tools=TOOLS).workflow
    assert back["im"].status == back["b"].status == "completed" and SEEN == [np.ndarray] * 3
    value = back["im"].data.cell(1, "im").value
    assert value.mean() == 2 and not value.flags.writeable                # handed out read-only (OS4)
    back["b2"] = 'brightness[mod.map()](wf["im"])'
    back.run()
    assert back["b2"].data.sheet["b2"].tolist() == [1.0, 2.0, 3.0]


def test_what_s_big_and_what_isn_t(tmp_path):
    k = Kernel(tools=TOOLS, folder=tmp_path / "wf")
    w = k.workflow
    w["p"] = pd.DataFrame({"n": [1, 2, 3, 4]})
    w["m"] = 'make[mod.map()](wf["p"])'
    w.run()
    held = w["m"].data.sheet["m"].tolist()
    assert [isinstance(h, Stored) for h in held] == [True, False, True, False]
    assert held[2].kind == "txt" and held[2].load() == "x" * 2_000_000 and held[3] == (1, 2)


def test_inline_is_the_kernel_s(tmp_path):
    k = Kernel(tools=TOOLS, folder=tmp_path / "wf", inline=10)
    k.workflow["p"] = pd.DataFrame({"n": [3]})
    k.workflow["m"] = 'make[mod.map()](wf["p"])'
    k.workflow.run()
    assert isinstance(k.workflow["m"].data.sheet["m"][0], Stored)
    with pytest.raises(ValueError, match="inline"):
        Kernel(inline=-1)


def test_without_a_folder_everything_stays_in_memory():
    k = Kernel(tools=TOOLS)
    k.workflow["p"] = pd.DataFrame({"n": [1]})
    k.workflow["im"] = 'image[mod.map()](wf["p"])'
    k.workflow.run()
    assert isinstance(k.workflow["im"].data.sheet["im"][0], np.ndarray)


def test_a_handle_reads_as_its_value_does(tmp_path):
    k, w = kept(tmp_path / "wf")
    h = w["im"].data.sheet["im"][0]
    value = np.full((64, 64, 3), 1, np.uint8)
    assert jsonable(h) == jsonable(value)                               # the wire, the examples
    memo = k._memo[w["im"].identity][1]
    assert all(isinstance(o.value, Stored) for o in memo.values())       # the memo keeps handles


def test_an_array_s_version_is_its_content():
    """Found 2026-12-22: a version read an array by its repr, which leaves
    out the middle of a big one: a change there went unseen."""
    a = np.zeros(10_000)
    b = a.copy()
    b[5_000] = 1
    assert repr(a) == repr(b)
    assert data_version(Table.of(pd.DataFrame({"x": [a]}), id="t")) != \
        data_version(Table.of(pd.DataFrame({"x": [b]}), id="t"))


def test_a_save_elsewhere_carries_the_files(tmp_path):
    k, w = kept(tmp_path / "wf")
    k.save(tmp_path / "copy")
    copy = Kernel.load(tmp_path / "copy", tools=TOOLS).workflow
    assert copy["im"].data.cell(2, "im").value.mean() == 3
    assert len(list((tmp_path / "copy" / "media").iterdir())) == 3


def test_a_file_nothing_names_is_removed_when_opened(tmp_path):
    k, w = kept(tmp_path / "wf")
    k.flush()
    (tmp_path / "wf" / "media" / "left-over.npy").write_bytes(b"x")
    Kernel.open(tmp_path / "wf", tools=TOOLS)
    assert not (tmp_path / "wf" / "media" / "left-over.npy").exists()


def test_the_images_example_in_a_folder_gives_what_it_records(tmp_path):
    e = examples.get("images")
    k = Kernel(tools=list(e.tools), resources=list(e.types),
               loaded=e.loaded() if e.loaded else None, folder=tmp_path / "wf")
    e.write(k.workflow)
    k.workflow.run()
    got = {n: examples.observe(k.workflow, n) for n in k.workflow.steps}
    assert examples.compare("images", got) == []
    assert any(isinstance(v, Stored) for n in k.workflow.steps
               for col in k.workflow[n].data.sheet.columns for v in k.workflow[n].data.sheet[col])
