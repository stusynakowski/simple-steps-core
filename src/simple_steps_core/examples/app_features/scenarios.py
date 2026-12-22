"""The app's features as scenarios (owner, 2026-12-22: "run the test
workflows here of stuff that should work, on the backend, and then import
them to the front end to make sure that works"). Each is one of the pieces
the app wires next (core-asks/016, "At v2.0.0a2 and D74"): it passes in core
as written, and in the app once that piece is wired. Each stage is
``k.handle``'s messages, steps by name; a message marked ``"expect":
"Refused"`` should be refused; ``{"type": "Reload"}`` closes the workflow
and opens it again from its folder (``Restart`` is the kernel's own message:
every output dropped, all staged). The record says what every step gives
after each stage, the tool calls it made, and the replies that matter."""

from __future__ import annotations

import numpy as np

from ...lang import simple_step_tool
from .. import Scenario
from ._expected import EXPECTED


@simple_step_tool
def double(n: int) -> int:
    """Twice n."""
    return n * 2


@simple_step_tool
def swatch(n: int) -> np.ndarray:
    """A 64×64 RGB image, every pixel n."""
    return np.full((64, 64, 3), n, np.uint8)


@simple_step_tool
def brightness(image: np.ndarray) -> float:
    """An image's mean value."""
    return float(image.mean())


def _data(column: str, values: list) -> str:
    return f"load_table(data='{{\"{column}\": {values}}}')"


def _add(name: str, text: str) -> dict:
    return {"type": "AddStep", "name": name, "text": text}


def _run() -> dict:
    return {"type": "Run"}


_SNAPSHOT = {"type": "Snapshot"}

SCENARIOS = (
    Scenario(
        name="data-entry",
        title="Typing into a data cell",
        about="A cell of a data step typed (SetCell): the step reading it calls its tool for that cell "
              "only, and the data step's text says the new value. A computed step's cell is refused; "
              "its values copied as a new data step can be typed into (D75; the app's 135 E1, E8).",
        tools=(double,),
        stages=(
            ("data and a reader", (_add("p", _data("n", [1, 2, 3])),
                                   _add("d", 'double[mod.map()](wf["p"])'), _run())),
            ("a cell typed", ({"type": "SetCell", "step": "p", "row": 1, "column": "n", "value": 20},
                              _run(), _SNAPSHOT)),
            ("a computed cell refused", ({"type": "SetCell", "step": "d", "row": 0, "column": "d",
                                         "value": 99, "expect": "Refused"},)),
            ("copied as values, then typed into", (_add("d_values", _data("d", [2, 40, 6])),
                                                   {"type": "SetCell", "step": "d_values", "row": 0,
                                                    "column": "d", "value": 99}, _run())),
        ),
        expected=EXPECTED.get("data-entry", {}),
        wires="016 piece 5: typing into a data cell (SetCell)",
    ),
    Scenario(
        name="sections",
        title="Sections",
        about="A section made over two steps, run on its own (the step after it isn't), renamed and "
              "removed; the snapshot lists the sections each time (the app's 016 A1).",
        tools=(double,),
        stages=(
            ("four steps", (_add("p", _data("n", [1, 2])), _add("a", 'double[mod.map()](wf["p"])'),
                            _add("b", 'double[mod.map()](wf["a"])'), _add("c", 'double[mod.map()](wf["b"])'))),
            ("a section made", ({"type": "SetSection", "name": "prep", "first": "a", "last": "b"},
                                _SNAPSHOT)),
            ("the section run", ({"type": "RunSection", "name": "prep"}, _SNAPSHOT)),
            ("renamed", ({"type": "RenameSection", "name": "prep", "new": "setup"}, _SNAPSHOT)),
            ("removed", ({"type": "RemoveSection", "name": "setup"}, _SNAPSHOT)),
            ("a step in two sections refused", (
                {"type": "SetSection", "name": "one", "first": "a", "last": "b"},
                {"type": "SetSection", "name": "two", "first": "b", "last": "c", "expect": "Refused"})),
        ),
        expected=EXPECTED.get("sections", {}),
        wires="016 piece 2: sections on open and by message",
    ),
    Scenario(
        name="rename-keeps-readers",
        title="A rename keeps its readers",
        about="A step that two others read, renamed: their text says the new name, they stay "
              "completed, and a run calls nothing (D46; the app's 016 A2).",
        tools=(double,),
        stages=(
            ("three steps, run", (_add("numbers", _data("n", [1, 2, 3])),
                                  _add("d", 'double[mod.map()](wf["numbers"])'),
                                  _add("e", 'double[mod.map()](wf["d"])'), _run())),
            ("numbers renamed", ({"type": "RenameStep", "step": "numbers", "name": "nums"}, _SNAPSHOT)),
            ("run again", (_run(),)),
        ),
        expected=EXPECTED.get("rename-keeps-readers", {}),
        wires="016 piece 3: a rename sent alone",
    ),
    Scenario(
        name="agent-proposal",
        title="The agent's proposal, checked whole",
        about="Proposals checked without changing anything: a good one; one removing a step another "
              "still reads (CP5); one reading a step that isn't there (CheckProposal).",
        tools=(double,),
        stages=(
            ("two steps, run", (_add("p", _data("n", [1, 2])), _add("d", 'double[mod.map()](wf["p"])'),
                                _run())),
            ("a good proposal", ({"type": "CheckProposal", "steps": [
                {"name": "t", "text": 'double[mod.map()](wf["d"])'},
                {"name": "u", "text": 'double[mod.map()](wf["t"])'}], "remove": []},)),
            ("a removal that leaves a reader", ({"type": "CheckProposal", "steps": [], "remove": ["p"]},)),
            ("a step reading nothing there", ({"type": "CheckProposal", "steps": [
                {"name": "x", "text": 'double[mod.map()](wf["nope"])'}], "remove": []},)),
        ),
        expected=EXPECTED.get("agent-proposal", {}),
        wires="016 piece 4: the agent's CheckProposal",
    ),
    Scenario(
        name="reload",
        title="Reload and restart",
        about="Images made and measured in a workflow kept in a folder. Reloaded (closed, opened "
              "again from its folder): as it is now, every step completed, nothing re-run, the images "
              "summarised without being read; a cell typed after: what reads it runs again, every cell "
              "of it, since lazy runs' memory of each call (D58) isn't kept in the folder yet. Then "
              "restarted (Restart): the same expressions, every output dropped, all staged; run, all "
              "computed again (D74, D76; the app's M10, M11).",
        tools=(swatch, brightness),
        kept=True,
        stages=(
            ("images, made and measured", (_add("p", _data("n", [10, 20, 30])),
                                           _add("im", 'swatch[mod.map()](wf["p"])'),
                                           _add("b", 'brightness[mod.map()](wf["im"])'), _run(),
                                           {"type": "GetSheet", "step": "im", "start": 0, "stop": 3})),
            ("reloaded", ({"type": "Reload"}, _SNAPSHOT,
                          {"type": "GetSheet", "step": "im", "start": 0, "stop": 3})),
            ("run again", (_run(),)),
            ("a cell typed, then run", ({"type": "SetCell", "step": "p", "row": 0, "column": "n", "value": 40},
                                        _run())),
            ("restarted", ({"type": "Restart"},)),
            ("run after the restart", (_run(),)),
        ),
        expected=EXPECTED.get("reload", {}),
        wires="016 piece 1: a folder per 2.0 workflow, reload and restart; the grid's summaries (piece 6)",
    ),
)
