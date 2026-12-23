"""The five components of a canonical expression, as values.

``tool[ input , calls , run , output ]( parameter=source, … )``
(expression-grammar/canonical.md §2; grammar.md §2, §6; the words are
names.md §2's, decided 2026-11-24).

- **The tool** (C1): a function and its signature, or one of core's own
  (``core.take``, ``core.join``, …).
- **Four classes of modifier**: input, calls, run (execution), output. Inside
  the brackets they are kept **in that order, whatever order they are typed
  in** (fixes O1); within a class, the order written is kept, since it means
  something there (``on_failure(retry=3)`` then ``time_limit(…)``).
- **Bindings, always by keyword**: each parameter's source is a pick, a
  literal or a resource. Never by position.

These are only the components. Whether a combination is valid (exactly one
call modifier, a scope its call allows, …) is the conditions' job
(conditions.md), and resolving what isn't written is the resolver's
(grammar.md §1): neither is here. Every value is immutable, and nothing at
module level changes (CLAUDE.md).
"""

from __future__ import annotations

import inspect
import types
import typing
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Callable
from ..planned import FEATURES, stub as _planned

# ── modifiers ───────────────────────────────────────────────────────────────

#: The four classes, in the order they always take inside the brackets: the
#: order a step works in (canonical.md §2, decided 2026-11-23).
CLASSES: tuple[str, ...] = ("input", "calls", "run", "output")

#: Each class's words and the arguments each takes (names.md §2.2–§2.5). The
#: first argument named in POSITIONAL is written by position in the canonical
#: text (``mod.output.rename("temp_f")``); the rest by keyword.
WORDS: typing.Mapping[str, typing.Mapping[str, tuple[str, ...]]] = MappingProxyType({
    "input": MappingProxyType({
        "nest": ("param", "over", "form"),
        "convert": ("param", "to"),
        "as_keywords": ("param",),
        "as_positions": ("param",),
        "lookup": ("param", "on"),
    }),
    "calls": MappingProxyType({
        "once": (),
        "each_row": (),
        "each_group": ("by",),
        "each_combination": ("of",),
        "each_column": (),
        "fold": ("initial", "by"),                  # D73: one call per row, carrying acc
    }),
    "run": MappingProxyType({
        "time_limit": ("seconds", "minutes", "per"),
        "progress": ("per",),
        "on_failure": ("retry", "default", "stop_after", "catch", "per"),
        "cancel": ("per",),
        "pace": ("at_once", "per_second", "per"),
    }),
    "output": MappingProxyType({
        "place": ("where",),
        "keep_if": (),
        "unnest": ("into",),
        "keep_input": (),
        "rename": ("to",),
        "expect": ("rows", "columns"),
    }),
})

#: The word whose first argument is positional in the canonical text.
POSITIONAL: typing.Mapping[str, str] = MappingProxyType({
    "nest": "param", "convert": "param", "as_keywords": "param",
    "as_positions": "param", "lookup": "param", "place": "where", "rename": "to",
    "each_combination": "of",
})


def strict(value: Any) -> Any:
    """*value* as a key that tells apart what prints differently: ``1``,
    ``1.0`` and ``True`` are equal in Python, but three texts, so three
    expressions."""
    if isinstance(value, float):
        return ("float", repr(value))
    if isinstance(value, (list, tuple)):
        return (type(value).__name__, tuple(strict(v) for v in value))
    if isinstance(value, dict):
        return ("dict", tuple((strict(k), strict(v)) for k, v in value.items()))
    return (type(value).__name__, value)


@dataclass(frozen=True, eq=False)
class Modifier:
    """One modifier: its class, its word, and its arguments as written
    (``mod.calls.each_group(by=wf["p"]["ward"])``)."""

    cls: str
    word: str
    args: tuple[tuple[str, Any], ...] = ()

    def __post_init__(self) -> None:
        if self.cls not in WORDS:
            raise TypeError(f"no class of modifier {self.cls!r}: they are "
                            f"{', '.join(f'mod.{c}' for c in CLASSES)}")
        words = WORDS[self.cls]
        if self.word not in words:
            raise TypeError(f"mod.{self.cls} has no {self.word!r}: it has "
                            f"{', '.join(words)}")
        allowed = words[self.word]
        for name, _value in self.args:
            if name not in allowed:
                raise TypeError(
                    f"mod.{self.cls}.{self.word} takes "
                    f"{', '.join(allowed) if allowed else 'no arguments'}, not {name!r}")

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Modifier) and self._key() == other._key()

    def __hash__(self) -> int:
        return hash(self._key())

    def _key(self) -> tuple:
        return (self.cls, self.word, tuple((k, strict(v)) for k, v in self.args))

    def arg(self, name: str, default: Any = None) -> Any:
        """The argument *name*, or *default* when it isn't written."""
        return next((v for k, v in self.args if k == name), default)


