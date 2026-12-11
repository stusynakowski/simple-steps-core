"""Resource specs (owner, 2026-12-01: D6, D26, D30; the app's M4): a
resource is declared as a type, defined in a workflow by its settings
(literals, or env("KEY") read when built, never saved), built by the kernel
on first use; a step's run key holds the spec, so changing a setting makes
it stale; one that can't be built is refused, named."""

from __future__ import annotations

import pandas as pd
import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import Workflow, env, mod, res, simple_step_resource, simple_step_tool, wf

BUILT: list[tuple] = []


@simple_step_resource
class Scaler:
    """Multiplies by a factor, with a key it must be given."""

    def __init__(self, factor: float, api_key: str = "") -> None:
        BUILT.append((factor, api_key))
        if api_key == "bad":
            raise RuntimeError("refused key")
        self.factor, self.api_key = factor, api_key


@simple_step_tool
def scale(n: float, by: Scaler) -> float:
    return n * by.factor


def workflow(**settings):
    w = Workflow(tools=[scale], resources=[Scaler])
    w["p"] = pd.DataFrame({"n": [1.0, 2.0]})
    w.define("s", Scaler, **settings)
    w["q"] = scale[mod.map()](wf["p"], by=res["s"])
    return w


def test_a_resource_type_is_described_like_a_tool():
    t = Scaler.__simple_step_resource__
    assert t.name == "Scaler" and t.summary.startswith("Multiplies")
    assert [p.name for p in t.settings] == ["factor", "api_key"] and t.settings[0].required


def test_defined_built_on_first_use_and_run(monkeypatch):
    monkeypatch.setenv("SCALER_KEY", "k1")
    BUILT.clear()
    w = workflow(factor=10.0, api_key=env("SCALER_KEY"))
    k = Kernel(w)
    assert BUILT == [] and k.resource_state("s") == ("not loaded", None)     # nothing until used
    k._run("q")
    assert k._table("q").frame()["q"].tolist() == [10.0, 20.0]
    assert BUILT == [(10.0, "k1")] and k.resource_state("s") == ("ready", None)
    k._run("q")
    assert len(BUILT) == 1                                                   # built once per kernel


def test_settings_are_checked_against_the_type():
    w = Workflow(resources=[Scaler])
    with pytest.raises(TypeError, match="no setting 'speed'"):
        w.define("s", Scaler, factor=1.0, speed=2)
    with pytest.raises(TypeError, match="needs 'factor'"):
        w.define("s", Scaler)
    with pytest.raises(TypeError, match="literal or env"):
        w.define("s", Scaler, factor=object())


def test_changing_a_setting_makes_its_readers_stale_not_a_new_secret(monkeypatch):
    monkeypatch.setenv("SCALER_KEY", "k1")
    w = workflow(factor=10.0, api_key=env("SCALER_KEY"))
    w["q"].run()
    monkeypatch.setenv("SCALER_KEY", "k2")                                  # a secret's value: not in the key
    assert w["q"].state.step == "completed"
    w.define("s", Scaler, factor=3.0, api_key=env("SCALER_KEY"))
    assert w["q"].state.step == "stale"
    w["q"].run()
    assert w["q"].data.sheet["q"].tolist() == [3.0, 6.0]


def test_what_cant_be_built_is_refused_by_name(monkeypatch):
    monkeypatch.delenv("NOPE", raising=False)
    w = workflow(factor=1.0, api_key=env("NOPE"))
    st = w.kernel._state("q")
    assert st.state == "invalid" and "NOPE" in str(st.problems[0]) and "'s'" in str(st.problems[0])
    w2 = workflow(factor=1.0, api_key="bad")
    st2 = w2["q"].run()
    assert st2.step == "invalid" and "refused key" in str(st2.problems[0])
    assert w2.kernel.resource_state("s")[0] == "failed"
    assert w2["p"].run().step == "completed"                               # only its readers


def test_saved_by_name_never_the_secret_and_rebuilt(monkeypatch, tmp_path):
    monkeypatch.setenv("SCALER_KEY", "top-secret")
    w = workflow(factor=2.0, api_key=env("SCALER_KEY"))
    w["q"].run()
    w.kernel.save(tmp_path)
    saved = "".join(f.read_text(errors="ignore") for f in tmp_path.rglob("*.json"))
    assert "top-secret" not in saved and "SCALER_KEY" in saved
    loaded = Kernel.load(tmp_path, tools=[scale], resources=[Scaler])
    assert loaded._state("q").state == "completed"
    missing = Kernel.load(tmp_path, tools=[scale])                          # its type isn't given
    st = missing._state("q")
    assert st.state == "invalid" and "Scaler" in str(st.problems[0])


# ── 6b: ready-made resources (owner, 2026-12-01: D24, D25, D29) ─────────────
from simple_steps_core.lang import Loaded  # noqa: E402


def deployment(shared=False):
    return {"study": Loaded(Scaler, factor=10.0, api_key=env("SCALER_KEY"), locked=["factor"],
                            shared=shared)}


def reading_study(loaded):
    w = Workflow(tools=[scale], resources=[Scaler], loaded=loaded)
    w["p"] = pd.DataFrame({"n": [1.0]})
    w["q"] = scale[mod.map()](wf["p"], by=res["study"])
    return w


