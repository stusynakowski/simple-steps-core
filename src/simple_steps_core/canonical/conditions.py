"""The conditions an expression meets on its own, before any data is seen.

``check(expression)`` returns every :class:`Problem`, each naming its
condition, what is wrong, and the fix (conditions.md; canonical.md §2, §3.1;
grammar.md §6.4). An expression with no problems is **valid as written**;
conditions that need the data or the plan (R1–R6, R9–R12, R16, R17, R22,
R23) are checked where the plan is made, with the resolver.

Ids: R… are conditions.md's (decided 2026-11-23). RF… are **the form's own**,
following canonical.md's decided shape (proposed, 2026-11-29, listed in
conditions.md for the owner).

Pure functions of the expression: nothing is kept between calls.
"""

from __future__ import annotations

import typing
from dataclasses import dataclass
from typing import Any

from .cells import CELL_TOOLS
from .components import CORE_TOOLS, Expression, Group, Modifier, Pick, Tool, Window

PLACES = ("row", "new_row", "group_rows")
INTO = ("rows", "columns", "table")
FORMS = ("list", "dict", "table", "array")
LEVELS = ("call", "step")
#: Core's cell tools (grammar.md §6.1, T-u.cell): called like a user's tool.
#: The rest of core's tools work on whole tables (T-u.table), each given whole.
CORE_CELL_TOOLS = frozenset({*CELL_TOOLS, "load_table"})    # cells.py's, one list
CORE_TABLE_TOOLS = CORE_TOOLS - CORE_CELL_TOOLS

#: The levels each execution primitive has (grammar.md §6.4's table).
LEVELS_OF = {"time_limit": LEVELS, "progress": LEVELS, "on_failure": LEVELS,
             "cancel": ("step",), "pace": ("step",)}


@dataclass(frozen=True)
class Problem:
    """Why an expression can't run as written: its condition, what is wrong,
    and how to fix it."""

    condition: str
    message: str
    fix: str | None = None

    def __str__(self) -> str:
        return f"{self.condition}: {self.message}" + (f"; {self.fix}" if self.fix else "")


def check(expression: Expression) -> tuple[Problem, ...]:
    """Every problem with *expression* as written; empty when it is valid."""
    out: list[Problem] = []
    if expression.tool.core and expression.tool.name in CORE_TABLE_TOOLS:
        return ()                     # a table tool checks its own settings, with its tables
    calls = _calls(expression, out)
    _bindings(expression, out, calls)
    _input(expression, calls, out)
    _run(expression, calls, out)
    _output(expression, calls, out)
    return tuple(out)


# ── calls ───────────────────────────────────────────────────────────────────

def _calls(e: Expression, out: list) -> str | None:
    written = e.of_class("calls")
    if not written:
        out.append(Problem("RF1", "no call modifier: how many calls is never left out "
                                  "of the canonical form",
                           "write one: mod.calls.once(), each_row(), each_group(by=…), "
                           "each_combination(), each_column() or fold(initial=…)"))
        return None
    if len(written) > 1:
        out.append(Problem("RF1", "more than one call modifier: "
                                  + ", ".join(f"mod.calls.{m.word}()" for m in written),
                           "keep one"))
        return None
    call = written[0]
    from .components import Key
    by = call.arg("by")
    if call.word == "each_group" and isinstance(by, Key) and isinstance(by.of, Pick):
        by = by.of
    if call.word == "each_group" and not isinstance(by, Pick):
        out.append(Problem("RF2", "each_group needs its key, by= a pick of the column",
                           'mod.calls.each_group(by=wf["p"]["ward"])'))
    if call.word == "fold":                        # D73: checked as the shape it has
        if by is not None and not isinstance(by, Pick):
            out.append(Problem("RF2", "a fold's by= is a pick of the column",
                               'mod.calls.fold(initial=0, by=wf["p"]["ward"])'))
        params = list(e.tool.parameters) if _knows_signature(e.tool) else []
        if _knows_signature(e.tool) and (not params or params[0].name in {n for n, _ in e.bindings}):
            out.append(Problem("RF2", f"a fold gives its tool's first parameter the value so far; "
                                      f"{e.tool.name}'s first parameter is "
                                      f"{params[0].name + ', bound' if params else 'missing'}",
                               "a fold's tool is f(acc, …): acc first, never bound"))
        return "each_group" if by is not None else "once"
    return call.word


