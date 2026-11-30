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


# ── 5d (owner, 2026-12-01: D31, D32): a step handle; the workflow's own kernel;
# the handle as a pick, within its own workflow only ─────────────────────────
def make():
    w = Workflow(tools=[double])
    w["p"] = pd.DataFrame({"n": [1, 2]})
    w["d"] = double[mod.map()](wf["p"])
    return w


def test_a_step_runs_from_its_workflow():
    w = make()
    st = w["d"].run()                                     # p first, then d, on w's own kernel
    assert st.state == "completed" and w["d"].state == "completed"
    assert w["d"].table["d"].tolist() == [2, 4]
    assert w["d"].text == 'double[mod.calls.each_row(), mod.output.place("row")](n=wf["p"])'
    assert w.kernel is w.kernel                           # built once, on first use
    w.run_all()
    assert {w[s].state for s in w.steps} == {"completed"}


def test_the_handle_is_a_pick_of_its_own_workflow():
    w = make()
    w["e"] = double[mod.map()](w["d"])                    # the same as wf["d"]
    w["f"] = double[mod.map()](wf["d"])
    assert w["e"].text.replace('"e"', '"f"') == w["f"].text.replace('"e"', '"f"')
    assert 'wf["d"]' in w["e"].text
    w["e"].run()
    assert w["e"].table["e"].tolist() == [4, 8]


def test_workflows_are_isolated():
    a, b = make(), make()
    with pytest.raises(ValueError, match="isolated.*'p'"):
        b["x"] = double[mod.map()](a["p"])
    b["x"] = double[mod.map()](wf["p"])                   # wf: the workflow it's assigned to
    assert b.steps[-1] == "x"
