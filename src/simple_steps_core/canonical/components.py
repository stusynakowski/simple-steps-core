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
import typing
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Callable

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
        "each_combination": (),
        "each_column": (),
    }),
    "run": MappingProxyType({
        "time_limit": ("seconds", "minutes", "per"),
        "progress": ("per",),
        "on_failure": ("retry", "default", "stop_after", "per"),
        "cancel": (),
        "pace": ("at_once", "per_second"),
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
})


@dataclass(frozen=True)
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

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("mod's classes are fixed")


mod = _Mod()


# ── sources: what a parameter is bound to ───────────────────────────────────

@dataclass(frozen=True)
class Pick:
    """An address: a step, and optionally its row part and column part
    (``wf["p"][rows][columns]``). The parts are kept as written; what they
    may be is the pick's own piece of work, later."""

    step: str
    rows: Any = None
    columns: Any = None


@dataclass(frozen=True)
class Literal:
    """A value written in the expression (``offset=1.0``)."""

    value: Any


@dataclass(frozen=True)
class Resource:
    """A resource from the catalog, by name (``llm=res["llm"]``): a literal
    to the expression, its secret never in it."""

    name: str


Source = typing.Union[Pick, Literal, Resource]


def source(value: Any) -> Source:
    """*value* as a source: a pick or a resource as it is, anything else a
    literal."""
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

    @property
    def required(self) -> bool:
        return self.default is REQUIRED


#: Core's own tools (names.md §1, decided 2026-11-23; grammar.md §6.1's
#: cell tools). ``core.<name>``; its classes are declared, never inferred.
CORE_TOOLS: frozenset[str] = frozenset({
    "take", "nest", "unnest", "combine", "append", "align", "join", "cross",
    "lookup", "convert", "rename", "pivot", "unpivot", "fill",
    "identity", "gather", "total",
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

    @classmethod
    def of(cls, fn: Callable, name: str | None = None) -> "Tool":
        """The tool *fn*, its signature read from its type hints."""
        try:
            hints = typing.get_type_hints(fn, include_extras=True)
        except Exception:
            hints = {}
        signature = inspect.signature(fn)
        parameters = tuple(
            Parameter(p.name, hints.get(p.name, None if p.annotation is p.empty else p.annotation),
                      REQUIRED if p.default is p.empty else p.default)
            for p in signature.parameters.values()
            if p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD))
        return cls(name or fn.__name__, parameters, hints.get("return"), fn)

    def parameter(self, name: str) -> Parameter | None:
        return next((p for p in self.parameters if p.name == name), None)

    def __getitem__(self, modifiers: Modifier | tuple[Modifier, ...]) -> "Applied":
        return Applied(self, _modifiers(modifiers))

    def __call__(self, *positional: Any, **bindings: Any) -> "Expression":
        return Applied(self, ())(*positional, **bindings)


class _Core:
    """``core``: core's own tools by name, ``core.take``, ``core.join``, …"""

    __slots__ = ()

    def __getattr__(self, name: str) -> Tool:
        if name.startswith("_"):
            raise AttributeError(name)
        if name not in CORE_TOOLS:
            raise AttributeError(f"core has no tool {name!r}: it has "
                                 f"{', '.join(sorted(CORE_TOOLS))}")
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

    def __call__(self, *positional: Any, **bindings: Any) -> "Expression":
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

    def binding(self, parameter: str) -> Source | None:
        return next((s for n, s in self.bindings if n == parameter), None)