class _ClassWords:
    """``mod.<class>``: each word makes a :class:`Modifier` of that class."""

    __slots__ = ("_cls",)

    def __init__(self, cls: str) -> None:
        object.__setattr__(self, "_cls", cls)

    def __getattr__(self, word: str) -> Callable[..., Modifier]:
        cls = object.__getattribute__(self, "_cls")
        if word.startswith("_"):
            raise AttributeError(word)
        if word not in WORDS[cls]:
            if f"mod.{cls}.{word}" in FEATURES:                # planned: says so when called
                return _planned(f"mod.{cls}.{word}")
            raise AttributeError(f"mod.{cls} has no {word!r}: it has {', '.join(WORDS[cls])}")
        allowed = WORDS[cls][word]

        def make(*positional: Any, **keywords: Any) -> Modifier:
            first = POSITIONAL.get(word)
            if positional:
                if first is None or len(positional) > 1:
                    raise TypeError(f"mod.{cls}.{word} takes its arguments by keyword: "
                                    f"{', '.join(allowed) or 'none'}")
                if first in keywords:
                    raise TypeError(f"mod.{cls}.{word} was given {first!r} twice")
                keywords = {first: positional[0], **keywords}
            # kept in the word's own order, so two spellings of one modifier are equal
            ordered = sorted(keywords.items(),
                             key=lambda kv: allowed.index(kv[0]) if kv[0] in allowed else len(allowed))
            return Modifier(cls, word, tuple(ordered))

        make.__name__ = word
        return make

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("mod's words are fixed")

    def __dir__(self) -> list[str]:
        return list(WORDS[object.__getattribute__(self, "_cls")])


class _Mod:
    """``mod``: the four classes of modifier, ``mod.input``, ``mod.calls``,
    ``mod.run``, ``mod.output``. Stateless: nothing on it changes."""

    __slots__ = ()

    input = _ClassWords("input")
    calls = _ClassWords("calls")
    run = _ClassWords("run")
    output = _ClassWords("output")

    def __getattr__(self, name: str) -> Any:
        # the shorthands, on the surface: mod.map(), mod.collapse(by=…) (surface.py)
        if name.startswith("_"):
            raise AttributeError(name)
        from .surface import sh
        return getattr(sh, name)

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("mod's classes are fixed")


mod = _Mod()


# ── sources: what a parameter is bound to ───────────────────────────────────