def test_a_ready_made_resource_is_used_without_defining_it(monkeypatch):
    monkeypatch.setenv("SCALER_KEY", "k")
    BUILT.clear()
    w = reading_study(deployment())
    w["q"].run()
    assert w["q"].data.sheet["q"].tolist() == [10.0] and len(BUILT) == 1
    other = Kernel(w)
    other._run("q")
    assert len(BUILT) == 2                                                   # per kernel, by default


def test_shared_is_built_once_for_every_kernel(monkeypatch):
    monkeypatch.setenv("SCALER_KEY", "k")
    BUILT.clear()
    loaded = deployment(shared=True)
    a, b = reading_study(loaded), reading_study(loaded)
    a["q"].run()
    b["q"].run()
    Kernel(a)._run("q")
    assert len(BUILT) == 1


def test_locked_settings_are_fixed_the_rest_may_be_set(monkeypatch):
    monkeypatch.setenv("SCALER_KEY", "k")
    w = reading_study(deployment())
    with pytest.raises(TypeError, match="'factor' is locked"):
        w.define("study", factor=99.0)
    with pytest.raises(TypeError, match="'api_key' is locked"):
        w.define("study", api_key="mine")                                    # a secret: always locked
    with pytest.raises(TypeError, match="ready-made.*Scaler"):
        w.define("study", Scaler, factor=1.0)


def test_unlocked_settings_set_by_a_workflow_are_saved_the_ready_made_never(monkeypatch, tmp_path):
    monkeypatch.setenv("SCALER_KEY", "k")

    @simple_step_resource
    class Pair:
        def __init__(self, factor: float, offset: float = 0.0) -> None:
            self.factor = factor + offset
    loaded = {"pair": Loaded(Pair, factor=1.0, locked=["factor"])}
    w = Workflow(tools=[scale], resources=[Pair], loaded=loaded)
    w["p"] = pd.DataFrame({"n": [1.0]})
    w["q"] = scale[mod.map()](wf["p"], by=res["pair"])
    w["q"].run()
    w.define("pair", offset=4.0)
    assert w["q"].state.step == "stale"
    w["q"].run()
    assert w["q"].data.sheet["q"].tolist() == [5.0]
    w.kernel.save(tmp_path)
    again = Kernel.load(tmp_path, tools=[scale], resources=[Pair], loaded=loaded)
    assert again._state("q").state == "completed"
    without = Kernel.load(tmp_path, tools=[scale], resources=[Pair])     # the deployment's missing
    assert without._state("q").state == "invalid" and "'pair'" in str(without._state("q").problems[0])


# ── piece 7: a resource's methods as tools (owner, 2026-12-01: D4; the app's M3) ──
@simple_step_resource
class Model:
    """A model with a temperature."""

    def __init__(self, temperature: float = 0.0) -> None:
        self.temperature = temperature

    @simple_step_tool
    def ask(self, prompt: str) -> str:
        """Answer a prompt."""
        return f"{prompt}@{self.temperature}"

    def secret_helper(self) -> str:                  # not marked: not a tool
        return "x"


def model_workflow():
    k = Kernel(tools=[], resources=[Model])
    w = k.workflow
    w["p"] = pd.DataFrame({"prompt": ["hi", "yo"]})
    w.define("llm", Model, temperature=0.5)
    return k, w


def test_a_marked_method_is_a_tool_on_its_resource():
    k, w = model_workflow()
    w["a"] = res["llm"].ask[mod.map()](wf["p"])
    assert w["a"].expression.text == ('res["llm"].ask[mod.calls.each_row(), mod.output.place("row")]'
                           '(prompt=wf["p"])')
    assert w["a"].run().step == "completed"
    assert w["a"].data.sheet["a"].tolist() == ["hi@0.5", "yo@0.5"]
    assert Model(2.0).ask("plain") == "plain@2.0"                    # the class works as before


def test_its_text_reads_back_and_its_resource_counts_for_staleness():
    k, w = model_workflow()
    w["a"] = 'res["llm"].ask[mod.map()](wf["p"])'
    w["a"].run()
    w.define("llm", Model, temperature=0.9)
    assert w["a"].state.step == "stale"
    w["a"].run()
    assert w["a"].data.sheet["a"].tolist() == ["hi@0.9", "yo@0.9"]


def test_what_isnt_a_tool_on_it_is_refused_naming_its_tools():
    k, w = model_workflow()
    with pytest.raises(ValueError, match="secret_helper.*isn't a tool.*ask"):
        w["a"] = res["llm"].secret_helper[mod.map()](wf["p"])
    with pytest.raises(ValueError, match="no resource 'nope'"):
        w["b"] = res["nope"].ask[mod.map()](wf["p"])


def test_a_resource_s_tool_step_is_saved_and_loaded(tmp_path):
    k, w = model_workflow()
    w["a"] = res["llm"].ask[mod.map()](wf["p"])
    w["a"].run()
    k.save(tmp_path)
    back = Kernel.load(tmp_path, resources=[Model])
    assert back._text("a") == k._text("a") and back._state("a").state == "completed"
    back.workflow["b"] = 'res["llm"].ask[mod.map()](wf["p"])'
    assert back.workflow["b"].run().step == "completed"
