"""The app's image_processing example on the new core (D13, D61): a folder
of images as a resource, images as numpy arrays in cells, filters and sorts
over them; every answer its runme.py expects, then saved and loaded back
(cells holding images). Needs Pillow: skipped, said, without it."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("PIL", reason="the images example reads PNG files with Pillow (D61)")

from simple_steps_core.engine import Kernel  # noqa: E402
from simple_steps_core.lang import Catalog  # noqa: E402

from . import tools as T  # noqa: E402

HERE = Path(__file__).parent
SAVED = json.loads((HERE / "images.simple-steps-workflow").read_text())
TOOLS = [T.image_width, T.mean_brightness, T.average_color, T.is_dark, T.to_grayscale, T.invert,
         T.thumbnail, T.film_strip]

SPELLED = {'identity[mod.sort(by="brightness", ascending=False)](wf["bright_by_file"])':
           'mod.sort(by="brightness", ascending=False)(wf["bright_by_file"])'}
#: a reducer (acc, thumb) folded by collapse: folds are phase 7
WAITING = {"strip": "film_strip(acc, thumb) is a reducer: folds are phase 7"}

FILES = ["checkerboard.png", "forest.png", "night.png", "ocean.png", "sunset.png"]
#: from the app's examples/image_processing/runme.py
EXPECT = {
    "files": ("file", FILES),
    "widths": ("width", [96] * 5),
    "brightness": ("brightness", [127.5, 48.0, 16.6, 116.2, 132.9]),
    "colors": ("color", ["#808080", "#1a571e", "#090b1f", "#147dcd", "#d75564"]),
    "dark": ("file", ["forest.png", "night.png"]),
    "brightest": ("file", ["sunset.png", "checkerboard.png", "ocean.png", "forest.png", "night.png"]),
}
SHAPES = {"images": ("image", (96, 96, 3)), "thumbs": ("thumb", (32, 32, 3))}


def build() -> Kernel:
    k = Kernel(Catalog(tools=TOOLS, resources=[T.ImageDirectory]))
    w = k.workflow
    for name, spec in SAVED["resources"].items():
        w.define(name, spec["type"], **spec.get("settings", {}))
    for step in SAVED["steps"]:
        if step["name"] not in WAITING:
            w[step["name"]] = SPELLED.get(step["expression"], step["expression"])
    return k


@pytest.fixture(scope="module")
def ran() -> Kernel:
    k = build()
    k.workflow.run()
    return k


def test_every_step_completes(ran):
    w = ran.workflow
    assert {n: str(w[n].status) for n in w.steps} == {n: "completed" for n in w.steps}


@pytest.mark.parametrize("step", sorted(EXPECT))
def test_each_answer(ran, step):
    column, values = EXPECT[step]
    assert ran.workflow[step].data.sheet[column].tolist() == values


@pytest.mark.parametrize("step", sorted(SHAPES))
def test_images_in_cells(ran, step):
    column, shape = SHAPES[step]
    assert [v.shape for v in ran.workflow[step].data.sheet[column]] == [shape] * 5


def test_grey_is_grey(ran):
    assert all((v[..., 0] == v[..., 1]).all() for v in ran.workflow["grey"].data.sheet["grey"])


def test_the_reducer_waits_for_folds():
    k = build()
    saved = next(s for s in SAVED["steps"] if s["name"] == "strip")
    k.workflow["strip"] = saved["expression"]
    k.workflow.run()
    if k.workflow["strip"].status != "completed":
        pytest.xfail(WAITING["strip"])


def test_saved_and_loaded_the_same(ran, tmp_path):
    ran.save(tmp_path)
    w = Kernel.load(tmp_path, tools=TOOLS, resources=[T.ImageDirectory]).workflow
    for step, (column, values) in EXPECT.items():
        assert w[step].data.sheet[column].tolist() == values, step
    for step, (column, shape) in SHAPES.items():
        assert [v.shape for v in w[step].data.sheet[column]] == [shape] * 5, step