@dataclass(frozen=True, eq=False)
class Pick:
    """An address: a step, and optionally its row part and column part
    (``wf["p"][rows][columns]``). For now a row part is a row number, a
    range (``0:3``) or a list of row numbers, and a column part a name or a
    list of names; conditions on rows (``cols["n"] > 3``) come with the
    pick's own piece of work.

    An address holds no values (blocks.md §1): two picks are equal when they
    point at the same cells, whatever their class (a step handle, ``w["p"]``,
    is a pick); it is never iterated, measured or computed with, each refused
    naming how to read its values or compute on them (cleanup.md X21–X24)."""

    step: str
    rows: Any = None
    columns: Any = None
    #: the workflow it was taken from (``w["p"]``), checked when assigned (workflows are
    #: isolated, D32); None for ``wf``, the workflow it's assigned to. Not part of its meaning
    of: Any = field(default=None, compare=False, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.step, str) or not self.step:
            raise TypeError(f"a pick names its step as text, not {self.step!r}")
        rows, columns = self.rows, self.columns
        if isinstance(rows, list):
            rows = tuple(rows)
        if isinstance(columns, list):
            columns = tuple(columns)
        from .rows import Condition
        if not (rows is None or _row_number(rows) or isinstance(rows, Condition)
                or (isinstance(rows, slice) and rows.step is None
                    and all(b is None or _row_number(b) for b in (rows.start, rows.stop)))
                or (isinstance(rows, tuple) and all(_row_number(r) for r in rows))):
            raise TypeError(f"a pick's rows are a row number, a range, a list of row "
                            f"numbers or a condition, not {self.rows!r}")
        if not (columns is None or isinstance(columns, str)
                or (isinstance(columns, tuple) and columns
                    and all(isinstance(c, str) for c in columns))):
            raise TypeError(f"a pick's columns are a name or a list of one or more names, "
                            f"not {self.columns!r}")
        object.__setattr__(self, "rows", rows)
        object.__setattr__(self, "columns", columns)

    def __getitem__(self, part: Any) -> "Pick":
        """``wf["p"][rows][columns]`` (app-surface.md §8): a part as the reader
        reads it: a condition, a range, a row number or a list of them is the
        rows; a name or a list of names, the columns. Rows first, each once."""
        from .rows import Condition
        is_columns = isinstance(part, str) or (isinstance(part, list) and part
                                               and all(isinstance(v, str) for v in part))
        # narrowed, it keeps its class and its workflow: a step's selection is still the step's
        if is_columns and self.columns is None:
            return type(self)(self.step, self.rows, part, self.of)
        if not is_columns and self.rows is None and self.columns is None:
            return type(self)(self.step, part, None, self.of)
        raise TypeError('a pick is wf["step"][rows][columns]: rows first, each part once')

    # ── an address: equal by the cells it points at; never its values ──────
    def _address(self) -> tuple:
        return (self.step, self.rows, self.columns)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Pick):
            return NotImplemented
        return self._address() == other._address()

    def __hash__(self) -> int:
        return hash(self._address())

    def __bool__(self) -> bool:
        return True

    def _not_values(self, *_: Any) -> Any:
        raise TypeError(f"{self!r} is an address, not its values: read them from its step, "
                        f"w[{self.step!r}].data.sheet (a DataFrame), in a workflow")

    __iter__ = __len__ = __contains__ = _not_values

    def _not_computed(self, *_: Any) -> Any:
        raise TypeError(f"{self!r} is an address: compute with a tool, "
                        f"tool[mod.map()](wf[{self.step!r}][…]), or on its values, "
                        f"w[{self.step!r}].data.sheet; a row condition is written cols[\"x\"] > 3")

    __lt__ = __le__ = __gt__ = __ge__ = _not_computed
    __add__ = __radd__ = __sub__ = __rsub__ = __mul__ = __rmul__ = _not_computed
    __truediv__ = __rtruediv__ = __floordiv__ = __rfloordiv__ = _not_computed
    __mod__ = __rmod__ = __pow__ = __rpow__ = __neg__ = __pos__ = __abs__ = _not_computed

    # ── methods on picks: the surface (roadmap phase 4; grammar.md §5) ──────
    #: planned (simple_steps_core.planned, D54): how else a pick arrives
    to_dict = _planned(".to_dict()")
    to_frame = _planned(".to_frame()")
    each = _planned(".each()")

    def tolist(self, by: Any = None, window: int | None = None) -> Any:
        """``wf["p"]["y"].tolist()``: this argument's cells as one list, of
        every row; ``by="k"``, of the row's group; ``window=n``, of the *n*
        rows ending at this one (as pandas' ``rolling(n)``). A shorthand for
        ``mod.input.nest(…)``: it opens into that and nothing else."""
        from .surface import Packed
        return Packed.of(self, by, window)

    # the methods that compute (owner, 2026-11-30), each opening into one of
    # core's cell tools (cells.py) at a scope: one row, or one per group, for
    # an aggregate; this pick's rows for the rest. In the table's current order.
    def sum(self, by: Any = None) -> Any:
        return self._computed("sum", by)

    def mean(self, by: Any = None) -> Any:
        return self._computed("mean", by)

    def min(self, by: Any = None) -> Any:
        return self._computed("min", by)

    def max(self, by: Any = None) -> Any:
        return self._computed("max", by)

    def count(self, by: Any = None) -> Any:
        return self._computed("count", by)

    def cumsum(self, by: Any = None, window: int | None = None) -> Any:
        """The running total from the first row (``window=n``: of the *n*
        rows ending at this one, as pandas' ``rolling(n).sum()``)."""
        return self._computed("cumsum", by, window=window)

    def rank(self, by: Any = None) -> Any:
        return self._computed("rank", by)

    def shift(self, n: int = 1, by: Any = None) -> Any:
        """The cell *n* rows before; a gap when there aren't *n*."""
        return self._computed("shift", by, n=n)

    def _computed(self, method: str, by: Any, **settings: Any) -> Any:
        from .surface import Computed
        return Computed.of(self, method, by, **settings)


