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
    k.run("q")
    assert k.table("q").frame()["q"].tolist() == [10.0, 20.0]
    assert BUILT == [(10.0, "k1")] and k.resource_state("s") == ("ready", None)
    k.run("q")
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
    assert w["q"].state == "completed"
    w.define("s", Scaler, factor=3.0, api_key=env("SCALER_KEY"))
    assert w["q"].state == "stale"
    w["q"].run()
    assert w["q"].table["q"].tolist() == [3.0, 6.0]


def test_what_cant_be_built_is_refused_by_name(monkeypatch):
    monkeypatch.delenv("NOPE", raising=False)
    w = workflow(factor=1.0, api_key=env("NOPE"))
    st = w.kernel.state("q")
    assert st.state == "invalid" and "NOPE" in str(st.problems[0]) and "'s'" in str(st.problems[0])
    w2 = workflow(factor=1.0, api_key="bad")
    st2 = w2["q"].run()
    assert st2.state == "invalid" and "refused key" in str(st2.problems[0])
    assert w2.kernel.resource_state("s")[0] == "failed"
    assert w2["p"].run().state == "completed"                               # only its readers


def test_saved_by_name_never_the_secret_and_rebuilt(monkeypatch, tmp_path):
    monkeypatch.setenv("SCALER_KEY", "top-secret")
    w = workflow(factor=2.0, api_key=env("SCALER_KEY"))
    w["q"].run()
    w.kernel.save(tmp_path)
    saved = "".join(f.read_text(errors="ignore") for f in tmp_path.rglob("*.json"))
    assert "top-secret" not in saved and "SCALER_KEY" in saved
    loaded = Kernel.load(tmp_path, tools=[scale], resource_types=[Scaler])
    assert loaded.state("q").state == "completed"
    missing = Kernel.load(tmp_path, tools=[scale])                          # its type isn't given
    st = missing.state("q")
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
    assert w["q"].table["q"].tolist() == [10.0] and len(BUILT) == 1
    other = Kernel(w)
    other.run("q")
    assert len(BUILT) == 2                                                   # per kernel, by default


def test_shared_is_built_once_for_every_kernel(monkeypatch):
    monkeypatch.setenv("SCALER_KEY", "k")
    BUILT.clear()
    loaded = deployment(shared=True)
    a, b = reading_study(loaded), reading_study(loaded)
    a["q"].run()
    b["q"].run()
    Kernel(a).run("q")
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
    assert w["q"].state == "stale"
    w["q"].run()
    assert w["q"].table["q"].tolist() == [5.0]
    w.kernel.save(tmp_path)
    again = Kernel.load(tmp_path, tools=[scale], resource_types=[Pair], loaded=loaded)
    assert again.state("q").state == "completed"
    without = Kernel.load(tmp_path, tools=[scale], resource_types=[Pair])     # the deployment's missing
    assert without.state("q").state == "invalid" and "'pair'" in str(without.state("q").problems[0])
