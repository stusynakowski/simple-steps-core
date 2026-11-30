"""The surface: each shorthand opens into exactly one canonical form, and
runs as today's engine runs it (roadmap phase 4)."""

from __future__ import annotations

import pandas as pd
import pytest

import simple_steps_core as old
from simple_steps_core.canonical import Pick, Tool, mod, to_text
from simple_steps_core.canonical.run import run
from simple_steps_core.canonical.surface import open_
from simple_steps_core.canonical.table import Table
from simple_steps_core.canonical.types import schema_of


def to_f(temp_c: float, offset: float = 0.0) -> float:
    return temp_c * 9 / 5 + 32 + offset


def hot(temp: float) -> bool:
    return temp > 30


def parts(name: str) -> list[str]:
    return name.split("-")


def add_up(xs: list[float]) -> float:
    return float(sum(xs))


P = pd.DataFrame({"ward": ["a", "b", "a"], "temp_c": [10.0, 40.0, 30.0], "temp": [10.0, 40.0, 30.0],
                  "name": ["x-y", "z", "w"], "xs": [1.0, 2.0, 3.0]})
TABLE = Table.of(P, id="P")
SCHEMAS = {"p": schema_of(P)}


def opened(written, schemas=None):
    o = open_(written, schemas or SCHEMAS, "s")
    assert o.expression is not None, o.problems
    return o


def canonical(written) -> str:
    return to_text(opened(written).expression)


def ran(written, table=None):
    table = table or TABLE
    r = run(opened(written, {"p": schema_of(table.frame())}).expression, {"p": table}, "s")
    assert r.output is not None and not r.problems, r.problems
    return r.output.frame()


def today(tool, verb, *args, frame=None, **kw):
    k = old.Kernel(old.Catalog(tools=[old.tool(tool)]))
    k.workflow["p"] = P if frame is None else frame
    k.workflow["s"] = old.tool(tool)[verb](*args, **kw)
    k.run("s")
    return k.step("s").output.data


F, HOT, PARTS, TOTAL = Tool.of(to_f), Tool.of(hot), Tool.of(parts), Tool.of(add_up)


# ── each opens into one canonical form ─────────────────────────────────────
def test_map_opens_into_each_row_on_its_row_binding_by_name():
    o = opened(F[mod.map()](Pick("p"), offset=1.0))
    assert to_text(o.expression) == ('to_f[mod.calls.each_row(), mod.output.place("row")]'
                                     '(temp_c=wf["p"]["temp_c"], offset=1.0)')
    assert any("temp_c ← " in s and "by name" in s for s in o.said)


def test_one_column_by_position_goes_to_the_first_parameter():
    assert canonical(F[mod.map()](Pick("p", columns="temp"))) == \
        'to_f[mod.calls.each_row(), mod.output.place("row")](temp_c=wf["p"]["temp"])'


def test_filter_expand_collapse():
    assert canonical(HOT[mod.filter()](Pick("p"))) == \
        'hot[mod.calls.each_row(), mod.output.keep_if()](temp=wf["p"]["temp"])'
    assert canonical(PARTS[mod.expand()](Pick("p"))) == \
        ('parts[mod.calls.each_row(), mod.output.unnest(into="rows"), mod.output.keep_input()]'
         '(name=wf["p"]["name"])')
    assert canonical(TOTAL[mod.collapse(by="ward")](Pick("p"))) == \
        ('add_up[mod.input.nest("xs", over="group"), mod.calls.each_group(by=wf["p"]["ward"]), '
         'mod.output.place("new_row")](xs=wf["p"]["xs"])')


def test_r5_r6_r8_refusals_name_the_fix():
    def g(missing: float) -> float:
        return missing
    o = open_(Tool.of(g)[mod.map()](Pick("p")), SCHEMAS, "s")
    assert o.problems[0].condition == "R5" and 'missing=wf["p"]' in o.problems[0].fix

    def h(temp: float, ward: str = "x") -> float:
        return temp
    o = open_(Tool.of(h)[mod.map()](Pick("p")), SCHEMAS, "s")
    assert o.problems[0].condition == "R6" and "ward" in str(o.problems[0])
    o = open_(F[mod.map()](Pick("p", columns="temp"), temp_c=1.0), SCHEMAS, "s")
    assert o.problems[0].condition == "R8"


# ── each runs as today's engine runs it ─────────────────────────────────────
def test_map_runs_as_today():
    mine = ran(F[mod.map()](Pick("p"), offset=1.0))
    theirs = today(to_f, old.mod.map(), old.wf["p"], offset=1.0)
    assert mine["s"].tolist() == theirs["s"].tolist()


def test_filter_expand_collapse_run_as_today():
    assert ran(HOT[mod.filter()](Pick("p")))["temp"].tolist() == \
        today(hot, old.mod.filter(), old.wf["p"])["temp"].tolist()
    assert ran(PARTS[mod.expand()](Pick("p")))["s"].tolist() == \
        today(parts, old.mod.expand(), old.wf["p"])["s"].tolist()
    mine = ran(TOTAL[mod.collapse(by="ward")](Pick("p")))
    theirs = today(add_up, old.mod.collapse(by="ward"), old.wf["p"])
    assert mine["s"].tolist() == theirs["s"].tolist() and mine["ward"].tolist() == theirs["ward"].tolist()


# ── the property: every shorthand runs as today's engine runs it ───────────
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

from hypothesis import HealthCheck, given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402


@settings(max_examples=max(EXAMPLES_N // 4, 25), deadline=None, suppress_health_check=list(HealthCheck))
@given(st.lists(st.tuples(st.sampled_from("ab"), st.floats(-50, 50), st.sampled_from(["x-y", "z", "p-q-r"])),
                min_size=1, max_size=6),
       st.sampled_from(["map", "filter", "expand", "collapse"]))
def test_each_shorthand_runs_as_todays_engine(data, verb):
    frame = pd.DataFrame(data, columns=["ward", "temp_c", "name"])
    frame["temp"], frame["xs"] = frame["temp_c"], frame["temp_c"]
    tool, w, t_old = {"map": (to_f, F[mod.map()](Pick("p")), old.mod.map()),
                      "filter": (hot, HOT[mod.filter()](Pick("p")), old.mod.filter()),
                      "expand": (parts, PARTS[mod.expand()](Pick("p")), old.mod.expand()),
                      "collapse": (add_up, TOTAL[mod.collapse(by="ward")](Pick("p")),
                                   old.mod.collapse(by="ward"))}[verb]
    mine, theirs = ran(w, Table.of(frame, id="P")), today(tool, t_old, old.wf["p"], frame=frame)
    column = "temp" if verb == "filter" else "s"
    assert mine[column].tolist() == theirs[column].tolist()