class _Steps:
    """``wf``: the workflow's steps by name, ``wf["p"]`` a pick of step p."""

    __slots__ = ()

    def __getitem__(self, step: Any) -> Pick:
        if not isinstance(step, str):
            raise TypeError(f'wf[…] takes a step\'s name as text: wf["p"], not {step!r}')
        return Pick(step)

    def __repr__(self) -> str:
        return "wf"


class _Resources:
    """``res``: the workflow's resources by name, ``res["llm"]``."""

    __slots__ = ()

    def __getitem__(self, name: Any) -> "Resource":
        if not isinstance(name, str):
            raise TypeError(f'res[…] takes a resource\'s name as text: res["llm"], not {name!r}')
        return Resource(name)

    def __repr__(self) -> str:
        return "res"


wf, res = _Steps(), _Resources()


def _row_number(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass(frozen=True, eq=False)
class Literal:
    """A value written in the expression (``offset=1.0``)."""

    value: Any

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Literal) and strict(self.value) == strict(other.value)

    def __hash__(self) -> int:
        return hash(strict(self.value))


@dataclass(frozen=True)
class Resource:
    """A resource from the catalog, by name (``llm=res["llm"]``): a literal
    to the expression, its secret never in it. ``res["db"].query`` is a tool
    on it: the method ``query`` of its type, marked a tool (D4, M3)."""

    name: str

    def __getattr__(self, method: str) -> "Tool":
        if method.startswith("_") or method in RESERVED_ON_RESOURCE:
            raise AttributeError(method)
        return Tool(method, resource=self.name)


#: names core asks of any value (``getattr(x, "…")``), so never a resource's tool by
#: ``res["db"].<name>``: a method so named is used on the object, not as a step's tool
RESERVED_ON_RESOURCE = frozenset({
    "args", "by", "by_read", "col_offset", "is_method_on_pick", "is_shorthand", "keywords",
    "lookups", "pick", "picks", "positional", "tool", "written", "fix", "parts", "value",
    "over", "item", "run", "declare", "expression", "text"})


Source = typing.Union[Pick, Literal, Resource]


# ── the scopes of nest (canonical.md §3.1): "all", "group", and these ───────

@dataclass(frozen=True)
class Group:
    """``group(by=wf["p"]["ward"])``: the rows of this row's group."""

    by: Pick

    def __post_init__(self) -> None:
        if not isinstance(self.by, Pick):
            raise TypeError(f"group(by=…) takes a pick, wf[\"p\"][\"ward\"], not {self.by!r}")


@dataclass(frozen=True)
class Window:
    """``window(n)``: this row and the *n* before it; ``window()``, every row
    from the first (a growing window: cumsum); ``by=`` keeps it inside the
    row's group (owner, 2026-11-30). In the table's current order."""

    n: int | None = None
    by: Pick | None = None

    def __post_init__(self) -> None:
        if self.n is not None and (not _row_number(self.n) or self.n < 0):
            raise TypeError(f"window(n) takes a whole number, 0 or more, not {self.n!r}")
        if self.by is not None and not isinstance(self.by, Pick):
            raise TypeError(f"window(by=…) takes a pick, wf[\"p\"][\"k\"], not {self.by!r}")


READINGS = ("exact", "set", "each")


@dataclass(frozen=True)
class Key:
    """``key(of, read=…)``: how a key holding lists (or dicts) is read (nest.md
    §A.1): ``"exact"`` the list as it is, ``"set"`` its items in any order,
    ``"each"`` each item, so a row is in several groups. *of* is a pick (a
    group key) or a column's name (a setting: ``sort=``, ``on=``)."""

    of: Any
    read: str

    def __post_init__(self) -> None:
        if not (isinstance(self.of, Pick) or (isinstance(self.of, str) and self.of)):
            raise TypeError(f"key(…) reads a pick, wf[\"p\"][\"tags\"], or a column's name, "
                            f"not {self.of!r}")
        if callable(self.read):
            raise TypeError("key(…, read=a tool) comes later; read is \"exact\", \"set\" or \"each\"")
        if self.read not in READINGS:
            raise TypeError(f"key(…, read=…) is {', '.join(map(repr, READINGS))}, not {self.read!r}")


def key(of: Any, read: str) -> Key:
    return Key(of, read)


def group(by: Pick) -> Group:
    return Group(by)


def window(n: int | None = None, by: Pick | None = None) -> Window:
    return Window(n, by)


