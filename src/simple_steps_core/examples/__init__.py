"""The examples: workflows written in Python, each with what every step should
give (owner, 2026-12-17: "migrate all of the example workflows and tests over
to this side as core python. then we can import them and test them in the main
application as well").

One example, three places that must agree, so a wrong answer lands in one
layer:

- **core**: ``check(name)`` runs the example in core and compares each step
  with what it should give. A ✗ here is core's.
- **the app's adapter**: the app opens ``saved(name)`` its own way, reads each
  step back as ``observe`` would, and hands that to ``compare(name, got)``. A ✗
  there while core is ✓ is the adapter's.
- **the screen**: both ✓ and the screen still wrong is the UI's.

Each example is Python: its tools (plain functions), ``write(w)`` (one
assignment per step, in the new core's syntax) and ``expected`` (each step's
status, columns and cells, recorded from a run and reviewed:
``scripts/examples.py --record``). The saved workflow is made from the
Python, never written by hand.

    from simple_steps_core import examples
    examples.names()                       # ('table-tools', 'all-orchestrations')
    k = examples.open("table-tools")       # a Kernel, every step assigned, nothing run
    examples.check("table-tools")          # [] when every step gives what it should
"""

from __future__ import annotations

import hashlib
import importlib.util
import math
from dataclasses import dataclass
from typing import Any, Callable, Mapping

#: the saved format an example is written in (core 2.0's)
FORMAT = 2


@dataclass(frozen=True)
class Example:
    """A workflow written in Python and what each of its steps should give."""
    name: str                                   # its id, as saved
    title: str
    about: str
    tools: tuple[Callable, ...]                 # plain functions; the kernel declares them
    write: Callable[[Any], None]                # write(w): one assignment per step
    expected: Mapping[str, Mapping[str, Any]]   # step -> {status, columns, rows}
    needs: tuple[str, ...] = ()                 # libraries its tools import, beyond core's
    types: tuple[type, ...] = ()                # its resource types
    loaded: Callable[[], dict] | None = None    # the ready-made resources it's given


def _all() -> dict[str, Example]:
    from .basic import all_orchestrations, table_tools
    from .charts import rich_cells, table_filter_chart
    from .dummy_llm import resources
    from .images import images
    from .mistakes import corrected
    from .orders import reference
    from .resource_kinds import resource_kinds
    return {e.name: e for e in (table_tools.EXAMPLE, all_orchestrations.EXAMPLE,
                                rich_cells.EXAMPLE, table_filter_chart.EXAMPLE, resources.EXAMPLE,
                                images.EXAMPLE, resource_kinds.EXAMPLE, reference.EXAMPLE,
                                corrected.EXAMPLE)}


def names() -> tuple[str, ...]:
    """Every example's name, in order."""
    return tuple(_all())


def get(name: str) -> Example:
    """The example called *name*."""
    found = _all()
    if name not in found:
        raise KeyError(f"no example {name!r}: the examples are {', '.join(found)}")
    return found[name]


def missing(name: str) -> tuple[str, ...]:
    """The libraries example *name* needs that aren't installed: () when it
    can run here. One that can't is skipped, saying which."""
    return tuple(m for m in get(name).needs if importlib.util.find_spec(m) is None)


def open(name: str):                            # noqa: A001 (the verb is the word)
    """A new kernel with example *name*'s tools and resources, every step
    assigned, nothing run."""
    from ..engine import Kernel
    example = get(name)
    k = Kernel(tools=list(example.tools), resources=list(example.types),
               loaded=example.loaded() if example.loaded else None)
    example.write(k.workflow)
    return k


def saved(name: str) -> dict[str, Any]:
    """Example *name* as a saved workflow (``format_version`` 2): each step's
    name and expression text, and the resources it defines (``resources``,
    by name: ``{"source": "defined", "type", "settings"}``, or for a
    ready-made one ``{"source": "loaded", "type", "overrides"}``), made from
    the Python."""
    example = get(name)
    w = open(name).workflow
    doc = {"format_version": FORMAT, "id": example.name, "name": example.title,
           "meta": {"about": example.about,
                    "made_from": f"simple_steps_core.examples: {example.name}"},
           "steps": [{"name": n, "expression": w[n].expression.written or w[n].expression.text}
                     for n in w.steps]}
    found = {}
    for r in w.resources:
        spec = w.spec(r)
        settings = dict(spec.settings)
        if r in w.loaded:
            as_loaded = dict(w.loaded[r].spec(r, None).settings)
            overrides = {k: v for k, v in settings.items() if as_loaded.get(k) != v}
            if overrides:
                found[r] = {"source": "loaded", "type": spec.type_name, "overrides": overrides}
        else:
            found[r] = {"source": "defined", "type": spec.type_name, "settings": settings}
    if found:
        doc["resources"] = found
    return doc


