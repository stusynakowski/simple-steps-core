"""The app's image_processing example: a folder of images as a resource
(``sample_images/``, beside the tools), images as numpy arrays in cells,
filters and sorts over them. ``strip`` folds the thumbnails into one (a
fold, rules.md §0.D): folds are planned (simple_steps_core.planned), so it's invalid
until then, and says so."""

from __future__ import annotations

from ...lang import mod, res, wf, zip_
from .. import Example
from . import tools as T
from ._expected import EXPECTED

TOOLS = (T.image_width, T.mean_brightness, T.average_color, T.is_dark, T.to_grayscale, T.invert,
         T.thumbnail, T.film_strip)
TYPES = (T.ImageDirectory,)


def write(w) -> None:
    w.define("image_directory", "ImageDirectory", path="sample_images")
    w["files"] = res["image_directory"].files[mod.source()]()
    w["images"] = res["image_directory"].load[mod.map(), mod.name("image")](wf["files"])
    w["widths"] = T.image_width[mod.map(), mod.name("width")](wf["images"])
    w["brightness"] = T.mean_brightness[mod.map(), mod.name("brightness")](wf["images"])
    w["colors"] = T.average_color[mod.map(), mod.name("color")](wf["images"])
    w["named"] = zip_(wf["files"], wf["images"])
    w["dark"] = T.is_dark[mod.filter()](wf["named"], threshold=80)
    w["bright_by_file"] = zip_(wf["files"], wf["brightness"])
    w["brightest"] = mod.sort(by="brightness", ascending=False)(wf["bright_by_file"])
    w["grey"] = T.to_grayscale[mod.map(), mod.name("grey")](wf["images"])
    w["negatives"] = T.invert[mod.map(), mod.name("negative")](wf["images"])
    w["thumbs"] = T.thumbnail[mod.map(), mod.name("thumb")](wf["images"], size=32)
    w["strip"] = T.film_strip[mod.collapse()](wf["thumbs"])


EXAMPLE = Example(
    name="images",
    title="Images",
    about="The app's image_processing example: a folder of images as a resource, images in "
          "cells, filters and sorts over them.",
    tools=TOOLS,
    write=write,
    expected=EXPECTED.get("images", {}),
    types=TYPES,
)