def source(value: Any) -> Source:
    """*value* as a source: a pick or a resource as it is, anything else a
    literal."""
    if isinstance(value, Pick) and type(value) is not Pick:      # a step handle, as its pick
        return Pick(value.step, value.rows, value.columns, value.of)
    if getattr(value, "is_method_on_pick", False):
        raise TypeError(f"{value.written} is a shorthand, and the canonical form has none: "
                        f"write {value.fix}, or use it with a verb (tool[mod.map()](…))")
    return value if isinstance(value, (Pick, Literal, Resource)) else Literal(value)


# ── the tool ────────────────────────────────────────────────────────────────

class _Required:
    """The default of a parameter that has none."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "REQUIRED"


REQUIRED = _Required()


@dataclass(frozen=True)
class Parameter:
    """One parameter of a tool: its name, its type, and its default
    (:data:`REQUIRED` when it has none)."""

    name: str
    type: Any = None
    default: Any = REQUIRED
    # its description (owner, 2026-12-01, D5): everything needed to run the tool well
    doc: str = field(default="", compare=False)
    choices: tuple | None = field(default=None, compare=False)      # a Literal's or an Enum's
    minimum: Any = field(default=None, compare=False)               # an Annotated ge / gt
    maximum: Any = field(default=None, compare=False)               # an Annotated le / lt

    @property
    def required(self) -> bool:
        return self.default is REQUIRED


#: Core's own tools (names.md §1, decided 2026-11-23; grammar.md §6.1's
#: cell tools). ``core.<name>``; its classes are declared, never inferred.
CORE_TOOLS: frozenset[str] = frozenset({
    "take", "nest", "unnest", "combine", "append", "align", "join", "cross",
    "lookup", "convert", "rename", "pivot", "unpivot", "fill",
    "identity", "gather", "total", "mean", "min", "max", "count", "rank", "shift",
    "load_table",
})


@dataclass(frozen=True)
class Tool:
    """C1, the tool: its name, its parameters and return type, and the
    function. A core tool has no function here; its signature is declared
    with it, later."""

    name: str
    parameters: tuple[Parameter, ...] = ()
    returns: Any = None
    fn: Callable | None = field(default=None, compare=False, repr=False)
    core: bool = False
    #: takes ``**keywords``: any name may be bound
    open: bool = False
    #: its docstring (owner, 2026-12-01, D5)
    doc: str = field(default="", compare=False, repr=False)
    #: what the app adds, under a namespace, literals only; carried, never read, never hashed
    extras: typing.Mapping[str, Any] = field(default_factory=dict, compare=False, repr=False)
    #: a panel (ui-components.md): held here, never saved or hashed; a placeholder for now
    panel: Callable | None = field(default=None, compare=False, repr=False)
    #: runs as soon as it's called with values only, without staging (D27): a cheap tool
    #: the frontend can run itself, like a literal definition
    run_at_declaration: bool = field(default=False, compare=False, repr=False)
    #: a method of a resource's type, run on resource *resource*'s live object (D4, M3):
    #: ``res["db"].query``; with no function yet, named only, resolved by the workflow
    resource: str | None = None

    def __get__(self, obj: Any, objtype: Any = None) -> Any:
        """A tool that is a method binds to its object like any method: the
        resource's class works as plain Python (the app's M3)."""
        if obj is None or self.fn is None:
            return self
        return types.MethodType(self.fn, obj)

    @classmethod
    def of(cls, fn: Callable, name: str | None = None) -> "Tool":
        """The tool *fn*: its signature read from its type hints, each
        parameter described from them and from the docstring (D5)."""
        try:
            hints = typing.get_type_hints(fn, include_extras=True)
        except Exception:
            hints = {}
        signature = inspect.signature(fn)
        doc = inspect.cleandoc(fn.__doc__ or "")
        documented = _parameter_docs(doc)
        parameters = tuple(
            _described(p.name, hints.get(p.name, None if p.annotation is p.empty else p.annotation),
                       REQUIRED if p.default is p.empty else p.default, documented.get(p.name, ""))
            for p in signature.parameters.values()
            if p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD))
        is_open = any(p.kind is p.VAR_KEYWORD for p in signature.parameters.values())
        returns = hints.get("return")
        if typing.get_origin(returns) is typing.Annotated:
            returns = typing.get_args(returns)[0]
        return cls(name or fn.__name__, parameters, returns, fn, open=is_open, doc=doc)

    # ── a tool reads and runs like its function (D1; the app's M2) ──────────
    @property
    def summary(self) -> str:
        """Its docstring's first paragraph."""
        return self.doc.split("\n\n", 1)[0].replace("\n", " ").strip()

    @property
    def __name__(self) -> str:                       # noqa: A003
        return getattr(self.fn, "__name__", self.name)

    @property
    def __doc__(self) -> str | None:                 # noqa: A003
        return self.fn.__doc__ if self.fn is not None else None

    @property
    def __signature__(self) -> inspect.Signature:
        return inspect.signature(self.fn)

    @property
    def __wrapped__(self) -> Callable | None:
        return self.fn

    def parameter(self, name: str) -> Parameter | None:
        return next((p for p in self.parameters if p.name == name), None)

    def __getitem__(self, modifiers: Modifier | tuple[Modifier, ...]) -> "Applied":
        items = modifiers if isinstance(modifiers, tuple) else (modifiers,)
        if any(getattr(m, "is_shorthand", False) for m in items):
            from .surface import SurfaceApplied              # written on the surface: opened later
            return SurfaceApplied(self, items)
        return Applied(self, _modifiers(modifiers))

    def __call__(self, *positional: Any, **keywords: Any) -> Any:
        """The function, called plainly (owner, 2026-12-01, D1: to explore
        before making a step). A step always has brackets."""
        if self.fn is None:
            head = f"core.{self.name}" if self.core else self.name
            raise TypeError(f"{head} has no function to call here; a step is "
                            f"{head}[mod.calls.once()](…)")
        address = _an_address(list(positional) + list(keywords.values()))
        if address is not None:                          # never run on an address (owner, 2026-12-22)
            raise TypeError(f"{self.name} is called on {address}, an address, not its values: a step "
                            f"has brackets, {self.name}[mod.map()](…) for each row or "
                            f"{self.name}[mod.pipe()](…) for the whole table")
        return self.fn(*positional, **keywords)


