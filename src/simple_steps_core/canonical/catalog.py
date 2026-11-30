"""The catalog (the app's M5; app-surface.md §3, §4): what workflows may use,
shared by every kernel and read-only once made: tools, resource types, and
a deployment's ready-made resources. ``describe()`` gives it all as plain
data, everything needed to use each (D5): what the app's palette, forms and
agent read, and what ``hello``/``catalog`` send. Pure language."""

from __future__ import annotations

import hashlib
import json
import typing
from types import MappingProxyType
from typing import Any, Iterable, Mapping

from .components import CLASSES, CORE_TOOLS, WORDS, REQUIRED, Parameter, Tool, _literal
from .resources import Env, ResourceType, type_of_resource


class Catalog:
    """``Catalog(tools=[…], resources=[types], loaded={"study": Loaded(…)})``."""

    __slots__ = ("tools", "resource_types", "loaded")

    def __init__(self, tools: Iterable[Any] = (), resources: Iterable[type] = (),
                 loaded: Mapping[str, Any] | None = None) -> None:
        by_name: dict[str, Tool] = {}
        for t in tools:
            tool = t if isinstance(t, Tool) else Tool.of(t)
            by_name[tool.name] = tool
        types_: dict[str, ResourceType] = {}
        for cls in resources:
            rt = type_of_resource(cls)
            types_[rt.name] = rt
        for ld in (loaded or {}).values():
            types_.setdefault(ld.type.name, ld.type)
        object.__setattr__(self, "tools", MappingProxyType(by_name))
        object.__setattr__(self, "resource_types", MappingProxyType(types_))
        object.__setattr__(self, "loaded", MappingProxyType(dict(loaded or {})))

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("a catalog is read-only once made: make a new one")

    def __repr__(self) -> str:
        return (f"Catalog({len(self.tools)} tools, {len(self.resource_types)} resource types, "
                f"{len(self.loaded)} ready-made)")

    # ── its description, plain data ─────────────────────────────────────────
    def describe(self) -> dict[str, Any]:
        """Everything a workflow may use, as plain data (JSON-safe): each
        tool, each resource type with its settings and tools, each ready-made
        resource (a secret by its name only), core's words, and a version
        that changes when any of it does."""
        from .surface import VERBS
        out: dict[str, Any] = {
            "tools": {name: _tool(t) for name, t in self.tools.items()},
            "resource_types": {name: _resource_type(rt) for name, rt in self.resource_types.items()},
            "loaded": {name: _loaded(ld) for name, ld in self.loaded.items()},
            "words": {**{cls: list(WORDS[cls]) for cls in CLASSES},
                      "shorthands": list(VERBS), "core": sorted(CORE_TOOLS)},
        }
        out["version"] = hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()[:16]
        return out


def _type_text(t: Any) -> str | None:
    if t is None:
        return None
    if isinstance(t, type) and not typing.get_args(t):
        return t.__name__
    return str(t).replace("typing.", "").replace("NoneType", "None")


def _plain(v: Any) -> Any:
    """*v* as plain data: a literal as it is; an Enum by its value; else its repr."""
    import enum
    if isinstance(v, enum.Enum):
        v = v.value
    try:
        _literal(v, "a description")
        return list(v) if isinstance(v, tuple) else v
    except TypeError:
        return repr(v)


def _parameter(p: Parameter) -> dict[str, Any]:
    out: dict[str, Any] = {"name": p.name}
    if p.type is not None:
        out["type"] = _type_text(p.type)
    out["required"] = p.default is REQUIRED
    if p.default is not REQUIRED:
        out["default"] = _plain(p.default)
    if p.doc:
        out["doc"] = p.doc
    if p.choices is not None:
        out["choices"] = [_plain(c) for c in p.choices]
    if p.minimum is not None:
        out["minimum"] = _plain(p.minimum)
    if p.maximum is not None:
        out["maximum"] = _plain(p.maximum)
    return out


def _tool(t: Tool, skip_first: bool = False) -> dict[str, Any]:
    params = t.parameters[1:] if skip_first else t.parameters
    return {"name": t.name, "summary": t.summary, "doc": t.doc,
            "parameters": [_parameter(p) for p in params], "returns": _type_text(t.returns),
            "extras": _plain(dict(t.extras)), "panel": t.panel is not None,
            "run_at_declaration": t.run_at_declaration}


def _resource_type(rt: ResourceType) -> dict[str, Any]:
    tools = {v.name: _tool(v, skip_first=True) for v in vars(rt.cls).values()
             if isinstance(v, Tool) and v.fn is not None}
    return {"name": rt.name, "summary": rt.summary, "doc": rt.doc,
            "settings": [_parameter(p) for p in rt.settings], "tools": tools,
            "extras": _plain(dict(rt.extras)), "panel": rt.panel is not None}


def _loaded(ld: Any) -> dict[str, Any]:
    return {"type": ld.type.name,
            "settings": {k: ({"env": v.name} if isinstance(v, Env) else _plain(v))
                         for k, v in ld.settings.items()},
            "locked": sorted(ld.locked), "shared": ld.shared}
