"""Phase 4's "done when" (roadmap): every shorthand round-trips. Each
decided spelling, written with generated arguments, opens into exactly one
canonical expression or is refused naming a known condition, never a
crash; an opened one meets the expression conditions, and its canonical
text reads back as the same expression."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical import Pick, Tool, check, from_text, mod, to_text
from simple_steps_core.canonical.surface import (Computed, Packed, copy, cross, join, load_table, open_,
                                                 stack, zip_)
from simple_steps_core.canonical.types import schema_of

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402


def to_f(temp: float, offset: float = 0.0) -> float:
    return temp + offset


def hot(temp: float) -> bool:
    return temp > 1


def parts(name: str) -> list[str]:
    return name.split("-")


def add_up(xs: list[float]) -> float:
    return float(sum(xs))


def whole(table: pd.DataFrame) -> pd.DataFrame:
    return table


def make() -> pd.DataFrame:
    return pd.DataFrame({"a": [1]})


def scale(temp: float, s: float) -> float:
    return temp / s


TOOLS = [Tool.of(f) for f in (to_f, hot, parts, add_up, whole, make, scale)]
CATALOG = {t.name: t for t in TOOLS}
P = pd.DataFrame({"ward": ["a", "b"], "temp": [1.0, 2.0], "name": ["x-y", "z"], "xs": [1.0, 2.0],
                  "info": [{"k": 1}, {"k": 2}]})
Q = pd.DataFrame({"ward": ["a", "c"], "beds": [3, 4]})
SCHEMAS = {"p": schema_of(P), "q": schema_of(Q)}
KNOWN = {"R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R10", "SH1", "SH2", "SH3", "TK23", "RP0",
         "RP1", "RP2", "RF2", "RF3", "C2"}

col = st.sampled_from(["temp", "name", "xs", "ward"])
method = st.sampled_from(["sum", "mean", "min", "max", "count", "cumsum", "rank", "shift"])


@st.composite
def an_argument(draw):
    pick = Pick("p", columns=draw(col))
    kind = draw(st.sampled_from(["pick", "tolist", "method"]))
    by = draw(st.sampled_from([None, "ward"]))
    if kind == "tolist":
        return pick.tolist(by=by, window=draw(st.sampled_from([None, 2])))
    if kind == "method":
        return getattr(pick, draw(method))(by=by)
    return pick


@st.composite
def written(draw):
    kind = draw(st.sampled_from(["how", "wrap", "table", "combine", "method", "load", "auto"]))
    if kind == "auto":                              # owner, 2026-12-01: "yes"
        return draw(st.sampled_from(TOOLS))[mod.auto()](Pick("p"))
    if kind == "how":
        verb = draw(st.sampled_from(["map", "filter", "expand", "collapse", "assign", "pipe"]))
        tool = {"map": CATALOG["to_f"], "filter": CATALOG["hot"], "expand": CATALOG["parts"],
                "collapse": CATALOG["add_up"], "assign": CATALOG["to_f"], "pipe": CATALOG["whole"]}[verb]
        v = mod.collapse(by="ward") if verb == "collapse" else getattr(mod, verb)()
        if verb == "map" and draw(st.booleans()):
            return CATALOG["scale"][v](Pick("p", columns="temp"), s=draw(an_argument()))
        return tool[v](Pick("p"))
    if kind == "wrap":
        w = draw(st.sampled_from([mod.retry(times=2), mod.timeout(seconds=1), mod.try_except(default=0.0),
                                  mod.breaker(after=3), mod.expect(rows=2), mod.name("t"),
                                  mod.cast(temp="float")]))
        return CATALOG["to_f"][mod.map(), w](Pick("p"))
    if kind == "table":
        return draw(st.sampled_from([
            mod.select(columns=["temp"])(Pick("p")), mod.drop(columns=["name"])(Pick("p")),
            mod.slice(start=0, stop=1)(Pick("p")), mod.sort(by="temp", ascending=False)(Pick("p")),
            mod.distinct(columns=["ward"])(Pick("p")), mod.rename(columns={"temp": "t"})(Pick("p")),
            mod.widen()(Pick("p")), mod.pack(columns=["temp", "xs"], name="r")(Pick("p")),
            copy(Pick("p"), rows_in="q")]))
    if kind == "combine":
        return draw(st.sampled_from([join(Pick("p"), Pick("q"), on="ward"), stack(Pick("p"), Pick("q")),
                                     zip_(Pick("p"), Pick("q")), cross(Pick("p"), Pick("q"))]))
    if kind == "load":
        return load_table("x.csv")
    arg = draw(an_argument())
    return arg if isinstance(arg, Computed) else Pick("p", columns="temp").sum()


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(written())
def test_every_shorthand_round_trips(w):
    o = open_(w, SCHEMAS, "s")
    if o.expression is None:
        assert o.problems and all(p.condition in KNOWN for p in o.problems), [str(p) for p in o.problems]
        return
    for e in (o.expression, *(h for _, h in o.steps)):
        assert check(e) == (), [str(p) for p in check(e)]
        assert from_text(to_text(e), CATALOG) == e, to_text(e)
    assert all(isinstance(s, str) and s for s in o.said)
    assert not isinstance(w, Packed)