@dataclass(frozen=True)
class OneCell:
    """``cell(value)``: *value* kept whole as a data step's one cell (a
    Series, a table, a list), not opened into rows and columns."""
    value: Any


def cell(value: Any) -> OneCell:
    """``w["s"] = cell(df["n"])``: the value as one cell, kept whole (owner,
    2026-12-22). Without it a Series is a one-column table, a table its rows."""
    return OneCell(value)


def _an_address(values: list) -> str | None:
    """The first workflow or resource reference among *values* (one level
    into a list, tuple or dict), as written; None if there is none."""
    for v in values:
        inner = list(v.values()) if isinstance(v, dict) else list(v) if isinstance(v, (list, tuple)) else [v]
        for x in inner:
            if isinstance(x, Pick):
                shown = f'wf["{x.step}"]'
                if isinstance(x.rows, int) and not isinstance(x.rows, bool):
                    shown += f"[{x.rows}]"
                if isinstance(x.columns, str):
                    shown += f'["{x.columns}"]'
                return shown
            if isinstance(x, Resource):
                return f"res[{x.name!r}]"
    return None


class _Core:
    """``core``: core's own tools by name, ``core.take``, ``core.join``, …"""

    __slots__ = ()

    def __getattr__(self, name: str) -> Tool:
        if name.startswith("_"):
            raise AttributeError(name)
        if name not in CORE_TOOLS:
            raise AttributeError(f"core has no tool {name!r}: it has "
                                 f"{', '.join(sorted(CORE_TOOLS))}")
        if name == "load_table":                         # core's own, with a function
            from .loading import load_table
            t = Tool.of(load_table)
            return Tool(t.name, t.parameters, t.returns, t.fn, core=True)
        from .cells import CELL_TOOLS
        if name in CELL_TOOLS:                           # core's cell tools (cells.py), called like a user's
            t = Tool.of(CELL_TOOLS[name], name)
            return Tool(t.name, t.parameters, t.returns, t.fn, core=True)
        return Tool(name, core=True)

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("core's tools are fixed")

    def __dir__(self) -> list[str]:
        return sorted(CORE_TOOLS)


core = _Core()


# ── the expression ──────────────────────────────────────────────────────────

def _modifiers(modifiers: Any) -> tuple[Modifier, ...]:
    items = modifiers if isinstance(modifiers, tuple) else (modifiers,)
    bad = [m for m in items if not isinstance(m, Modifier)]
    if bad:
        raise TypeError(f"inside the brackets go modifiers (mod.input…, mod.calls…, "
                        f"mod.run…, mod.output…), not {bad[0]!r}")
    # the classes in their fixed order; within one, as written (a stable sort)
    return tuple(sorted(items, key=lambda m: CLASSES.index(m.cls)))


