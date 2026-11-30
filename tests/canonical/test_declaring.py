"""@simple_step_tool, core's own (owner, 2026-12-01: D1, D4, D5; the app's M2):
a function as a tool, described in full from its types and docstring; a
plain call runs the function, a step always has brackets; ui= and panel=
carried as placeholders (not yet checked), never hashed."""

from __future__ import annotations

import enum
import inspect
from typing import Annotated, Literal

import pytest

from simple_steps_core.lang import TextError, mod, read, simple_step_tool, wf


class Ge:                               # annotated-types' convention (ge, le, gt, lt), read by
    def __init__(self, ge):             # its attributes: core depends on no library for it
        self.ge = ge


class Le:
    def __init__(self, le):
        self.le = le


def tune(ui, ctx):                      # a panel: carried, not run (a placeholder)
    pass


class Scheme(enum.Enum):
    THIRDS = "thirds"
    HALVES = "halves"


@simple_step_tool(ui={"category": "Units", "args": {"temp": {"widget": "slider"}}}, panel=tune)
def to_f(temp: Annotated[float, Ge(-273.15), Le(1000)], scheme: Literal["c", "k"] = "c") -> float:
    """Degrees to Fahrenheit.

    Celsius in, Fahrenheit out.

    Args:
        temp: the temperature, in degrees.
        scheme: which scale the input is in.
    """
    return temp * 9 / 5 + 32


@simple_step_tool
def bucket(score: float, scheme: Scheme = Scheme.THIRDS) -> str:
    """Bucket a score.

    Parameters
    ----------
    score : float
        From 0 to 100.
    """
    return "x"


@simple_step_tool(name="shout")
def loud(text: str) -> str:
    """Upper-case it.

    :param text: what to shout.
    """
    return text.upper()


def test_a_tool_reads_and_runs_like_its_function():
    assert to_f(100.0) == 212.0                                    # D1: a plain call runs it
    assert to_f.__name__ == "to_f" and to_f.__doc__.startswith("Degrees to Fahrenheit.")
    assert list(inspect.signature(to_f).parameters) == ["temp", "scheme"]
    assert loud.name == "shout" and loud("hi") == "HI"


def test_its_description_is_everything_needed_to_run_it():
    assert to_f.summary == "Degrees to Fahrenheit." and "Celsius in" in to_f.doc
    t, s = to_f.parameter("temp"), to_f.parameter("scheme")
    assert t.doc == "the temperature, in degrees." and (t.minimum, t.maximum) == (-273.15, 1000)
    assert s.doc == "which scale the input is in." and s.choices == ("c", "k")
    assert bucket.parameter("score").doc == "From 0 to 100."                 # NumPy style
    assert bucket.parameter("scheme").choices == (Scheme.THIRDS, Scheme.HALVES)
    assert loud.parameter("text").doc == "what to shout."                    # reST style


def test_ui_and_panel_are_carried_not_checked_never_hashed():
    from simple_steps_core.canonical.kernel import tool_code
    assert to_f.extras["simple_steps.ui"]["args"]["temp"]["widget"] == "slider"
    assert to_f.panel is tune

    @simple_step_tool(ui={"category": "Other"})
    def to_f2(temp: float) -> float:
        return temp
    plain = simple_step_tool(to_f2.fn)
    assert tool_code(to_f2) == tool_code(plain)                               # the decorator isn't code


def test_extras_live_under_a_namespace_and_hold_literals():
    with pytest.raises(TypeError, match="namespace"):
        simple_step_tool(extras={"label": "x"})(lambda x: x)
    with pytest.raises(TypeError, match="literal"):
        simple_step_tool(extras={"simple_steps.ui": {"f": print}})(lambda x: x)


def test_a_step_has_brackets():
    assert read('to_f[mod.map()](wf["p"])', [to_f]) is not None
    with pytest.raises(TextError, match=r"to_f\[mod\.map\(\)\]"):
        read('to_f(wf["p"])', [to_f])
    with pytest.raises(TypeError, match=r"core\.take\[mod\.calls\.once\(\)\]"):
        from simple_steps_core.lang import core
        core.take(table=wf["p"])


# ── 5b: running an expression on values (owner, 2026-12-01: D23, D27) ──────
import pandas as pd  # noqa: E402

from simple_steps_core.lang import load_table  # noqa: E402


@simple_step_tool
def double(n: int) -> int:
    return 2 * n


@simple_step_tool
def numbers(count: int = 3) -> pd.DataFrame:
    return pd.DataFrame({"n": list(range(count))})


@simple_step_tool(run_at_declaration=True)
def constant(value: float) -> pd.DataFrame:
    """A literal definition: cheap, so it runs when declared."""
    return pd.DataFrame({"value": [value]})


def test_an_expression_is_a_declaration_until_run():
    e = double[mod.map()](pd.DataFrame({"n": [1, 2]}))
    assert not isinstance(e, pd.DataFrame)                          # never runs on its own (D27)
    assert e.run()["double"].tolist() == [2, 4]                     # a DataFrame is a table (D23)
    assert numbers[mod.source()](count=2).run()["n"].tolist() == [0, 1]


def test_map_is_for_the_grid_not_the_elements_in_a_cell():
    with pytest.raises(ValueError, match="RP2.*no rows.*make a table"):
        double[mod.map()](n=[1, 2]).run()


def test_an_expression_reading_the_workflow_runs_only_in_a_kernel():
    with pytest.raises(TypeError, match=r"reads the workflow.*k\[\"…\"\] = …"):
        double[mod.map()](wf["p"]).run()


def test_a_tool_marked_runs_at_declaration_with_values_only():
    out = constant[mod.source()](value=2.5)
    assert isinstance(out, pd.DataFrame) and out["value"].tolist() == [2.5]
    assert not isinstance(constant[mod.map()](value=wf["p"]["v"]), pd.DataFrame)


def test_assigned_to_a_kernel_it_is_a_recipe_as_in_the_ui(tmp_path):
    from simple_steps_core.engine import Kernel, Workflow
    by_python, by_text = Kernel(Workflow(tools=[numbers])), Kernel(Workflow(tools=[numbers]))
    by_python.workflow["p"] = numbers[mod.source()](count=2)
    by_text.workflow["p"] = "numbers[mod.source()](count=2)"
    assert by_python.text("p") == by_text.text("p") and by_python.text("p").startswith("numbers[")
    f = tmp_path / "x.csv"
    pd.DataFrame({"a": [1]}).to_csv(f, index=False)
    k = Kernel(Workflow())
    k.workflow["f"] = load_table(str(f))
    assert k.text("f").startswith("core.load_table[") and str(f) in k.text("f")
    assert load_table(str(f)).run()["a"].tolist() == [1]


def test_text_of_a_tool_that_runs_at_declaration_is_what_python_gives():
    from simple_steps_core.engine import Kernel, Workflow
    by_python, by_text = Kernel(Workflow(tools=[constant])), Kernel(Workflow(tools=[constant]))
    by_python.workflow["c"] = constant[mod.source()](value=2.5)
    by_text.workflow["c"] = "constant[mod.source()](value=2.5)"
    assert by_python.text("c") == by_text.text("c") and "load_table" in by_text.text("c")
    assert read("constant[mod.source()](value=2.5)", [constant]) is not None   # reading never runs