def from_saved(doc: Mapping[str, Any], tools: Any = (), types: Any = (), loaded: Any = None):
    """A new kernel from a saved workflow (what ``saved`` writes): its
    resources defined, then each step assigned from its text, nothing run."""
    from ..engine import Kernel
    k = Kernel(tools=list(tools), resources=list(types), loaded=loaded)
    w = k.workflow
    for r, spec in (doc.get("resources") or {}).items():
        if spec["source"] == "defined":
            w.define(r, spec["type"], **spec.get("settings", {}))
        else:                                           # ready-made: its saved overrides
            w.define(r, **spec.get("overrides", {}))
    for step in doc["steps"]:
        w[step["name"]] = step["expression"]
    return k


# ── what a step gives ───────────────────────────────────────────────────────

def plain(value: Any) -> Any:
    """A value as JSON carries it, so any layer can compare it: numpy's
    scalars and 1-d arrays as Python's, a tuple as a list, a missing value
    (None, NaN) as None. A rich value is described by its kind
    (``{"kind": ...}``): an image or other array of 2+ dimensions by its
    shape, dtype and a hash of its bytes; a table in a cell by its columns and
    rows; a figure by its JSON. Anything else as its text."""
    if value is None:
        return None
    if type(value).__name__ in ("NAType", "NaTType"):      # pandas' missing markers
        return None
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, int):
        return int(value)
    if isinstance(value, str):
        return str(value)
    if isinstance(value, float):                 # numpy's float64 is a float too
        return None if math.isnan(value) else float(value)
    if isinstance(value, Mapping):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if hasattr(value, "ndim") and hasattr(value, "tobytes") and value.ndim >= 2:
        return {"kind": "array", "shape": list(value.shape), "dtype": str(value.dtype),
                "sha1": hashlib.sha1(value.tobytes()).hexdigest()[:12]}
    if hasattr(value, "columns") and hasattr(value, "itertuples"):         # a table in a cell
        return {"kind": "table", "columns": [str(c) for c in value.columns],
                "rows": [plain(list(r)) for r in value.itertuples(index=False)]}
    if hasattr(value, "to_plotly_json"):                                   # a figure
        figure = value.to_plotly_json()
        figure.get("layout", {}).pop("template", None)
        return {"kind": "figure", **plain(figure)}
    if hasattr(value, "tolist"):                 # numpy array or scalar
        return plain(value.tolist())
    if hasattr(value, "item"):
        return plain(value.item())
    text = str(value)
    return {"kind": type(value).__name__} if " at 0x" in text else text


def observe(workflow: Any, name: str) -> dict[str, Any]:
    """Step *name* as the examples compare it: its status, its columns, and
    each row's cells, a known cell as its ``plain`` value and any other as
    ``{"state", "why"}``."""
    step = workflow[name]
    data = step.data
    sheet = data.sheet
    odd = {(int(r["row"]), str(r["column"])): (str(r["state"]), None if r["why"] is None else str(r["why"]))
           for _, r in data.ledger.cells.iterrows()}
    columns = [str(c) for c in sheet.columns]
    rows = []
    for position in range(len(sheet)):
        row = []
        for i, column in enumerate(columns):
            if (position, column) in odd:
                state, why = odd[(position, column)]
                row.append({"state": state, "why": why})
            else:
                row.append(plain(sheet.iat[position, i]))
        rows.append(row)
    return {"status": str(step.status), "columns": columns, "rows": rows}


def run(name: str) -> dict[str, dict[str, Any]]:
    """Example *name* run in core: each step, observed."""
    w = open(name).workflow
    w.run()
    return {n: observe(w, n) for n in w.steps}


def compare(name: str, got: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """What's wrong with *got* (step -> {status, columns, rows}, from any
    layer) against what example *name* should give: one line per difference,
    [] when every step agrees."""
    want = get(name).expected
    wrong = [f"{n}: missing" for n in want if n not in got]
    wrong += [f"{n}: not in the example" for n in got if n not in want]
    for n, w in want.items():
        g = got.get(n)
        if g is None:
            continue
        for part in ("status", "columns"):
            if g.get(part) != w[part]:
                wrong.append(f"{n}: {part} {g.get(part)!r}, should be {w[part]!r}")
        g_rows = g.get("rows") or []
        if len(g_rows) != len(w["rows"]):
            wrong.append(f"{n}: {len(g_rows)} rows, should be {len(w['rows'])}")
            continue
        for r, (g_row, w_row) in enumerate(zip(g_rows, w["rows"])):
            if not _same_row(g_row, w_row):
                wrong.append(f"{n}: row {r} {plain(g_row)!r}, should be {w_row!r}")
    return wrong


#: how a layer that withholds a rich value (the app's grid sends a summary,
#: not the image) reports the cell: ``{WITHHELD: its type}``. It matches any
#: rich value described by kind, until cells carry a summary core gives (M11).
WITHHELD = "withheld"


def _same_row(got: Any, want: list) -> bool:
    got = got if isinstance(got, list) else plain(got)
    if len(got) != len(want):
        return False
    for g, w in zip(got, want):
        if isinstance(g, dict) and set(g) == {WITHHELD} and isinstance(w, dict) and "kind" in w:
            continue
        if plain(g) != w:
            return False
    return True


def check(name: str) -> list[str]:
    """Example *name* run in core and compared: [] when every step gives
    what it should."""
    return compare(name, run(name))