# ── bindings ────────────────────────────────────────────────────────────────

def _bindings(e: Expression, out: list, calls: str | None = None) -> None:
    tool = e.tool
    if not _knows_signature(tool):
        return
    bound = {n for n, _ in e.bindings}
    spreads = {m.arg("param") for m in e.of_class("input") if m.word in ("as_keywords", "as_positions")
               and isinstance(m.arg("param"), str)}                     # else RF5 refuses it
    calls_written = e.of_class("calls")
    folding = bool(calls_written) and calls_written[0].word == "fold"
    for i, p in enumerate(tool.parameters):
        if spreads:
            break                 # a spread may give any parameter: checked when each call is made
        if folding and i == 0:
            continue                              # a fold's own: the value so far (D73)
        if calls == "each_column" and p.name == "column":
            continue                              # core gives it the column's name (PC1)
        if p.required and p.name not in bound:
            out.append(Problem("R7", f"{tool.name}'s parameter {p.name!r} has no default, "
                                     f"and nothing is bound to it",
                               f'bind it: {p.name}=wf["…"]["…"], or a value'))
    if not tool.open:
        names = [p.name for p in tool.parameters]
        for n in bound - set(names) - spreads:
            out.append(Problem("RF3", f"{tool.name} has no parameter {n!r}",
                               f"its parameters are {', '.join(names) or 'none'}"))


def _knows_signature(tool: Tool) -> bool:
    return not tool.core or tool.fn is not None   # core's table tools check their own


# ── input ───────────────────────────────────────────────────────────────────

def _input(e: Expression, calls: str | None, out: list) -> None:
    bound = dict(e.bindings)
    seen: set[tuple[str, str]] = set()
    nests: dict[str, Modifier] = {}
    for m in e.of_class("input"):
        param = m.arg("param")
        if not isinstance(param, str):
            out.append(Problem("RF5", f"mod.input.{m.word} names a parameter by its name, as "
                                      f"text, not {param!r}",
                               f'mod.input.{m.word}("xs", …)'))
            continue
        if (m.word, param) in seen:
            out.append(Problem("RF4", f"mod.input.{m.word} is written twice for {param!r}",
                               "keep one"))
            continue
        seen.add((m.word, param))
        if param not in bound:
            out.append(Problem("RF5", f"mod.input.{m.word} names {param!r}, which isn't bound",
                               f"bind it, {param}=wf[\"…\"][\"…\"], or name a bound parameter: "
                               f"{', '.join(bound) or 'none is bound'}"))
            continue
        if m.word in ("nest", "convert", "as_keywords", "as_positions") \
                and not isinstance(bound[param], Pick):
            out.append(Problem("RF6", f"mod.input.{m.word} prepares cells of a pick, and "
                                      f"{param!r} is bound to a value",
                               "write the value as it should arrive"))
            continue
        if m.word == "nest":
            nests[param] = m
            _nest_values(m, out)
        if m.word == "convert" and m.arg("to") is None:
            out.append(Problem("RF7", f"mod.input.convert of {param!r} needs to=, the type",
                               f'mod.input.convert("{param}", to=float)'))
    if calls is None or (e.tool.core and e.tool.name in CORE_TABLE_TOOLS):
        return                                     # a table tool is given its tables whole
    for param, src in bound.items():
        if not isinstance(src, Pick):
            continue                               # a literal or a resource fits any call
        over = nests[param].arg("over", "all") if param in nests else None
        _scope_fits(param, over, calls, out)


def _nest_values(m: Modifier, out: list) -> None:
    over, form = m.arg("over", "all"), m.arg("form")
    if not (over in ("all", "group") or isinstance(over, (Group, Window))):
        out.append(Problem("RF8", f"nest's over= is \"all\", \"group\", group(by=…) or "
                                  f"window(n), not {over!r}"))
    if form is not None and form not in FORMS:
        out.append(Problem("RF8", f"nest's form= is {', '.join(map(repr, FORMS))}, not {form!r}"))