@dataclass(frozen=True)
class Applied:
    """A tool with its modifiers, waiting for its bindings: ``tool[…]``."""

    tool: Tool
    modifiers: tuple[Modifier, ...]

    def __call__(self, *positional: Any, **bindings: Any) -> Any:
        """As a person writes it: a tool marked ``run_at_declaration`` runs at
        once on values (D27); else the expression."""
        e = self.declare(*positional, **bindings)
        if self.tool.run_at_declaration and not reads_workflow(e):
            return e.run()                         # D27: cheap, runs without staging
        return e

    def declare(self, *positional: Any, **bindings: Any) -> "Expression":
        """The expression, never run: how core and the readers build one."""
        if positional:
            raise TypeError(f"{self.tool.name}'s bindings are by keyword, parameter=source "
                            f"(canonical.md §7, decided): {len(positional)} given by position")
        return Expression(self.tool, self.modifiers, _bindings(self.tool, bindings))


def _bindings(tool: Tool, bindings: dict) -> tuple[tuple[str, Source], ...]:
    # in the tool's own order when its signature is known, so two orders of
    # writing the same keywords are one expression; names it doesn't have
    # after, as written (a condition refuses them, later)
    order = [p.name for p in tool.parameters]
    known = [(n, source(bindings[n])) for n in order if n in bindings]
    other = [(n, source(v)) for n, v in bindings.items() if n not in order]
    return tuple(known + other)


@dataclass(frozen=True)
class Expression:
    """A tool call in its canonical form: the tool, its modifiers in the
    fixed class order, and its bindings by keyword."""

    tool: Tool
    modifiers: tuple[Modifier, ...] = ()
    bindings: tuple[tuple[str, Source], ...] = ()

    def of_class(self, cls: str) -> tuple[Modifier, ...]:
        """The modifiers of one class, in the order written."""
        if cls not in CLASSES:
            raise ValueError(f"no class of modifier {cls!r}: they are {', '.join(CLASSES)}")
        return tuple(m for m in self.modifiers if m.cls == cls)

    def run(self) -> Any:
        """Run it now on its values (owner, 2026-12-01, D23, D27): a DataFrame
        is a table, anything else one cell. An expression reading the
        workflow (``wf[…]``, ``res[…]``) runs only in a kernel."""
        from .surface import run_now
        return run_now(self)

    def binding(self, parameter: str) -> Source | None:
        return next((s for n, s in self.bindings if n == parameter), None)


# ── declaring a tool (owner, 2026-12-01: D4, D5; the app's M2) ──────────────
def simple_step_tool(fn: Callable | None = None, *, name: str | None = None,
                     ui: typing.Mapping[str, Any] | None = None, panel: Callable | None = None,
                     extras: typing.Mapping[str, Any] | None = None, category: str | None = None,
                     run_at_declaration: bool = False) -> Any:
    """``@simple_step_tool``: a function as a tool, described in full from
    its types and docstring. ``name=`` its name in a step's text (the
    function's by default); ``ui=`` the app's notes (``extras["simple_steps.ui"]``)
    and ``panel=`` a panel, and ``category=`` where the app lists it (D64):
    placeholders for now, carried and not checked, never part of a run key
    (ui-components.md); ``extras=`` anything else, under a namespace."""
    def declare(f: Callable) -> Tool:
        if isinstance(f, Tool):
            f = f.fn
        carried = dict(extras or {})
        given = {**dict(ui or {}), **({"category": category} if category is not None else {})}
        if given:
            carried["simple_steps.ui"] = {**dict(carried.get("simple_steps.ui", {})), **given}
        _check_extras(carried)
        t = Tool.of(f, name)
        return Tool(t.name, t.parameters, t.returns, t.fn, open=t.open, doc=t.doc,
                    extras=MappingProxyType(carried), panel=panel,
                    run_at_declaration=run_at_declaration)
    return declare(fn) if fn is not None else declare


def _check_extras(extras: typing.Mapping[str, Any]) -> None:
    """Extras live under a namespace and hold literals (CLAUDE.md; K21)."""
    for key, value in extras.items():
        if not (isinstance(key, str) and "." in key):
            raise TypeError(f"extras live under a namespace, like 'simple_steps.ui': not {key!r}")
        _literal(value, key)


