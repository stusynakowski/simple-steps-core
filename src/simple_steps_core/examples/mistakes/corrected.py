"""The app's bad_examples, corrected: the shared sources, then each case's
fix under the case's name (cases.py)."""

from __future__ import annotations

from .. import Example
from ..standard import to_rows
from . import cases as C
from . import tools as T
from ._expected import EXPECTED

TOOLS = (to_rows, T.double_n, T.greet, T.label, T.add_one, T.add_one_or_zero, T.reciprocal,
         T.describe_text, T.describe_rows)

#: fixes refused today, left out, each with what it waits on (none since D72)
WAITING: dict = {}


def write(w) -> None:
    for name, text in C.SOURCES + C.CORRECTED_SETUP:
        w[name] = text
    for case in C.CASES:
        if case.id not in WAITING:
            w[case.id] = case.fixed


EXAMPLE = Example(
    name="corrected",
    title="Corrected",
    about="The app's bad_examples: the same steps as the mistakes, each written right.",
    tools=TOOLS,
    write=write,
    expected=EXPECTED.get("corrected", {}),
)