def _scope_fits(param: str, over: Any, calls: str, out: list) -> None:
    """canonical.md §3.1: which scope each call allows (R13–R15a)."""
    if calls == "each_row":
        if over == "group":
            out.append(Problem("R15a", f"{param!r} is nested over \"group\", and the calls are "
                                       f"each row: no group is this call's",
                               f'nest over this row\'s group: over=group(by=wf["…"]["key"])'))
    elif calls == "each_group":
        if over is None:
            out.append(Problem("R14", f"{param!r} is a cell per row, and the calls are one per "
                                      f"group",
                               f'nest it over the group: mod.input.nest("{param}", over="group")'))
        elif isinstance(over, (Group, Window)):
            what = "group(by=…)" if isinstance(over, Group) else "window(n)"
            out.append(Problem("R14", f"{param!r} is nested over {what}, which is for calls "
                                      f"each row; the calls are one per group",
                               f'over="group" (this call\'s group) or over="all"'))
    elif calls == "once":
        if over is None:
            out.append(Problem("R15", f"{param!r} is a cell per row, and there is one call "
                                      f"in all",
                               f'nest it over everything: mod.input.nest("{param}", over="all")'))
        elif over != "all":
            out.append(Problem("R15", f"{param!r} is nested over {_scope_text(over)}, and there "
                                      f"is one call in all", 'over="all"'))


def _scope_text(over: Any) -> str:
    return ("group(by=…)" if isinstance(over, Group) else "a window"
            if isinstance(over, Window) else repr(over))


# ── execution ───────────────────────────────────────────────────────────────

def _run(e: Expression, calls: str | None, out: list) -> None:
    for m in e.of_class("run"):
        per = m.arg("per")
        levels = LEVELS_OF[m.word]
        if per is None:
            if len(levels) > 1:
                out.append(Problem("R25", f"mod.run.{m.word} names its level: per=\"call\" or "
                                          f"per=\"step\"", f'mod.run.{m.word}(…, per="call")'))
                continue
            per = levels[0]
        if per not in levels:
            out.append(Problem("R25c", f"mod.run.{m.word} has no sense per {per!r}: it has "
                                       f"{' and '.join(f'per={lv!r}' for lv in levels)}"))
            continue
        _run_values(m, per, out)
        if calls == "once" and per == "step" and (
                m.word in ("progress", "pace") or m.arg("stop_after") is not None):
            out.append(Problem("R25b", f"mod.run.{m.word} per step needs more than one call, "
                                       f"and there is one in all",
                               "with one call, only a time limit and cancel apply to the step"))


def _run_values(m: Modifier, per: str, out: list) -> None:
    def number(name: str, whole: bool = False) -> None:
        v = m.arg(name)
        if v is None:
            return
        ok = (isinstance(v, int) if whole else isinstance(v, (int, float))) \
            and not isinstance(v, bool) and v > 0
        if not ok:
            out.append(Problem("RF9", f"mod.run.{m.word}'s {name}= is a "
                                      f"{'whole number' if whole else 'number'} above 0, "
                                      f"not {v!r}"))

    if m.word == "time_limit":
        given = [n for n in ("seconds", "minutes") if m.arg(n) is not None]
        if len(given) != 1:
            out.append(Problem("RF9", "mod.run.time_limit takes seconds= or minutes=, one of them"))
        number("seconds"), number("minutes")
    elif m.word == "on_failure":
        if all(m.arg(n) is None for n in ("retry", "default", "stop_after", "catch")) \
                and not any(k == "default" for k, _ in m.args):
            out.append(Problem("RF9", "mod.run.on_failure says what to do: retry=, default=, "
                                      "catch= or stop_after="))
        if m.arg("catch") is not None and m.arg("catch") is not True:
            out.append(Problem("RF9", "catch= is True: a call's error is kept in its cell, and the "
                                      "step carries on (D72)", "leave catch= out, or write catch=True"))
        if m.arg("catch") is True and any(k == "default" for k, _ in m.args):
            out.append(Problem("RF9", "catch= keeps a call's error in its cell; default= replaces it",
                               "one of them"))
        if per == "call" and m.arg("stop_after") is not None:
            out.append(Problem("R25c", "stop_after= counts failed calls across the step",
                               'write it per="step"'))
        if per == "step" and (m.arg("retry") is not None or m.arg("catch") is not None
                              or any(k == "default" for k, _ in m.args)):
            out.append(Problem("R25c", "retry=, default= and catch= act on each call",
                               'write them per="call"'))
        number("retry", whole=True), number("stop_after", whole=True)
    elif m.word == "pace":
        if m.arg("at_once") is None and m.arg("per_second") is None:
            out.append(Problem("RF9", "mod.run.pace takes at_once=, per_second=, or both"))
        number("at_once", whole=True), number("per_second")


