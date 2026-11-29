"""Combine: keys that never match, and a mixed column, said (roadmap phase
2: joins.md JN4, JN11; JF1, JF2).

Decided 2026-11-23 (owner, accepted with joins.md): a join on keys of types
that never match (text against numbers) is refused when declared, naming
both and the fix (JF2: the step failed at the run with pandas' message);
a stack whose column holds one type in one input and another in the next
says the column is mixed now (JF1: nothing was said).
"""

from __future__ import annotations

import pandas as pd

from simple_steps_core import Catalog, Kernel, join, stack, wf


def kernel() -> Kernel:
    k = Kernel(Catalog(tools=[]))
    k["texts"] = pd.DataFrame({"id": ["1", "2"], "v": ["a", "b"]})
    k["ints"] = pd.DataFrame({"id": [2, 3], "w": ["x", "y"]})
    k["more"] = pd.DataFrame({"id": [7, 8], "w": ["p", "q"]})
    return k


def test_a_join_on_keys_that_never_match_is_refused_when_declared():
    k = kernel()
    k["j"] = join(wf["texts"], wf["ints"], on="id")
    (problem,) = k.step("j").problems
    assert "'texts' has id as str" in problem and "'ints' has id as int" in problem
    assert "mod.cast(id=" in problem


def test_a_join_on_keys_of_one_type_is_fine():
    k = kernel()
    k["j"] = join(wf["ints"], wf["more"], on="id", how="outer")
    assert k.step("j").problems == ()


def test_a_stack_that_mixes_a_columns_types_says_so():
    k = kernel()
    k["s"] = stack(wf["texts"][["id"]], wf["ints"][["id"]])
    k.run("s")
    assert any("id is mixed now" in str(w) for w in k.step("s").warnings)


def test_a_stack_of_one_type_says_nothing():
    k = kernel()
    k["s"] = stack(wf["ints"], wf["more"])
    k.run("s")
    assert not k.step("s").warnings