def _literal(v: Any, where: str) -> None:
    if v is None or isinstance(v, (bool, int, float, str)):
        return
    if isinstance(v, (list, tuple)):
        for x in v:
            _literal(x, where)
        return
    if isinstance(v, dict) and all(isinstance(k, str) for k in v):
        for x in v.values():
            _literal(x, where)
        return
    raise TypeError(f"extras hold literals (text, numbers, lists, dicts of them): {where} has {v!r}")


def _described(name: str, hint: Any, default: Any, doc: str) -> Parameter:
    """A parameter, described: its type without ``Annotated``'s marks, the
    range those marks give (``ge``/``gt``, ``le``/``lt``, annotated-types'
    convention, read by attribute), and its choices (a ``Literal``, an ``Enum``)."""
    import enum
    minimum = maximum = None
    if typing.get_origin(hint) is typing.Annotated:
        hint, *marks = typing.get_args(hint)
        for m in marks:
            for attr in ("ge", "gt"):
                if getattr(m, attr, None) is not None:
                    minimum = getattr(m, attr)
            for attr in ("le", "lt"):
                if getattr(m, attr, None) is not None:
                    maximum = getattr(m, attr)
    choices = None
    inner = [a for a in typing.get_args(hint) if a is not type(None)] if \
        typing.get_origin(hint) in (typing.Union, types.UnionType) else [hint]
    for h in inner:
        if typing.get_origin(h) is typing.Literal:
            choices = typing.get_args(h)
        elif isinstance(h, type) and issubclass(h, enum.Enum):
            choices = tuple(h)
    return Parameter(name, hint, default, doc, choices, minimum, maximum)


def _parameter_docs(doc: str) -> dict[str, str]:
    """Each parameter's text in a docstring: Google (``Args:``), NumPy
    (``Parameters`` underlined) or reST (``:param x:``)."""
    import re
    out: dict[str, str] = {}
    for m in re.finditer(r"^:param\s+(?:[^:]*\s)?(\w+):\s*(.*(?:\n(?!:)\s+.*)*)", doc, re.M):
        out[m.group(1)] = " ".join(m.group(2).split())
    lines = doc.splitlines()
    i = 0
    while i < len(lines):
        head = lines[i].strip()
        numpy = head in ("Parameters", "Arguments") and i + 1 < len(lines) and \
            set(lines[i + 1].strip()) == {"-"}
        if head in ("Args:", "Arguments:", "Parameters:", "Params:") or numpy:
            i += 2 if numpy else 1
            name, text, base = None, [], None
            while i < len(lines) and (not lines[i].strip() or lines[i][:1].isspace() or numpy):
                line = lines[i]
                if not line.strip():
                    if numpy and i + 1 < len(lines) and not lines[i + 1][:1].isspace():
                        break
                    i += 1
                    continue
                indent = len(line) - len(line.lstrip())
                if base is None:
                    base = indent
                if numpy and indent == base and not line.strip().endswith(":") and \
                        re.match(r"^\w+(\s*:.*)?$", line.strip()):
                    if name:
                        out[name] = " ".join(text)
                    name, text = line.strip().split(":")[0].strip(), []
                elif not numpy and indent == base:
                    m = re.match(r"^(\w+)\s*(?:\([^)]*\))?\s*:\s*(.*)$", line.strip())
                    if not m:
                        break
                    if name:
                        out[name] = " ".join(text)
                    name, text = m.group(1), [m.group(2)] if m.group(2) else []
                else:
                    text.append(line.strip())
                i += 1
            if name:
                out[name] = " ".join(text)
            continue
        i += 1
    return out


def reads_workflow(x: Any) -> bool:
    """Whether *x* (an expression, a shorthand as written, a value) reads the
    workflow: a pick or a resource anywhere in it."""
    if isinstance(x, (Pick, Resource)) or getattr(x, "is_method_on_pick", False):
        return True
    if isinstance(x, Expression):
        return any(reads_workflow(s) for _, s in x.bindings) or any(
            reads_workflow(v) for m in x.modifiers for _, v in m.args)
    if isinstance(x, Literal):
        return reads_workflow(x.value)
    if isinstance(x, (list, tuple)):
        return any(reads_workflow(v) for v in x)
    if isinstance(x, dict):
        return any(reads_workflow(v) for v in x.values())
    for attr in ("positional", "keywords", "picks", "parts"):
        if hasattr(x, attr) and not isinstance(x, (str, bytes)):
            values = getattr(x, attr)
            if attr == "keywords":
                values = [v for _, v in values]
            if attr == "parts":
                values = [v for p in values for _, v in getattr(p, "args", ())]
            if reads_workflow(list(values)):
                return True
    return False
