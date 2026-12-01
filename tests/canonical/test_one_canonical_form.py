"""D38 (owner, 2026-12-01): any way of writing a step is fine when it maps
deterministically to one canonical form. Each case, written in Python, in
Python again and as text (what the UI sends), opens to the same canonical
text, and that text reads back as itself (cleanup.md §1)."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.canonical.text import to_text
from simple_steps_core.lang import (join, melt, mod, pivot, read, simple_step_tool, wf)


@simple_step_tool
def bmi(weight: float, height: float) -> float:
    return weight / height ** 2


@simple_step_tool
def is_adult(age: int) -> bool:
    return age >= 18


@simple_step_tool
def words(text: str) -> list[str]:
    return text.split()


@simple_step_tool
def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs)


@simple_step_tool
def describe(df: pd.DataFrame) -> pd.DataFrame:
    return df.describe().reset_index()


@simple_step_tool
def make(n: int) -> pd.DataFrame:
    return pd.DataFrame({"i": range(n)})


@simple_step_tool
def scale(x: float, by: float = 1.0) -> float:
    return x * by


TOOLS = [bmi, is_adult, words, mean, describe, make, scale]
NAMES = {**{t.name: t for t in TOOLS}, "mod": mod, "wf": wf, "join": join, "pivot": pivot, "melt": melt}

CASES = [
    'bmi[mod.map()](wf["p"])',
    'bmi[mod.auto()](wf["p"])',
    'bmi[mod.map()](wf["p"]["weight"], wf["p"]["height"])',
    'is_adult[mod.auto()](wf["p"]["age"])',
    'is_adult[mod.filter()](wf["p"]["age"])',
    'words[mod.auto()](wf["p"]["note"])',
    'words[mod.map()](wf["p"]["note"])',
    'describe[mod.auto()](wf["p"])',
    'describe[mod.pipe()](wf["p"])',
    'make[mod.auto()](n=3)',
    'make[mod.source()](n=3)',
    'mean[mod.collapse()](wf["p"]["weight"])',
    'mean[mod.collapse(by="city")](wf["p"]["weight"])',
    'mean[mod.auto()](wf["p"]["weight"])',
    'mean[mod.transform(by="city")](wf["p"]["weight"])',
    'scale[mod.map()](wf["p"]["weight"], by=2.0)',
    'scale[mod.map()](wf["p"]["weight"], by=wf["p"]["weight"].sum())',
    'scale[mod.map(), mod.retry(times=3), mod.name(to="w2")](wf["p"]["weight"], by=2.0)',
    'scale[mod.map()](wf["p"][0:2]["weight"])',
    'scale[mod.map()](x=wf["p"][0]["weight"])',
    'mean[mod.rolling(n=2)](wf["p"]["weight"])',
    'join(wf["p"], wf["q"], on="city", expect="many_to_one")',
    'pivot(wf["p"], index="city", columns="note", values="weight")',
    'melt(wf["p"], id_vars=["city"])',
]


def kernel() -> Kernel:
    k = Kernel(tools=TOOLS)
    k.workflow["p"] = pd.DataFrame({"weight": [70.0, 80.0, 60.0], "height": [1.7, 1.8, 1.6],
                                    "age": [17, 40, 25], "city": ["a", "b", "a"],
                                    "note": ["x y", "z", "q r"]})
    k.workflow["q"] = pd.DataFrame({"city": ["a", "b"], "pop": [1, 2]})
    return k


def canonical(written) -> str:
    k = kernel()
    k.workflow["s"] = written
    assert not k.workflow["s"].state.problems, k.workflow["s"].state.problems
    return k._text("s")


@pytest.mark.parametrize("case", CASES)
def test_every_way_of_writing_it_opens_to_one_canonical_form(case):
    python = canonical(eval(case, dict(NAMES)))
    assert canonical(eval(case, dict(NAMES))) == python          # opened twice
    assert canonical(case) == python                             # as text, as the UI sends it
    assert to_text(read(python, TOOLS)) == python                # read back as itself


@pytest.mark.parametrize("case", CASES)
def test_and_it_runs(case):
    k = kernel()
    k.workflow["s"] = case
    k._run("s")
    assert k._state("s").state == "completed", k._state("s")
