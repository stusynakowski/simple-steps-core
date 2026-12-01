"""simple-steps-core: the engine of Simple Steps.

You work with it through a kernel: a catalog of what a workflow may use, and
one workflow (docs/old/1.x/kernel-session.md)::

    from simple_steps_core import Catalog, Kernel, tool, mod, wf

    k = Kernel(Catalog(tools=[readings, to_fahrenheit]))
    k["r"] = readings[mod.source()]()
    k["f"] = to_fahrenheit[mod.map()](wf["r"])
    k.run_all()

The names below are the public API. Everything else lives in the modules
(``simple_steps_core.workflow``, ``.checks``, ``.verbs``, …), whose contents
may change.
"""

import importlib as _importlib
from importlib.metadata import PackageNotFoundError, version as _version

try:
    __version__ = _version("simple-steps-core")
except PackageNotFoundError:          # running from a source tree, not installed
    __version__ = "0.0.0.dev0"

#: The modules, leaves first. Several import each other at the bottom of the
#: file, for names they use only inside functions; that works when they load
#: in this order (docs/design/cleanup-plan.md §3). Plain imports replace this
#: module by module in phase 4.
_LOAD_ORDER = ('problems', 'specs', 'system_tools', 'output', 'verbs', 'modifiers', 'checks', 'catalog', 'combines', 'errors', 'operation', 'references', 'run', 'step', 'values', 'workflow', 'kernel', 'formula')

#: The public names of the old engine (1.x), each from its module. They load
#: lazily (PEP 562), the whole old engine at once in _LOAD_ORDER on first use,
#: so ``simple_steps_core.lang`` imports without it (owner, 2026-12-01, D3).
_NAMES = {
    "catalog": ("Catalog", "Tool", "bound_tool", "resource", "tool"),
    "combines": ("join", "stack", "zip_"),
    "kernel": ("Kernel",),
    "errors": ("PayloadError", "ResourceNotLoaded", "SelectionError", "StepFailed"),
    "formula": ("FormulaError", "formula"),
    "handles": ("MediaHandle",),
    "modifiers": ("mod",),
    "operation": ("Operation", "op"),
    "output": ("Output",),
    "problems": ("Problem",),
    "references": ("cols", "res", "row", "rows", "wf"),
    "specs": ("CatalogSpec", "KernelSpec", "Naming", "ResourceSpec", "StepSpec", "WorkflowSpec"),
    "step": ("Step", "StepStatus"),
    "values": ("Secret",),
}
_WHERE = {name: module for module, names in _NAMES.items() for name in names}
_OLD = {f"{__name__}.{m}" for m in (*_LOAD_ORDER, *_NAMES)}


def _load_old() -> None:
    """The old engine's modules, in their order, once."""
    import sys
    if globals().get("formula") is not None and callable(globals()["formula"]):
        return                                       # loaded, every name bound
    _Finder.loading = True
    try:
        for module in _LOAD_ORDER:
            _importlib.import_module(f"{__name__}.{module}")
        # every public name bound now, as the eager package did: a submodule of the same
        # name (formula) would otherwise stand where its function should
        for name, module in _WHERE.items():
            globals()[name] = getattr(_importlib.import_module(f"{__name__}.{module}"), name)
    finally:
        _Finder.loading = False


class _Finder:
    """An old engine module imported directly (``simple_steps_core.checks``)
    loads the whole old engine first, in its order, as an eager package did."""

    loading = False

    @classmethod
    def find_spec(cls, fullname, path=None, target=None):
        if fullname in _OLD and not cls.loading:
            _load_old()
        return None


import sys as _sys  # noqa: E402

_sys.meta_path.insert(0, _Finder)


def __getattr__(name: str):
    if name in _WHERE:
        _load_old()
        value = getattr(_importlib.import_module(f"{__name__}.{_WHERE[name]}"), name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "Catalog", "Kernel", "Tool", "tool", "resource", "bound_tool", "Secret",
    "mod", "wf", "res", "rows", "cols", "row", "join", "stack", "zip_", "formula", "FormulaError",
    "Operation", "op", "Step", "StepStatus", "Output", "Problem", "MediaHandle",
    "StepFailed", "SelectionError", "ResourceNotLoaded", "PayloadError",
    "ResourceSpec", "StepSpec", "WorkflowSpec", "CatalogSpec", "KernelSpec", "Naming",
    "__version__",
]