# ── output ──────────────────────────────────────────────────────────────────

def _output(e: Expression, calls: str | None, out: list) -> None:
    written = e.of_class("output")
    words = [m.word for m in written]
    for word in dict.fromkeys(words):
        if words.count(word) > 1:
            out.append(Problem("RF4", f"mod.output.{word} is written {words.count(word)} times",
                               "keep one"))
    landing = [m for m in written if m.word in ("place", "keep_if")]
    if len(landing) > 1 and len({m.word for m in landing}) > 1:
        out.append(Problem("RF10", "place and keep_if both say where the output lands",
                           "keep_if keeps or drops its own row; keep one of them"))
    for m in written:
        if m.word == "place":
            where = m.arg("where")
            if where not in PLACES:
                out.append(Problem("RF8", f"place is {', '.join(map(repr, PLACES))}, "
                                          f"not {where!r}"))
            elif calls is not None:
                if where == "row" and calls != "each_row":
                    out.append(Problem("R18", "the output lands on its own row, which needs "
                                              f"one call per row; the calls are {calls}",
                                       "mod.calls.each_row(), or place(\"new_row\")"))
                if where == "group_rows" and calls not in ("each_group", "once"):
                    out.append(Problem("R20", "the output lands on every row of its group, "
                                              f"which needs one call per group (or one in "
                                              f"all); the calls are {calls}",
                                       'or, per row: nest over group(by=…) and place("row")'))
        elif m.word == "keep_if":
            if calls is not None and calls != "each_row":
                out.append(Problem("R19", "keep_if keeps or drops its own row, which needs one "
                                          f"call per row; the calls are {calls}",
                                   "mod.calls.each_row()"))
            if not _may_be_bool(e.tool.returns):
                out.append(Problem("R19", f"keep_if needs a tool that says yes or no; "
                                          f"{e.tool.name} returns {_type_name(e.tool.returns)}",
                                   "return bool (or Optional[bool])"))
        elif m.word == "unnest":
            into = m.arg("into")
            if into not in INTO:
                out.append(Problem("RF8", f"unnest's into= is \"rows\", \"columns\" or "
                                          f"\"table\", not {into!r}"))
            elif into == "table" and calls is not None and calls != "once":
                out.append(Problem("UT1", "a returned table lands as the step's table, which "
                                          f"needs one call; the calls are {calls}",
                                   "mod.calls.once(); a table per row lands as unnest(into=\"rows\")"))
        elif m.word == "rename":
            to = m.arg("to")
            if not (isinstance(to, str) and to) and not (
                    isinstance(to, (list, dict)) and to):
                out.append(Problem("RF8", f"rename's to= is a name, a list of names or a "
                                          f"dict of old: new, not {to!r}"))


def _may_be_bool(hint: Any) -> bool:
    """A return type that is, or may be, a yes or no: bool, Optional[bool], or
    not declared (then it is checked when it runs)."""
    if hint is None or hint is typing.Any:
        return True
    if hint is bool:
        return True
    args = typing.get_args(hint)
    return bool(args) and all(a is bool or a is type(None) for a in args) and bool in args


def _type_name(hint: Any) -> str:
    return getattr(hint, "__name__", None) or str(hint)

