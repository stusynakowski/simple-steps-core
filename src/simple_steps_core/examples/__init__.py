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

import importlib.util
from dataclasses import dataclass
from typing import Any, Callable, Mapping

#: the saved format an example is written in
FORMAT = 2
#: the syntax its steps are written in: core 2.0's (D71; a file without it is 1.x's)
CORE = "2.0"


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
    from .fixtures import fixtures
    from .mistakes import corrected
    from .orders import reference
    from .resource_kinds import resource_kinds
    from .run_feedback import run_feedback
    return {e.name: e for e in (table_tools.EXAMPLE, all_orchestrations.EXAMPLE,
                                rich_cells.EXAMPLE, table_filter_chart.EXAMPLE, resources.EXAMPLE,
                                images.EXAMPLE, resource_kinds.EXAMPLE, reference.EXAMPLE,
                                corrected.EXAMPLE, run_feedback.EXAMPLE, *fixtures.EXAMPLES)}


@dataclass(frozen=True)
class Scenario:
    """A workflow changed over time (owner, 2026-12-21: "apply a function to
    the first row and then update the function to apply it to all"; "when we
    rerun the function it adds more data or updates the table"): stages, each
    ``(label, messages)``, the messages ``k.handle``'s own (steps named by
    name; ``addressed`` turns them into ids and versions), and what each step
    should give after each stage, with the tool calls the stage made (D58)."""
    name: str
    title: str
    about: str
    tools: tuple[Callable, ...]
    stages: tuple[tuple[str, tuple[dict, ...]], ...]
    expected: Mapping[str, Mapping[str, Mapping[str, Any]]]   # stage -> step -> {status, …, calls}
    types: tuple[type, ...] = ()
    loaded: Callable[[], dict] | None = None
    #: played in a folder (D74), so a stage may reload it: ``{"type": "Reload"}``
    kept: bool = False
    #: the piece of the app's wiring it checks (core-asks/016), None for one the app passes already
    wires: str | None = None


def _all_scenarios() -> dict[str, Scenario]:
    from .app_features import scenarios as features
    from .lazy import scenarios
    return {s.name: s for s in (*scenarios.SCENARIOS, *features.SCENARIOS)}


def scenarios() -> tuple[str, ...]:
    """Every scenario's name, in order."""
    return tuple(_all_scenarios())


def scenario(name: str) -> Scenario:
    found = _all_scenarios()
    if name not in found:
        raise KeyError(f"no scenario {name!r}: the scenarios are {', '.join(found)}")
    return found[name]


