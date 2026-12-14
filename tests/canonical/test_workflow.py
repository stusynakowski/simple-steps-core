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
    k._run("d")
    assert k._table("d").frame()["d"].tolist() == [2, 4]


def test_two_kernels_run_one_workflow_and_both_see_an_edit():
    w = Workflow(tools=[double])
    w["p"] = pd.DataFrame({"n": [1]})
    w["d"] = double[mod.map()](wf["p"])
    a, b = Kernel(w), Kernel(w)
    a._run("d")
    b._run("d")
    w["p"] = pd.DataFrame({"n": [5]})
    assert a._state("d").state == b._state("d").state == "stale"
    a._run("d")
    assert a._table("d").frame()["d"].tolist() == [10] and b._state("d").state == "stale"


def test_the_kernel_is_the_parent_its_workflow_comes_from_it(tmp_path):
    # owner, 2026-12-01 (D37): "the kernel should be the parent… instantiate a workflow from it"
    k = Kernel(tools=[double])
    w = k.workflow
    assert w.kernel is k and w.tools == k.tools
    w["p"] = pd.DataFrame({"n": [1, 2]})
    w["d"] = double[mod.map()](wf["p"])
    assert w["d"].run().step == "completed" and k._table("d").frame()["d"].tolist() == [2, 4]
    with pytest.raises(TypeError):
        k["p"] = pd.DataFrame({"n": [1]})                # edits go to the workflow
    k.save(tmp_path)
    back = Kernel.load(tmp_path, tools=[double])
    assert back.workflow.kernel is back and back._state("d").state == "completed"
    shared = Kernel(workflow=w)                           # several kernels on one workflow (D28)
    assert shared.workflow is w and w.kernel is k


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
    assert st.step == "completed" and w["d"].state.step == "completed"
    assert w["d"].data.sheet["d"].tolist() == [2, 4]
    assert w["d"].expression.text == 'double[mod.calls.each_row(), mod.output.place("row")](n=wf["p"])'
    assert w.kernel is w.kernel                           # built once, on first use
    w.run()
    assert {w[s].state.step for s in w.steps} == {"completed"}


def test_the_handle_is_a_pick_of_its_own_workflow():
    w = make()
    w["e"] = double[mod.map()](w["d"])                    # the same as wf["d"]
    w["f"] = double[mod.map()](wf["d"])
    assert w["e"].expression.text.replace('"e"', '"f"') == w["f"].expression.text.replace('"e"', '"f"')
    assert 'wf["d"]' in w["e"].expression.text
    w["e"].run()
    assert w["e"].data.sheet["e"].tolist() == [4, 8]


def test_workflows_are_isolated():
    a, b = make(), make()
    with pytest.raises(ValueError, match="isolated.*'p'"):
        b["x"] = double[mod.map()](a["p"])
    b["x"] = double[mod.map()](wf["p"])                   # wf: the workflow it's assigned to
    assert b.steps[-1] == "x"


# ── 5e (owner, 2026-12-01: D34-D36): the staged state is the workflow's; it logs
# its changes, saved, with who made each ─────────────────────────────────────
def test_the_staged_state_needs_no_kernel():
    w = Workflow(tools=[double])
    w["p"] = pd.DataFrame({"n": [1, 2]})
    w["d"] = double[mod.map()](wf["p"])
    w["bad"] = 'double[mod.calls.each_row(), mod.output.place("row")](n=wf["p"]["nope"])'
    assert tuple(c.name for c in w["d"].state.columns) == ("d",) and w["d"].state.problems == ()
    assert w["d"].expression.said and "by position" in w["d"].expression.said[0]
    assert [p.condition for p in w["bad"].state.problems] == ["C2"]
    assert w._kernels == [] and w._own is None                      # nothing ran, no kernel made


def test_every_change_is_logged_with_who():
    w = Workflow(tools=[double])
    w["p"] = pd.DataFrame({"n": [1, 2]})
    with w.as_client("ann · tab 2"):
        w["d"] = 'double[mod.map()](wf["p"])'
    w.edit("p", lambda t: t.set_value(0, "n", 5))
    assert w.version == 3 and [e.version for e in w.log_since(0)] == [1, 2, 3]
    p, d, e = w.log_since(0)
    assert (p.kind, p.step, p.by) == ("set", "p", "python")
    assert (d.kind, d.step, d.by, d.written) == ("set", "d", "ann · tab 2", 'double[mod.map()](wf["p"])')
    assert d.canonical.startswith("double[mod.calls.each_row()") and d.said and d.problems == ()
    assert (e.kind, e.step) == ("edit", "p")
    assert [x.step for x in w.log_since(1)] == ["d", "p"]


def test_the_log_is_saved_with_the_workflow(tmp_path):
    w = Workflow(tools=[double])
    w["p"] = pd.DataFrame({"n": [1]})
    with w.as_client("bob"):
        w["d"] = double[mod.map()](wf["p"])
    w.kernel.save(tmp_path)
    back = Kernel.load(tmp_path, tools=[double]).workflow
    assert back.version == w.version
    assert [(e.version, e.kind, e.step, e.by, e.written, e.canonical) for e in back.log_since(0)] == \
           [(e.version, e.kind, e.step, e.by, e.written, e.canonical) for e in w.log_since(0)]
