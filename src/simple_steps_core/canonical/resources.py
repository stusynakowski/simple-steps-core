"""Resources as declared and defined (owner, 2026-12-01: D6, D26, D30; the
app's M4): a resource **type** (``@simple_step_resource`` on a class, its
settings described from ``__init__`` as a tool's parameters are, D5), and a
**spec** (a name, a type, its settings: literals, or ``env("KEY")``, read
from the environment when the live object is built and saved by its name
only). Pure language: no pandas, no live objects; the kernel builds them."""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Callable, Mapping

from .components import Parameter, Tool, _check_extras, _literal


@dataclass(frozen=True)
class Env:
    """``env("KEY")``: a setting read from the environment variable *KEY*
    when the live object is built; only its name is ever saved."""

    name: str

    def __post_init__(self) -> None:
        if not (isinstance(self.name, str) and self.name):
            raise TypeError(f'env(…) names an environment variable: env("API_KEY"), not {self.name!r}')

    def __repr__(self) -> str:
        return f"env({self.name!r})"


def env(name: str) -> Env:
    return Env(name)


@dataclass(frozen=True)
class ResourceType:
    """A class declared as a resource: its name, its settings (its
    ``__init__``'s parameters, described), its docs; ``ui=`` and ``panel=``
    placeholders, carried and not checked (ui-components.md)."""

    name: str
    cls: type = field(compare=False, repr=False)
    settings: tuple[Parameter, ...] = ()
    doc: str = field(default="", compare=False, repr=False)
    extras: Mapping[str, Any] = field(default_factory=dict, compare=False, repr=False)
    panel: Callable | None = field(default=None, compare=False, repr=False)

    @property
    def summary(self) -> str:
        return self.doc.split("\n\n", 1)[0].replace("\n", " ").strip()

    def setting(self, name: str) -> Parameter | None:
        return next((p for p in self.settings if p.name == name), None)


def type_of_resource(cls: type) -> ResourceType:
    """*cls* as a resource type: its declaration, or, undeclared, described
    from its ``__init__`` all the same (it works with nothing declared, G2)."""
    declared = cls.__dict__.get("__simple_step_resource__")
    if isinstance(declared, ResourceType):
        return declared
    return _describe(cls, cls.__name__, {}, None)


def _describe(cls: type, name: str, extras: Mapping[str, Any], panel: Callable | None) -> ResourceType:
    init = Tool.of(cls.__init__, "__init__")
    settings = tuple(p for p in init.parameters if p.name != "self")
    return ResourceType(name, cls, settings, inspect.cleandoc(cls.__doc__ or ""),
                        MappingProxyType(dict(extras)), panel)


def simple_step_resource(cls: type | None = None, *, name: str | None = None,
                         ui: Mapping[str, Any] | None = None, panel: Callable | None = None,
                         extras: Mapping[str, Any] | None = None) -> Any:
    """``@simple_step_resource``: a class whose objects tools use (a
    database, a model client, a folder), its settings described from its
    ``__init__``. The class is unchanged; its declaration rides on it."""
    def declare(c: type) -> type:
        carried = dict(extras or {})
        if ui is not None:
            carried["simple_steps.ui"] = {**dict(carried.get("simple_steps.ui", {})), **dict(ui)}
        _check_extras(carried)
        c.__simple_step_resource__ = _describe(c, name or c.__name__, carried, panel)
        return c
    return declare(cls) if cls is not None else declare


@dataclass(frozen=True)
class ResourceSpec:
    """A resource defined in a workflow: its name, its type's name, and its
    settings, each a literal or an ``env``."""

    name: str
    type_name: str
    settings: tuple[tuple[str, Any], ...] = ()

    def key(self) -> str:
        """What a run key holds of it: the type and settings, ``env`` by name."""
        return repr((self.type_name, tuple((k, v) for k, v in self.settings)))

    def missing(self) -> list[str]:
        """The environment variables it needs that aren't set now."""
        import os
        return [v.name for _, v in self.settings if isinstance(v, Env) and v.name not in os.environ]


def spec_of(name: str, rtype: ResourceType, settings: Mapping[str, Any]) -> ResourceSpec:
    """A spec, its settings checked against the type's: each one it has,
    every required one given, each a literal or an ``env``."""
    for key, value in settings.items():
        if rtype.setting(key) is None:
            raise TypeError(f"{rtype.name} has no setting {key!r}: its settings are "
                            f"{', '.join(p.name for p in rtype.settings) or 'none'}")
        if not isinstance(value, Env):
            try:
                _literal(value, key)
            except TypeError:
                raise TypeError(f"{rtype.name}'s setting {key!r} is a literal or env(\"KEY\"), "
                                f"not {value!r}") from None
    needed = [p.name for p in rtype.settings if p.required and p.name not in settings]
    if needed:
        raise TypeError(f"{rtype.name} needs {needed[0]!r}: w.define({name!r}, {rtype.name}, "
                        f"{needed[0]}=…)")
    return ResourceSpec(name, rtype.name, tuple(settings.items()))


class Loaded:
    """A deployment's ready-made resource (owner, 2026-12-01: D24, D25, D29):
    ``Loaded(ClinicalDB, url=…, api_key=env("DB_KEY"), locked=["url"],
    shared=True)``. Used as ``res["study"]`` with nothing defined; the
    settings named in ``locked`` (and every ``env`` one, a secret) are
    fixed, the rest a workflow may set; ``shared=True`` builds one live object
    for every kernel, held here, by the deployment. Never saved with a
    workflow: the deployment provides it."""

    def __init__(self, rtype: Any, *, locked: Any = (), shared: bool = False, **settings: Any) -> None:
        self.type = type_of_resource(rtype)
        spec = spec_of("ready-made", self.type, settings)
        self.settings = dict(spec.settings)
        unknown = [n for n in locked if self.type.setting(n) is None]
        if unknown:
            raise TypeError(f"{self.type.name} has no setting {unknown[0]!r} to lock")
        self.locked = frozenset(locked) | {k for k, v in self.settings.items() if isinstance(v, Env)}
        self.shared = bool(shared)
        self.live: Any = None                     # shared: built once, for every kernel

    def __repr__(self) -> str:
        return f"Loaded({self.type.name}, locked={sorted(self.locked)}, shared={self.shared})"

    def spec(self, name: str, changes: Mapping[str, Any] | None = None) -> ResourceSpec:
        """Its spec as resource *name*, with a workflow's *changes* to its
        unlocked settings."""
        return ResourceSpec(name, self.type.name, tuple({**self.settings, **dict(changes or {})}.items()))
