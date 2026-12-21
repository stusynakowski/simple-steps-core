"""The canonical text: an expression printed, and text read back.

``to_text(e)`` writes the **one** canonical text of an expression, on one
line (laying it out over lines is the editor's job). ``from_text(text,
tools)`` reads text back into an expression. They undo each other exactly:
``from_text(to_text(e)) == e`` for every expression, and text that is
already canonical prints back unchanged (roadmap phase 3; owner, 2026-11-23:
"one canonical text, printed back exactly").

Text that isn't canonical but means the same (the classes typed out of
order, other spacing, single quotes) reads to the same expression, and
prints as the canonical text.

The text is valid Python (canonical.md §1), but it is **never run**: it is
read with Python's own parser (``ast``) and only these forms are accepted;
anything else is refused, naming what it found and where.

    tool[mod.<class>.<word>(…), …](parameter=source, …)
    core.<name>[…](…)               core's own tools
    wf["step"]  wf["step"]["col"]  wf["step"][["a", "b"]]  wf["step"][0:3]["col"]
    res["name"]                     a resource
    group(by=wf["p"]["k"])  window(3)   nest's scopes
    None True 1 -2.5 "text" [ … ] ( … ) { … }   literals
    float int str bool              types, as convert's ``to=``
"""

from __future__ import annotations

import ast
import json
import math
import typing
from collections.abc import Callable, Iterable, Mapping
from types import MappingProxyType
from typing import Any

from ..planned import is_stub, say
from .components import (CLASSES, CORE_TOOLS, Expression, Group, Literal, Modifier, Pick,
                         Resource, Tool, Window, core, mod)

#: The types a literal may name (``mod.input.convert("x", to=float)``).
TYPES: Mapping[str, type] = MappingProxyType({"float": float, "int": int, "str": str,
                                              "bool": bool})


class TextError(ValueError):
    """Text that isn't a canonical expression, or can't be printed as one:
    what was found, and where (``column``, from 0) when it was read."""

    def __init__(self, message: str, column: int | None = None) -> None:
        super().__init__(message if column is None else f"{message} (at column {column + 1})")
        self.column = column


class NotPython(TextError):
    """Text that isn't Python at all (a syntax error): the one refusal that
    raises when a step is written; any other is kept, invalid (D52)."""


# ── printing ────────────────────────────────────────────────────────────────

def to_text(expression: Expression) -> str:
    """The one canonical text of *expression*."""
    if not isinstance(expression, Expression):
        raise TextError(f"to_text prints an expression, not {type(expression).__name__}")
    tool = expression.tool
    head = _head_text(tool)
    if not tool.core and not tool.name.isidentifier():
        raise TextError(f"a tool's name must be a Python name to be written, not {tool.name!r}")
    brackets = (f"[{', '.join(_modifier_text(m) for m in expression.modifiers)}]"
                if expression.modifiers else "")
    bindings = ", ".join(f"{name}={_source_text(src)}" for name, src in expression.bindings)
    return f"{head}{brackets}({bindings})"


def _modifier_text(m: Modifier) -> str:
    from .components import POSITIONAL
    first = POSITIONAL.get(m.word)
    parts = [(_value_text(v) if k == first else f"{k}={_value_text(v)}") for k, v in m.args]
    return f"mod.{m.cls}.{m.word}({', '.join(parts)})"


def _source_text(src: Any) -> str:
    if isinstance(src, Literal):
        return _value_text(src.value)
    return _value_text(src)


def _value_text(value: Any) -> str:
    if value is None or isinstance(value, bool):
        return repr(value)
    if isinstance(value, int):
        return repr(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise TextError(f"{value!r} can't be written as a literal")
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return f"[{', '.join(_value_text(v) for v in value)}]"
    if isinstance(value, tuple):
        inner = ", ".join(_value_text(v) for v in value)
        return f"({inner},)" if len(value) == 1 else f"({inner})"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_value_text(k)}: {_value_text(v)}"
                               for k, v in value.items()) + "}"
    if isinstance(value, type) and TYPES.get(value.__name__) is value:
        return value.__name__
    if isinstance(value, Pick):
        return _pick_text(value)
    if isinstance(value, Resource):
        return f"res[{_value_text(value.name)}]"
    if isinstance(value, Group):
        return f"group(by={_pick_text(value.by)})"
    from .components import Key
    if isinstance(value, Key):
        return f"key({_value_text(value.of)}, read={_value_text(value.read)})"
    if isinstance(value, Window):
        parts = ([str(value.n)] if value.n is not None else []) + (
            [f"by={_pick_text(value.by)}"] if value.by is not None else [])
        return f"window({', '.join(parts)})"
    raise TextError(f"a {type(value).__name__} can't be written as a literal: "
                    f"literals are None, True, False, numbers, text, lists, tuples, "
                    f"dicts, and the types {', '.join(TYPES)}")


