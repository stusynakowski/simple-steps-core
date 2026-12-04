"""The import contract (owner, 2026-12-04: "my biggest problem is really
good encapsulation between each of the modules"; docs/design/system/
encapsulation.md): two modules of the new core that import each other can't
be understood or changed apart.

A ratchet, not a rewrite: the pairs that import each other today are listed
below, and the list may only shrink. A new pair fails at once; a listed pair
that no longer imports each other fails too, until it's taken off the list,
so the list always says exactly where things stand. Imports inside functions
count: they still tie the two modules together.
"""

from __future__ import annotations

import ast
from pathlib import Path

CANONICAL = Path(__file__).resolve().parents[2] / "src" / "simple_steps_core" / "canonical"

#: the pairs of modules that import each other, 2026-12-04 (16). Only shrinks.
ALLOWED = {
    ("combines", "plan"), ("combines", "run"),
    ("components", "rows"), ("components", "surface"),
    ("core_tools", "plan"), ("core_tools", "run"),
    ("kernel", "saving"), ("kernel", "workflow"),
    ("percolumn", "plan"), ("percolumn", "run"),
    ("plan", "steps"), ("plan", "sweep"),
    ("rows", "table"), ("rows", "text"),
    ("run", "steps"), ("run", "sweep"),
}


def _imports() -> dict[str, set[str]]:
    """Each module of the new core → the modules of it that it imports,
    anywhere in the file (top level or inside a function)."""
    modules = {p.stem for p in CANONICAL.glob("*.py") if p.stem != "__init__"}
    graph: dict[str, set[str]] = {}
    for name in modules:
        tree = ast.parse((CANONICAL / f"{name}.py").read_text())
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                if node.module:
                    found.add(node.module.split(".")[0])
                else:                                   # from . import x
                    found.update(a.name for a in node.names)
        graph[name] = found & modules - {name}
    return graph


def _mutual(graph: dict[str, set[str]]) -> set[tuple[str, str]]:
    return {tuple(sorted((a, b))) for a, deps in graph.items() for b in deps if a in graph.get(b, ())}


def test_the_reader_sees_every_module():
    graph = _imports()
    assert len(graph) >= 20, "the new core's modules weren't found where expected"
    assert any(graph.values()), "no imports read: the reader is broken"


def test_no_new_pair_imports_each_other():
    new = _mutual(_imports()) - ALLOWED
    assert not new, (f"modules importing each other, not allowed: {sorted(new)}. "
                     "Break the loop (move what both need into a third module, or pass it in), "
                     "rather than adding to ALLOWED")


def test_the_allowed_list_only_shrinks():
    gone = ALLOWED - _mutual(_imports())
    assert not gone, (f"these no longer import each other: {sorted(gone)}. Good: take them off "
                      "ALLOWED, so the list stays exact")
