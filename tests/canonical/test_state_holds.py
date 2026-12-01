"""The state never lies (cleanup.md): what a step says it is stays true
until something it depends on changes."""

from __future__ import annotations

import pandas as pd

from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.lang import join, wf


def joined() -> Kernel:
    k = Kernel()
    k.workflow["p"] = pd.DataFrame({"w": [1.0, 2.0, 3.0], "city": ["a", "b", "a"]})
    k.workflow["q"] = pd.DataFrame({"city": ["a", "b"], "pop": [1, 2]})
    k.workflow["j"] = join(wf["p"], wf["q"], on="city")      # 'a' twice on the left: JN9 when run
    return k


def test_x9_a_refusal_found_by_running_is_kept():
    k = joined()
    assert k._state("j").state == "staged"
    assert k._run("j").state == "invalid"
    st = k._state("j")
    assert st.state == "invalid" and [p.condition for p in st.problems] == ["JN9"]
    assert k._run("j").state == "invalid"                       # asked again: the same, not run again


def test_x9_and_it_lifts_when_what_it_depends_on_changes():
    k = joined()
    k._run("j")
    k.workflow["p"] = pd.DataFrame({"w": [1.0, 2.0], "city": ["a", "b"]})
    assert k._state("j").state == "staged"
    assert k._run("j").state == "completed"


def test_x9_and_when_the_step_changes():
    k = joined()
    k._run("j")
    k.workflow["j"] = join(wf["p"], wf["q"], on="city", expect="many_to_one")
    assert k._run("j").state == "completed"


def failing() -> Kernel:
    from simple_steps_core.lang import mod, simple_step_tool

    @simple_step_tool
    def boom(temp: float) -> float:
        raise ValueError("nope")

    @simple_step_tool
    def label(f: float) -> str:
        return "hot" if f > 80 else "cold"

    k = Kernel(tools=[boom, label])
    k.workflow["p"] = pd.DataFrame({"temp": [10.0, 30.0]})
    k.workflow["f"] = boom[mod.map()](wf["p"]["temp"])
    k.workflow["l"] = label[mod.map()](f=wf["f"]["f"])
    k._run("l")
    return k


def test_x17_a_blocked_cell_names_its_input_as_a_step_does():
    k = failing()
    reasons = {s.reason for s in k._table("l").states.values()}
    assert reasons == {"input 'f' failed (f)"}


def frames() -> Kernel:
    from simple_steps_core.lang import simple_step_tool

    @simple_step_tool
    def frame_of(temp: float) -> pd.DataFrame:
        return pd.DataFrame({"v": [temp, temp]})

    @simple_step_tool
    def whole(df: pd.DataFrame) -> pd.DataFrame:
        return df.assign(z=1)

    k = Kernel(tools=[frame_of, whole])
    k.workflow["p"] = pd.DataFrame({"temp": [10.0, 30.0]})
    return k


def test_x18_a_dataframe_returned_per_row_is_one_cell():
    from simple_steps_core.lang import mod
    k = frames()
    k.workflow["t"] = 'frame_of[mod.calls.each_row(), mod.output.place("row")](temp=wf["p"]["temp"])'
    assert k._run("t").state == "completed"
    cells = k._table("t").frame()["t"].tolist()
    assert [c["v"].tolist() for c in cells] == [[10.0, 10.0], [30.0, 30.0]]


def test_x18_a_dataframe_from_one_call_with_no_unnest_is_one_cell():
    k = frames()
    k.workflow["t"] = 'whole[mod.input.nest("df", over="all", form="table"), mod.calls.once()](df=wf["p"])'
    assert k._run("t").state == "completed"
    (cell,) = k._table("t").frame()["t"].tolist()
    assert list(cell.columns) == ["temp", "z"]


def test_x18_unnesting_dataframes_into_rows_never_crashes():
    k = frames()
    k.workflow["t"] = 'frame_of[mod.calls.each_row(), mod.output.unnest(into="rows")](temp=wf["p"]["temp"])'
    assert k._run("t").state in ("completed", "failed", "invalid")


def test_x19_a_groups_value_on_its_rows_has_the_inputs_rows():
    from simple_steps_core.lang import mod, simple_step_tool

    @simple_step_tool
    def total(xs: list[float]) -> float:
        return sum(xs)

    @simple_step_tool
    def share(x: float, of: float) -> float:
        return x / of

    k = Kernel(tools=[total, share])
    k.workflow["p"] = pd.DataFrame({"x": [1.0, 2.0, 3.0], "k": ["a", "b", "a"]})
    k.workflow["g"] = total[mod.input.nest("xs", over="group"), mod.calls.each_group(by=wf["p"]["k"]),
                            mod.output.place("group_rows")](xs=wf["p"]["x"])
    assert k.workflow._planned("g").schema.rows_of == "p"
    k.workflow["s"] = share[mod.map()](x=wf["p"]["x"], of=wf["g"]["g"])      # row by row, p beside g
    assert not k.workflow["s"].state.problems
    assert k._run("s").state == "completed"
    assert k._table("s").frame()["s"].tolist() == [0.25, 1.0, 0.75]