def _pick_text(pick: Pick) -> str:
    from .rows import Condition, condition_text
    text = f"wf[{_value_text(pick.step)}]"
    rows, columns = pick.rows, pick.columns
    if rows is not None:
        if isinstance(rows, Condition):
            text += f"[{condition_text(rows)}]"
        elif isinstance(rows, slice):
            text += f"[{'' if rows.start is None else rows.start}:{'' if rows.stop is None else rows.stop}]"
        elif isinstance(rows, tuple):
            text += f"[{_value_text(list(rows))}]"
        else:
            text += f"[{rows}]"
    if columns is not None:
        text += f"[{_value_text(columns if isinstance(columns, str) else list(columns))}]"
    return text


# ── reading ─────────────────────────────────────────────────────────────────

def from_text(text: str, tools: Iterable[Tool | Callable] | Mapping[str, Tool | Callable] = ()
              ) -> Expression:
    """*text* read as an expression, its tools named from *tools* (``Tool``s
    or functions; core's are always there). Never run."""
    catalog = _catalog(tools)
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except SyntaxError as e:
        raise NotPython(f"not Python: {e.msg}", (e.offset or 1) - 1) from None
    return _Reader(catalog).expression(tree.body)


def _catalog(tools: Any) -> dict[str, Tool]:
    items = tools.items() if isinstance(tools, Mapping) else (
        ((t.name if isinstance(t, Tool) else t.__name__), t) for t in tools)
    out: dict[str, Tool] = {}
    for name, t in items:
        out[name] = t if isinstance(t, Tool) else Tool.of(t, name)
    return out