def addressed(message: Mapping[str, Any], snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """*message* as ``k.handle`` takes it: a step named by its name given
    by its id (D70), a change given the workflow's version now (UI3), from
    *snapshot* (a ``SnapshotOf``, as JSON)."""
    ids = {s["name"]: s["id"] for s in snapshot["steps"]}
    out = {k: v for k, v in message.items() if k != "expect"}     # the scenario's, not the message's
    for field_ in ("step", "target", "first", "last"):
        if isinstance(out.get(field_), str) and out[field_] in ids:
            out[field_] = ids[out[field_]]
    if isinstance(out.get("remove"), (list, tuple)):
        out["remove"] = [ids.get(n, n) for n in out["remove"]]
    if out["type"] != "Run" and out["type"] in _CHANGES:
        out["version"] = snapshot["version"]
    return out


_CHANGES = {"SetExpression", "AddStep", "RemoveStep", "RenameStep", "MoveStep", "SetNotes",
            "DefineResource", "Undo", "Redo", "Clear", "Refresh", "SetCell", "SetSection",
            "RemoveSection", "RenameSection", "Restart"}

#: replies a scenario records (with every one refused): what the app must say the same way
_RECORDED = {"SnapshotOf", "CheckedProposal", "Sheet", "Refused"}


def reply_said(reply: Mapping[str, Any], snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """A reply as a scenario records it, steps by name (ids are a kernel's
    own): a refusal's conditions; a snapshot's steps (name, as written) and
    sections; a proposal's order, ok, problems and each step's status; a
    sheet's summaries."""
    names = {s["id"]: s["name"] for s in snapshot["steps"]}
    t = reply["type"]
    if t == "Refused":
        return {"type": t, "conditions": [p["condition"] for p in reply["problems"]]}
    if t == "SnapshotOf":
        return {"type": t, "steps": [[s["name"], s["written"]] for s in reply["steps"]],
                "sections": [{"name": x["name"], "steps": [names.get(i, i) for i in x["steps"]],
                              "status": x["status"]} for x in reply["sections"]]}
    if t == "CheckedProposal":
        return {"type": t, "ok": reply["ok"], "order": list(reply["order"]),
                "problems": [p["condition"] for p in reply["problems"]],
                "steps": {x["name"]: x["status"]["word"] for x in reply["steps"]}}
    if t == "Sheet":
        return {"type": t, "summaries": [[x["row"], x["column"], x["cell_type"], x["summary"]]
                                         for x in reply["summaries"]]}
    return {"type": t}


def play(name: str) -> dict[str, dict[str, dict[str, Any]]]:
    """Scenario *name* played in core, through ``k.handle``: after each
    stage, each step as ``observe`` gives it, and ``calls``, the tool calls
    the stage made for it (from its runs: a reused cell makes none). A
    message refused raises, saying why: a scenario is written to be done."""
    import shutil
    import tempfile

    from ..engine import Kernel
    sc = scenario(name)
    given = dict(tools=list(sc.tools), resources=list(sc.types), loaded=sc.loaded() if sc.loaded else None)
    folder = tempfile.mkdtemp(prefix="scenario-") + "/wf" if sc.kept else None
    k = Kernel(**given, folder=folder) if folder else Kernel(**given)
    out = {}
    try:
        for label, messages in sc.stages:
            seen = max((r.serial for r in k.store.all()), default=0)
            replies = []
            for m in messages:
                if m["type"] == "Reload":                    # closed, opened again from its folder (D76)
                    k.flush()
                    k = Kernel.open(folder, **given)
                    continue
                snap = k.handle({"type": "Snapshot"})
                reply = k.handle(addressed(m, snap))
                if (reply["type"] == "Refused") != (m.get("expect") == "Refused"):
                    raise ValueError(f"{name}, {label}: {m['type']} gave {reply['type']}: "
                                     f"{reply.get('problems', '')}")
                if reply["type"] in _RECORDED:
                    replies.append(reply_said(reply, snap))
            w = k.workflow
            stage: dict = {}
            for n in w.steps:
                made = [r for r in k.store.all() if r.identity == w[n].identity and r.serial > seen
                        and r.copy_of is None]               # a rename's copy is no call (D46)
                stage[n] = {**observe(w, n), "calls": sum(r.calls or 0 for r in made)}
            if replies:
                stage["_replies"] = replies
            out[label] = stage
    finally:
        if folder:
            k.flush()
            shutil.rmtree(folder.rsplit("/", 1)[0], ignore_errors=True)
    return out


def compare_scenario(name: str, got: Mapping[str, Mapping[str, Mapping[str, Any]]]) -> list[str]:
    """What's wrong with *got* (stage -> step -> {status, columns, rows,
    calls?}) against scenario *name*'s record: one line per difference. A
    layer that can't count calls (the app's grid) leaves ``calls`` out."""
    wrong = []
    for label, want in scenario(name).expected.items():
        g = got.get(label)
        if g is None:
            wrong.append(f"{label}: missing")
            continue
        for n, w in want.items():
            if n == "_replies":                              # a layer that collects replies compares them
                if "_replies" in g and g["_replies"] != w:
                    wrong.append(f"{label}: replies {g['_replies']!r}, should be {w!r}")
                continue
            if n not in g:
                wrong.append(f"{label}: {n} missing")
                continue
            for part in ("status", "columns", "calls"):
                if part == "calls" and "calls" not in g[n]:
                    continue
                if g[n].get(part) != w[part]:
                    wrong.append(f"{label}: {n} {part} {g[n].get(part)!r}, should be {w[part]!r}")
            if [_plain_row(r) for r in g[n].get("rows", [])] != w["rows"]:
                wrong.append(f"{label}: {n} rows {g[n].get('rows')!r}, should be {w['rows']!r}")
    return wrong


def _plain_row(row: Any) -> Any:
    return plain(row)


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
    """Example *name* as a saved workflow (``format_version`` 2, ``"core":
    "2.0"``: written in core 2.0's syntax, D71): each step's
    name and expression text, and the resources it defines (``resources``,
    by name: ``{"source": "defined", "type", "settings"}``, or for a
    ready-made one ``{"source": "loaded", "type", "overrides"}``), and its
    sections (``sections``: by name, each its steps' names in order), made
    from the Python."""
    return _saved(get(name), open(name).workflow)


def _saved(example: Any, w: Any) -> dict[str, Any]:
    """*w*, example *example*'s workflow as it is now, saved as ``saved`` says."""
    doc = {"format_version": FORMAT, "core": CORE, "id": example.name, "name": example.title,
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
    if w.sections:                                      # by name, each its steps in order (the app's A1)
        doc["sections"] = {s: list(section.steps) for s, section in w.sections.items()}
    return doc


def from_saved(doc: Mapping[str, Any], tools: Any = (), types: Any = (), loaded: Any = None):
    """A new kernel from a saved workflow (what ``saved`` writes): its
    resources defined, then each step assigned from its text, then its
    sections, nothing run."""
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
    for s, members in (doc.get("sections") or {}).items():     # first to last (the app's A1)
        w.section(s, first=members[0], last=members[-1])
    return k


# ── what a step gives ───────────────────────────────────────────────────────

def plain(value: Any) -> Any:
    """A value as JSON carries it, so any layer can compare it: the wire's
    own conversion (canonical/messages.py ``jsonable``), one for both."""
    from ..canonical.messages import jsonable
    return jsonable(value)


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
