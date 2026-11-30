"""The combines on the new core, against joins.md (JN1–JN22), and how two
tables' rows relate (foundation 2)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from simple_steps_core.canonical import Literal, Pick, Tool, core, mod
from simple_steps_core.canonical.combines import relate
from simple_steps_core.canonical.kernel import Kernel
from simple_steps_core.canonical.workflow import Workflow
from simple_steps_core.canonical.run import run
from simple_steps_core.canonical.table import CellId, Table

sys.path.insert(0, str(Path(__file__).parent))
from test_text import EXAMPLES_N  # noqa: E402

A = Table.of(pd.DataFrame({"id": [1, 2, 3], "x": ["p", "q", "r"]}), id="A")
B = Table.of(pd.DataFrame({"id": [2, 3, 4], "x": ["Q", "R", "T"], "y": [20, 30, 40]}), id="B")
IN = {"a": A, "b": B}


def ran(e, inputs=IN):
    r = run(e, inputs, "s")
    assert r.output is not None, r.problems
    assert not r.problems, r.problems
    return r


def frame(r):
    return r.output.frame().to_dict("list")


def refused(e, condition, inputs=IN):
    r = run(e, inputs, "s")
    assert r.output is None and r.problems[0].condition == condition, r.problems


def join(**s):
    return core.join[mod.calls.once()](left=Pick("a"), right=Pick("b"), **s)


# ── join ────────────────────────────────────────────────────────────────────
def test_jn8_jn12_each_how_the_unmatched_side_absent_shared_names_suffixed():
    assert frame(ran(join(on="id"))) == {"id": [2, 3], "x_left": ["q", "r"], "x_right": ["Q", "R"],
                                         "y": [20, 30]}
    assert frame(ran(join(on="id", how="left")))["y"] == [None, 20, 30]
    assert frame(ran(join(on="id", how="right"))) == {"id": [2, 3, 4], "x_left": ["q", "r", None],
                                                      "x_right": ["Q", "R", "T"], "y": [20, 30, 40]}
    r = ran(join(on="id", how="outer"))
    assert frame(r)["id"] == [1, 2, 3, 4] and frame(r)["x_right"] == [None, "Q", "R", "T"]


def test_jn15_each_row_names_its_row_on_each_side():
    o = ran(join(on="id")).output
    assert o.came_from(o.cell(0, "x_left")) == (CellId("A", 1, 1),)
    assert o.came_from(o.cell(0, "y")) == (CellId("B", 0, 2),)
    assert o.came_from(o.cell(0, "id")) == (CellId("A", 1, 0), CellId("B", 0, 0))


def test_a_self_join_is_two_sides():
    t = Table.of(pd.DataFrame({"id": [1, 2], "boss": [2, None]}), id="T")
    e = core.join[mod.calls.once()](left=Pick("t"), right=Pick("t", columns=("id",)), on="id")
    o = ran(e, {"t": t}).output
    assert o.came_from(o.cell(0, "id")) == (CellId("T", 0, 0),)          # one cell, read twice


def test_jn9_repeated_keys_refused_unless_the_relationship_is_written():
    b2 = Table.of(pd.DataFrame({"id": [2, 2], "z": [0, 1]}), id="B")
    refused(join(on="id"), "JN9", {"a": A, "b": b2})
    assert frame(ran(join(on="id", expect="one_to_many"), {"a": A, "b": b2}))["z"] == [0, 1]


def test_jn10_a_missing_key_matches_nothing_and_it_is_said():
    a = Table.of(pd.DataFrame({"id": [None, 2.0], "x": ["n", "q"]}), id="A")
    b = Table.of(pd.DataFrame({"id": [None, 2.0], "y": [0, 1]}), id="B")
    r = ran(join(on="id", how="left"), {"a": a, "b": b})
    assert frame(r)["y"] == [None, 1] and any(w.startswith("JN10") for w in r.warnings)


def test_a_number_key_matches_a_number_of_the_same_value():
    a = Table.of(pd.DataFrame({"id": [2.0, None], "x": ["q", "n"]}), id="A")
    assert frame(ran(join(on="id"), {"a": a, "b": B}))["y"] == [20]


def test_the_joins_expression_conditions():
    refused(join(), "JN7")
    s = Table.of(pd.DataFrame({"id": ["2"], "w": [1]}), id="B")
    refused(join(on="id"), "JN11", {"a": A, "b": s})
    lists = Table.of(pd.DataFrame({"id": [[1]], "w": [1]}), id="B")
    refused(join(on="id"), "JN14", {"a": A, "b": lists})
    refused(join(on="nope"), "C2")
    refused(join(on="id", how="sideways"), "RF8")
    refused(core.join[mod.calls.each_row()](left=Pick("a"), right=Pick("b"), on="id"), "TK26")


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(st.lists(st.tuples(st.integers(0, 4), st.integers(0, 9)), max_size=6),
       st.lists(st.tuples(st.integers(0, 4), st.integers(0, 9)), max_size=6),
       st.sampled_from(["inner", "left", "right", "outer"]))
def test_join_gives_the_rows_pandas_merge_gives(left, right, how):
    a = pd.DataFrame(left, columns=["k", "u"]).astype({"k": "int64", "u": "int64"})
    b = pd.DataFrame(right, columns=["k", "v"]).astype({"k": "int64", "v": "int64"})
    r = ran(join(on="k", how=how, expect="many_to_many"),
            {"a": Table.of(a, id="A"), "b": Table.of(b, id="B")})
    mine = sorted(tuple(None if pd.isna(x) else x for x in row)
                  for row in r.output.frame()[["k", "u", "v"]].itertuples(index=False))
    theirs = sorted(tuple(None if pd.isna(x) else x for x in row)
                    for row in a.merge(b, on="k", how=how)[["k", "u", "v"]].itertuples(index=False))
    assert mine == theirs


# ── append, cross, align ────────────────────────────────────────────────────
def test_jn1_to_jn4_append():
    r = ran(core.append[mod.calls.once()](tables=Literal([Pick("a"), Pick("b")])))
    assert frame(r)["x"] == ["p", "q", "r", "Q", "R", "T"] and frame(r)["y"] == [None] * 3 + [20, 30, 40]
    o = r.output
    assert o.came_from(o.cell(4, "x")) == (CellId("B", 1, 1),)
    shared = ran(core.append[mod.calls.once()](tables=Literal([Pick("a"), Pick("b")]), columns="shared"))
    assert list(shared.output.names) == ["id", "x"]
    s = Table.of(pd.DataFrame({"id": ["9"], "x": ["s"]}), id="S")
    mixed = run(core.append[mod.calls.once()](tables=Literal([Pick("a"), Pick("s")])), {"a": A, "s": s}, "s")
    assert any(w.startswith("JN4") for w in mixed.warnings)


def test_jn16_cross_every_pair():
    r = ran(core.cross[mod.calls.once()](left=Pick("a", columns="x"), right=Pick("b", columns="x")))
    assert len(r.output) == 9 and frame(r)["x_left"][:3] == ["p", "p", "p"]


def test_jn5_align_by_how_core_recorded_the_rows_never_by_position():
    def plus(id: int) -> int:
        return id + 100
    made = run(Tool.of(plus)[mod.calls.each_row()](id=Pick("a", columns="id")), {"a": A}, "s").output
    r = ran(core.align[mod.calls.once()](left=Pick("a"), right=Pick("m")), {"a": A, "m": made})
    assert frame(r) == {"id": [1, 2, 3], "x": ["p", "q", "r"], "s": [101, 102, 103]}
    refused(core.align[mod.calls.once()](left=Pick("a"), right=Pick("b")), "JN6")
    c = Table.of(pd.DataFrame({"z": [1, 2, 3]}), id="C")
    refused(core.align[mod.calls.once()](left=Pick("a"), right=Pick("c")), "JN5", {"a": A, "c": c})
    assert frame(ran(core.align[mod.calls.once()](left=Pick("a"), right=Pick("c"), match_ids=True),
                     {"a": A, "c": c}))["z"] == [1, 2, 3]


def test_relate_answers_how_two_tables_rows_go_together():
    taken = run(core.take[mod.calls.once()](table=Pick("a"), sort=["x"], descending=True), {"a": A}, "s").output
    assert relate(A, A) == {0: 0, 1: 1, 2: 2}
    m = relate(A, taken)                                  # taken was made from A, row by row
    assert len(m) == 3 and all(taken.lineage.rows[t] == a for a, t in m.items())
    assert relate(A, B) is None


# ── lookup ──────────────────────────────────────────────────────────────────
def price(sku: str, unit: float) -> float:
    return unit * 2


def total(sku: str, units: list[float]) -> float:
    return float(sum(v for v in units if v is not None))


ORDERS = Table.of(pd.DataFrame({"sku": ["a", "b", "z"]}), id="O")
PRICES = Table.of(pd.DataFrame({"code": ["a", "b", "b"], "price": [1.0, 2.0, 3.0]}), id="P")


def lookup(tool, param):
    return Tool.of(tool)[mod.input.lookup(param, on={"sku": "code"}), mod.calls.each_row()](
        sku=Pick("orders", columns="sku"), **{param: Pick("prices", columns="price")})


def test_jn18_to_jn20_a_value_per_row_from_another_step():
    r = run(lookup(price, "unit"), {"orders": ORDERS, "prices": PRICES}, "s")
    o = r.output
    assert o.frame()["s"].tolist()[0] == 2.0
    assert "matches 2 rows" in o.state(o.cell(1, "s")).reason                 # JN20
    assert "matches no row" in o.state(o.cell(2, "s")).reason                 # JN19
    assert o.came_from(o.cell(0, "s")) == (CellId("O", 0, 0), CellId("P", 0, 1))
    r = run(lookup(total, "units"), {"orders": ORDERS, "prices": PRICES}, "s")
    assert r.output.frame()["s"].tolist() == [1.0, 5.0, 0.0]                    # nested (JN20)


def test_a_lookups_expression_conditions():
    e = Tool.of(price)[mod.input.lookup("unit", on={"sku": "nope"}), mod.calls.each_row()](
        sku=Pick("orders", columns="sku"), unit=Pick("prices", columns="price"))
    assert run(e, {"orders": ORDERS, "prices": PRICES}, "s").problems[0].condition == "C2"
    nums = Table.of(pd.DataFrame({"code": [1], "price": [1.0]}), id="P")
    assert run(lookup(price, "unit"), {"orders": ORDERS, "prices": nums}, "s").problems[0].condition == "JN11"


def test_combines_in_a_kernel_follow_their_inputs():
    k = Kernel(Workflow())
    k.workflow["a"], k.workflow["b"] = A.frame(), B.frame()
    k.workflow["s"] = 'core.append[mod.calls.once()](tables=[wf["a"], wf["b"]])'
    k.workflow.edit("a", lambda t: t.rename_column("x", "label"))
    assert k.text("s") == 'core.append[mod.calls.once()](tables=[wf["a"], wf["b"]])'
    assert k.run("s").state == "completed" and "label" in k.table("s").names


# ── the property: every combine is its plan ─────────────────────────────────
@st.composite
def combine_cases(draw):
    def table(tid):
        n = draw(st.integers(0, 4))
        return Table.of(pd.DataFrame({"k": [draw(st.one_of(st.integers(0, 3), st.none())) for _ in range(n)],
                                      tid.lower(): [draw(st.text("ab", max_size=2)) for _ in range(n)]}), id=tid)
    a, b = table("A"), table("B")
    kind = draw(st.sampled_from(["append", "cross", "join", "align"]))
    if kind == "append":
        e = core.append[mod.calls.once()](tables=Literal([Pick("a"), Pick("b")]),
                                          columns=draw(st.sampled_from(["all", "shared"])))
    elif kind == "cross":
        e = core.cross[mod.calls.once()](left=Pick("a"), right=Pick("b"))
    elif kind == "join":
        e = join(on="k", how=draw(st.sampled_from(["inner", "left", "right", "outer"])),
                 expect="many_to_many")
    else:
        e = core.align[mod.calls.once()](left=Pick("a"), right=Pick("b", columns=("b",)), match_ids=True)
    return e, {"a": a, "b": b}


@settings(max_examples=EXAMPLES_N, deadline=None)
@given(combine_cases())
def test_every_combine_conforms_to_its_plan_its_lineage_real(case):
    e, inputs = case
    r = run(e, inputs, "s")
    assert r.output is not None and not r.problems, r.problems
    o = r.output
    for row in range(len(o)):
        for name in o.names:
            for src in o.came_from(o.cell(row, name)):
                t = inputs["a"] if src.table == "A" else inputs["b"]
                assert t.row_number(src.row) is not None and t.name_of(src.column) is not None


def test_zip_follows_lineage_through_another_zip():
    # found porting the app's all-orchestrations (2026-12-01): ns comes from readings;
    # scores_only from scored, a zip of readings and score: the same rows, as core recorded
    import pandas as pd
    from simple_steps_core.canonical.kernel import Kernel
    from simple_steps_core.canonical.workflow import Workflow

    def scale(n: int) -> int:
        return n * 10
    k = Kernel(Workflow(tools=[scale]))
    k.workflow["readings"] = pd.DataFrame({"city": ["SF", "NYC"], "n": [1, 2]})
    k.workflow["score"] = 'scale[mod.map()](wf["readings"])'
    k.workflow["scored"] = 'zip_(wf["readings"], wf["score"])'
    k.workflow["ns"] = 'mod.select(columns=["n"])(wf["readings"])'
    k.workflow["scores_only"] = 'mod.select(columns=["score"])(wf["scored"])'
    k.workflow["zipped"] = 'zip_(wf["ns"], wf["scores_only"])'
    k.run("zipped")
    assert k.table("zipped").frame().values.tolist() == [[1, 10], [2, 20]]
    k.workflow["apart"] = pd.DataFrame({"x": [5, 6]})                 # no common origin: still refused
    k.workflow["no"] = 'zip_(wf["ns"], wf["apart"])'
    assert [p.condition for p in k.run("no").problems] == ["JN5"]
