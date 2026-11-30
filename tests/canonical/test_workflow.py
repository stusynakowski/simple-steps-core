"""The workflow and the kernel apart (owner, 2026-12-01, D28): the
workflow is the recipe, staged by assigning; a kernel runs a workflow and
keeps the results; several kernels may run one workflow."""

from __future__ import annotations

import subprocess
import sys

import pandas as pd
import pytest

from simple_steps_core.lang import Workflow, mod, simple_step_tool, wf
from simple_steps_core.engine import Kernel


@simple_step_tool
def double(n: int) -> int:
    return 2 * n


def test_a_workflow_stages_without_a_kernel():
    w = Workflow(tools=[double])
    w["p"] = pd.DataFrame({"n": [1, 2]})
    w["d"] = double[mod.map()](wf["p"])
    assert w.steps == ("p", "d")
    k = Kernel(w)                                         # a kernel takes it as it is
    k.run("d")
    assert k.table("d").frame()["d"].tolist() == [2, 4]


def test_two_kernels_run_one_workflow_and_both_see_an_edit():
    w = Workflow(tools=[double])
    w["p"] = pd.DataFrame({"n": [1]})
    w["d"] = double[mod.map()](wf["p"])
    a, b = Kernel(w), Kernel(w)
    a.run("d")
    b.run("d")
    w["p"] = pd.DataFrame({"n": [5]})
    assert a.state("d").state == b.state("d").state == "stale"
    a.run("d")
    assert a.table("d").frame()["d"].tolist() == [10] and b.state("d").state == "stale"


def test_a_kernel_needs_a_workflow_and_edits_go_to_the_workflow():
    with pytest.raises(TypeError, match="a kernel runs a workflow"):
        Kernel(tools=[double])
    k = Kernel(Workflow())
    with pytest.raises(TypeError):
        k["p"] = pd.DataFrame({"n": [1]})                # no shortcut: edit k.workflow


def test_the_workflow_is_language_no_pandas_to_import_it():
    out = subprocess.run([sys.executable, "-c", "import sys\nfrom simple_steps_core.lang import Workflow\n"
                          "w = Workflow(); print('pandas' in sys.modules)"],
                         capture_output=True, text=True, check=True).stdout
    assert out.strip() == "False"