class _Reader:
    """Reads the accepted forms, refusing every other node."""

    def __init__(self, catalog: dict[str, Tool]) -> None:
        self.catalog = catalog

    def refuse(self, node: ast.AST, what: str) -> typing.NoReturn:
        raise TextError(what, getattr(node, "col_offset", None))

    def expression(self, node: ast.AST) -> Expression:
        if not isinstance(node, ast.Call):
            self.refuse(node, "an expression is tool[modifiers](bindings): "
                              f"found {_describe(node)}")
        head = node.func
        modifiers: tuple[Modifier, ...] = ()
        if isinstance(head, ast.Subscript):
            items = head.slice.elts if isinstance(head.slice, ast.Tuple) else [head.slice]
            modifiers = tuple(self.modifier(m) for m in items)
            head = head.value
        tool = self.tool(head)
        if not modifiers:                       # a plain call runs the function (D1): not a step
            self.refuse(node, f"a step has brackets: {_head_text(tool)}[mod.map()](…), or the canonical "
                              f"{_head_text(tool)}[mod.calls.each_row(), …](…); {_head_text(tool)}(…) "
                              f"alone calls the function")
        if node.args:
            self.refuse(node.args[0], f"{tool.name}'s bindings are by keyword, "
                                      f"parameter=source: found one by position")
        bindings: dict[str, Any] = {}
        for kw in node.keywords:
            if kw.arg is None:
                self.refuse(kw.value, "bindings are written one by one, never **spread")
            if kw.arg in bindings:
                self.refuse(kw.value, f"{kw.arg!r} is bound twice")
            bindings[kw.arg] = self.value(kw.value)
        return tool[modifiers].declare(**bindings)        # reading never runs a tool

    def tool(self, node: ast.AST) -> Tool:
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                and node.value.id == "core":
            if node.attr not in CORE_TOOLS:
                self.refuse(node, f"core has no tool {node.attr!r}: it has "
                                  f"{', '.join(sorted(CORE_TOOLS))}")
            return getattr(core, node.attr)
        if isinstance(node, ast.Name):
            if node.id not in self.catalog:
                known = ", ".join(sorted(k for k in self.catalog if not k.startswith("res["))) or "none"
                self.refuse(node, f"no tool {node.id!r} in the catalog (it has {known})")
            return self.catalog[node.id]
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Subscript) \
                and isinstance(node.value.value, ast.Name) and node.value.value.id == "res" \
                and isinstance(node.value.slice, ast.Constant) and isinstance(node.value.slice.value, str):
            key = f'res["{node.value.slice.value}"].{node.attr}'          # a resource's tool (M3)
            if key in self.catalog:
                return self.catalog[key]
            return Tool(node.attr, resource=node.value.slice.value)       # resolved by its workflow
        self.refuse(node, f"a tool is a name, core.<name> or res[\"…\"].<method>: found {_describe(node)}")

    def modifier(self, node: ast.AST) -> Modifier:
        f = node.func if isinstance(node, ast.Call) else None
        if not (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Attribute)
                and isinstance(f.value.value, ast.Name) and f.value.value.id == "mod"):
            self.refuse(node, "inside the brackets go modifiers, mod.<class>.<word>(…): "
                              f"found {_describe(node)}")
        cls, word = f.value.attr, f.attr
        if cls not in CLASSES:
            self.refuse(f.value, f"no class of modifier {cls!r}: they are "
                                 f"{', '.join(f'mod.{c}' for c in CLASSES)}")
        if any(kw.arg is None for kw in node.keywords):
            self.refuse(node, "a modifier's arguments are written one by one, never **spread")
        try:
            make = getattr(getattr(mod, cls), word)
            if is_stub(make):                                  # planned: refused, saying so
                self.refuse(node, say(is_stub(make)))
            return make(*[self.value(a) for a in node.args],
                        **{kw.arg: self.value(kw.value) for kw in node.keywords})
        except (AttributeError, TypeError) as e:
            self.refuse(node, str(e))

    def value(self, node: ast.AST) -> Any:
        if isinstance(node, ast.Constant) and (node.value is None or isinstance(
                node.value, (bool, int, float, str))):
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) \
                and isinstance(node.operand, ast.Constant) \
                and type(node.operand.value) in (int, float):
            return -node.operand.value
        if isinstance(node, ast.List):
            return [self.value(v) for v in node.elts]
        if isinstance(node, ast.Tuple):
            return tuple(self.value(v) for v in node.elts)
        if isinstance(node, ast.Dict):
            if any(k is None for k in node.keys):
                self.refuse(node, "a dict is written key by key, never **spread")
            return {self.value(k): self.value(v) for k, v in zip(node.keys, node.values)}
        if isinstance(node, ast.Name) and node.id in TYPES:
            return TYPES[node.id]
        if isinstance(node, ast.Subscript):
            return self.address(node)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id in ("group", "window"):
            return self.scope(node)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "key":
            from .components import Key
            if len(node.args) != 1 or [kw.arg for kw in node.keywords] != ["read"]:
                self.refuse(node, 'key takes what it reads and read=: key(wf["p"]["tags"], read="set")')
            try:
                return Key(self.value(node.args[0]), self.value(node.keywords[0].value))
            except TypeError as e:
                self.refuse(node, str(e))
        self.refuse(node, f"a source is a pick (wf[…]), a resource (res[…]) or a literal: "
                          f"found {_describe(node)}")

    def address(self, node: ast.Subscript) -> Pick | Resource:
        parts: list[ast.AST] = []
        while isinstance(node, ast.Subscript):
            parts.append(node.slice)
            node = node.value
        parts.reverse()
        root = node.id if isinstance(node, ast.Name) else None
        if root not in ("wf", "res"):
            self.refuse(node, f"a pick starts wf[\"step\"], a resource res[\"name\"]: "
                              f"found {_describe(node)}")
        name = parts[0]
        if not (isinstance(name, ast.Constant) and isinstance(name.value, str)):
            self.refuse(name, f"{root}[…] takes a name as text")
        if root == "res":
            if len(parts) > 1:
                self.refuse(parts[1], "a resource is res[\"name\"], with nothing after it")
            return Resource(name.value)
        rows = columns = None
        for part in parts[1:]:
            kind, value = self.pick_part(part)
            if kind == "rows" and rows is None and columns is None:
                rows = value
            elif kind == "columns" and columns is None:
                columns = value
            else:
                self.refuse(part, "a pick is wf[\"step\"][rows][columns]: rows first, "
                                  "each part once")
        try:
            return Pick(name.value, rows, columns)
        except TypeError as e:
            self.refuse(node, str(e))

    def pick_part(self, node: ast.AST) -> tuple[str, Any]:
        if _looks_like_condition(node):
            return "rows", self.condition(node)
        if isinstance(node, ast.Slice):
            if node.step is not None:
                self.refuse(node, "a range of rows has no step: start:stop")
            return "rows", slice(*(None if b is None else self.value(b)
                                   for b in (node.lower, node.upper)))
        value = self.value(node)
        if isinstance(value, str) or (isinstance(value, list) and value
                                      and all(isinstance(v, str) for v in value)):
            return "columns", value
        return "rows", value

    def condition(self, node: ast.AST) -> Any:
        """A pick's condition: tests on cols[…] or row[…], joined by &, |, ~."""
        from .rows import All, Any_, Col, Not, RowOf, Test
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.BitAnd, ast.BitOr)):
            left, right = self.condition(node.left), self.condition(node.right)
            kind = All if isinstance(node.op, ast.BitAnd) else Any_
            parts = []
            for side in (left, right):                 # (a & b) & c is one All
                parts += list(side.parts) if isinstance(side, kind) else [side]
            return kind(tuple(parts))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
            return Not(self.condition(node.operand))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "isin" and len(node.args) == 1 and not node.keywords:
            values = self.value(node.args[0])
            if not isinstance(values, (list, tuple)):
                self.refuse(node, ".isin takes a list of values")
            return Test(self.operand(node.func.value), "isin", tuple(values))
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            ops = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">",
                   ast.GtE: ">="}
            op = ops.get(type(node.ops[0]))
            if op is None:
                self.refuse(node, "a test is ==, !=, <, <=, >, >= or .isin([…])")
            try:
                return Test(self.operand(node.left), op, self.value(node.comparators[0]))
            except TypeError as e:
                self.refuse(node, str(e))
        self.refuse(node, "a condition is tests on cols[\"…\"] or row[\"…\"] joined by &, | "
                          f"and ~, each in brackets: found {_describe(node)}")

    def operand(self, node: ast.AST) -> Any:
        from .rows import Col, RowOf
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) \
                and node.value.id in ("cols", "row") and isinstance(node.slice, ast.Constant) \
                and isinstance(node.slice.value, str):
            return Col(node.slice.value) if node.value.id == "cols" else RowOf(node.slice.value)
        self.refuse(node, f"a test reads cols[\"…\"] or row[\"…\"]: found {_describe(node)}")

    def scope(self, node: ast.Call) -> Group | Window:
        try:
            if node.func.id == "group":
                if node.args or [kw.arg for kw in node.keywords] != ["by"]:
                    self.refuse(node, "group takes by=, a pick: group(by=wf[\"p\"][\"k\"])")
                return Group(self.value(node.keywords[0].value))
            if len(node.args) > 1 or any(kw.arg != "by" for kw in node.keywords):
                self.refuse(node, "window takes a whole number and by=: window(3), window(), "
                                  "window(3, by=wf[\"p\"][\"k\"])")
            by = next((self.value(kw.value) for kw in node.keywords), None)
            return Window(self.value(node.args[0]) if node.args else None, by)
        except TypeError as e:
            self.refuse(node, str(e))


def _looks_like_condition(node: ast.AST) -> bool:
    return (isinstance(node, (ast.Compare, ast.UnaryOp)) and not (
        isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub))
        or (isinstance(node, ast.BinOp) and isinstance(node.op, (ast.BitAnd, ast.BitOr)))
        or (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "isin"))


def _describe(node: ast.AST) -> str:
    try:
        return f"{type(node).__name__.lower()} {ast.unparse(node)!r}"
    except Exception:
        return type(node).__name__.lower()


def _head_text(tool: Tool) -> str:
    if tool.resource is not None:
        return f"res[{tool.resource!r}].{tool.name}".replace("'", '"')
    return f"core.{tool.name}" if tool.core else tool.name
