"""Saving a session as a folder, and loading it (saving.md's promises, on
the new core).

    patients.simple-steps/
      workflow.json             the steps in order: each one's kind, table id,
                                expression (its canonical text) and the picks
                                in it held by identity; the store's outputs
      report.json               what couldn't be kept exactly, and why
      tables/<table>-<n>/       one folder per table (a data step's, an output's)
        table.parquet           its data, typed; a column Parquet can't keep
                                exactly as tagged JSON (each value names its type)
        meta.json               its ids, its key, its state table, its lineage
        files/<hash>.npy        the numpy arrays its cells hold

**A save is exact, or says where it isn't**: every table is read back and
compared, column by column; a column typed Parquet can't keep exactly is
kept as tagged JSON; a value neither can keep (an object of a class core
doesn't know) is reported, and its table isn't saved: a data step's cells
load ``invalid`` with the reason, an output isn't kept (its step loads stale
and re-runs: what isn't saved can be re-made). **Loading runs nothing**: it
reads files, never imports or unpickles; tools come from the catalog given.
"""

from __future__ import annotations

import base64
import datetime
import decimal
import hashlib
import io
import json
import math
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .components import Expression, Pick, Tool
from .conditions import Problem
from .table import CellId, CellState, Held, Lineage, Table
from .types import GAP, is_gap

FORMAT = 1


class CantKeep(Exception):
    pass


# ── tagged JSON: each value names its type ─────────────────────────────────

def tag(v: Any, files: dict[str, bytes]) -> Any:
    from .stored import Stored
    if isinstance(v, Stored):                          # a big cell (D74): its file is in media/
        return {"t": "stored", "v": v.meta()}
    if v is GAP:
        return {"t": "gap"}
    if v is None:
        return None
    if isinstance(v, np.generic):
        v = v.item()
    if isinstance(v, bool):
        return {"t": "bool", "v": v}
    if isinstance(v, int):
        return {"t": "int", "v": str(v)}
    if isinstance(v, float):
        return {"t": "float", "v": repr(v)}
    if isinstance(v, str):
        return {"t": "str", "v": v}
    if isinstance(v, decimal.Decimal):
        return {"t": "decimal", "v": str(v)}
    if isinstance(v, bytes):
        return {"t": "bytes", "v": base64.b64encode(v).decode()}
    if isinstance(v, pd.Timestamp):
        return {"t": "timestamp", "v": v.isoformat()}
    if isinstance(v, datetime.datetime):
        return {"t": "datetime", "v": v.isoformat()}
    if isinstance(v, datetime.date):
        return {"t": "date", "v": v.isoformat()}
    if isinstance(v, datetime.timedelta):
        return {"t": "timedelta", "v": v.total_seconds()}
    if isinstance(v, list):
        return {"t": "list", "v": [tag(x, files) for x in v]}
    if isinstance(v, tuple) and not hasattr(type(v), "_fields"):
        return {"t": "tuple", "v": [tag(x, files) for x in v]}
    if isinstance(v, dict) and type(v) is dict:
        return {"t": "dict", "v": [[tag(k, files), tag(x, files)] for k, x in v.items()]}
    if isinstance(v, np.ndarray):
        if v.dtype == object:
            raise CantKeep("a numpy array of objects can't be kept without pickle")
        buf = io.BytesIO()
        np.save(buf, v, allow_pickle=False)
        data = buf.getvalue()
        name = hashlib.sha256(data).hexdigest()[:32] + ".npy"
        files[name] = data
        return {"t": "npy", "v": name}
    if isinstance(v, (pd.DataFrame, pd.Series)):          # a table in a cell (owner, 2026-12-22: cell())
        frame = v.to_frame(name="__series__") if isinstance(v, pd.Series) else v
        buf = io.BytesIO()
        try:
            frame.to_parquet(buf)
        except Exception as e:
            raise CantKeep(f"a {type(v).__name__} in a cell can't be kept: {e}") from None
        data = buf.getvalue()
        name = hashlib.sha256(data).hexdigest()[:32] + ".parquet"
        files[name] = data
        if isinstance(v, pd.Series):
            return {"t": "series", "v": name, "name": v.name if isinstance(v.name, str) else None}
        return {"t": "frame", "v": name}
    raise CantKeep(f"a {type(v).__name__} can't be kept (give it a way to be saved, or re-run)")


def untag(v: Any, folder: Path) -> Any:
    if v is None:
        return None
    t, x = v["t"], v.get("v")
    if t == "gap":
        return GAP
    if t == "bool":
        return bool(x)
    if t == "int":
        return int(x)
    if t == "float":
        return float(x)
    if t == "str":
        return x
    if t == "decimal":
        return decimal.Decimal(x)
    if t == "bytes":
        return base64.b64decode(x)
    if t == "timestamp":
        return pd.Timestamp(x)
    if t == "datetime":
        return datetime.datetime.fromisoformat(x)
    if t == "date":
        return datetime.date.fromisoformat(x)
    if t == "timedelta":
        return datetime.timedelta(seconds=x)
    if t == "list":
        return [untag(y, folder) for y in x]
    if t == "tuple":
        return tuple(untag(y, folder) for y in x)
    if t == "dict":
        return {untag(k, folder): untag(y, folder) for k, y in x}
    if t == "npy":
        return np.load(folder / "files" / x, allow_pickle=False)
    if t == "frame":
        return pd.read_parquet(folder / "files" / x)
    if t == "series":
        return pd.read_parquet(folder / "files" / x)["__series__"].rename(v.get("name"))
    if t == "stored":                                   # a big cell (D74): its file in the folder's media/
        from .stored import Stored
        return Stored.of_meta(x, folder.parent.parent)
    raise ValueError(f"unknown tag {t!r}")


def _plain(v: Any) -> Any:
    """For JSON: tuples as lists, recursively (they're put back on load)."""
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, float) and not math.isfinite(v):
        return repr(v)
    return v


def _tuples(v: Any) -> Any:
    if isinstance(v, list):
        return tuple(_tuples(x) for x in v)
    return v


# ── a table ─────────────────────────────────────────────────────────────────

def _same(a: pd.Series, b: pd.Series) -> bool:
    if str(a.dtype) != str(b.dtype) or len(a) != len(b):
        return False
    for x, y in zip(a.tolist(), b.tolist()):
        if is_gap(x) != is_gap(y) or (x is GAP) != (y is GAP):
            return False
        if is_gap(x):
            if (x is None) != (y is None) and not (isinstance(x, float) and isinstance(y, float)):
                return False
            continue
        if type(x) is not type(y):
            return False
        if isinstance(x, np.ndarray):
            if not (isinstance(y, np.ndarray) and x.dtype == y.dtype and x.shape == y.shape
                    and np.array_equal(x, y, equal_nan=x.dtype.kind in "fc")):
                return False
        elif repr(x) != repr(y):
            return False
    return True


def write_table(t: Table, folder: Path) -> list[str]:
    """*t* into *folder*, checked by reading it back; what couldn't be kept,
    and why (then nothing is written: the caller decides what it means)."""
    folder.mkdir(parents=True, exist_ok=True)
    frame = t.data.copy()
    frame.index = pd.Index(list(t.row_ids), name="__row_id__")
    from .stored import Stored
    root = folder.parent.parent                         # <root>/tables/<this>
    media = sorted({v.file for col in frame.columns if frame[col].dtype == object
                    for v in frame[col].tolist() if isinstance(v, Stored)})
    for col in frame.columns:                           # each big cell's file in root/media (D74)
        if frame[col].dtype != object:
            continue
        for v in frame[col].tolist():
            if not isinstance(v, Stored):
                continue
            if v.root is not None and Path(v.root).resolve() == root.resolve():
                v.write()                                # its own folder: written now, its value let go
            elif not (root / "media" / v.file).exists():
                (root / "media").mkdir(parents=True, exist_ok=True)
                (root / "media" / v.file).write_bytes(v.raw())
    tagged: list[str] = []
    files: dict[str, bytes] = {}
    out = pd.DataFrame(index=frame.index)
    for name in frame.columns:
        col = frame[name]
        try:
            pa.Table.from_pandas(col.to_frame(), preserve_index=True)
            back = _arrow_roundtrip(col.to_frame())[name]
            if _same(col.reset_index(drop=True), back.reset_index(drop=True)):
                out[name] = col
                continue
        except (pa.ArrowException, TypeError, ValueError, OverflowError):
            pass
        try:
            out[name] = pd.Series([json.dumps(tag(v, files)) for v in col.tolist()],
                                  index=frame.index, dtype=object)
            tagged.append(name)
        except CantKeep as e:
            return [f"column {name!r}: {e}"]
    pq.write_table(pa.Table.from_pandas(out, preserve_index=True), folder / "table.parquet")
    if files:
        (folder / "files").mkdir(exist_ok=True)
        for fname, data in files.items():
            (folder / "files" / fname).write_bytes(data)
    meta = {
        "format": FORMAT, "id": t.id, "column_ids": list(t.column_ids), "names": list(t.names),
        "tagged": tagged, "key": t.key, "next_row": t.next_row, "next_column": t.next_column,
        "replaced": t.replaced,
        "states": [[c.row, c.column, s.state, s.reason, [[x.table, x.row, x.column] for x in s.came_from]]
                   for c, s in t.states.items()],
        "lineage": _lineage_json(t.lineage),
        "media": media,
    }
    (folder / "meta.json").write_text(json.dumps(meta))
    back = read_table(folder)
    from .kernel import data_version
    if data_version(back) != data_version(t):                 # core checks, never assumes
        return ["read back, it differs from what was saved"]
    return []


def _arrow_roundtrip(frame: pd.DataFrame) -> pd.DataFrame:
    buf = io.BytesIO()
    pq.write_table(pa.Table.from_pandas(frame, preserve_index=True), buf)
    return pq.read_table(io.BytesIO(buf.getvalue())).to_pandas()


def read_table(folder: Path) -> Table:
    meta = json.loads((folder / "meta.json").read_text())
    frame = pq.read_table(folder / "table.parquet").to_pandas()
    for name in meta["tagged"]:
        frame[name] = pd.Series([untag(json.loads(v), folder) for v in frame[name].tolist()],
                                index=frame.index, dtype=object)
    frame = frame[meta["names"]]
    frame.index = pd.Index([int(i) for i in frame.index], dtype="int64")
    states = {CellId(meta["id"], r, c): CellState(s, reason, tuple(CellId(*x) for x in came))
              for r, c, s, reason, came in meta["states"]}
    return Table(meta["id"], frame, tuple(meta["column_ids"]), MappingProxyType(states), meta["key"],
                 meta["next_row"], meta["next_column"], meta["replaced"], _lineage_of(meta["lineage"]))


def _lineage_json(lin: Lineage | None) -> Any:
    if lin is None:
        return None
    return {
        "columns": [[cid, [[t, c, _plain(s)] for t, c, s in srcs]] for cid, srcs in lin.columns.items()],
        "rows": [[a, b] for a, b in lin.rows.items()],
        "groups": {g: [[a, b] for a, b in m.items()] for g, m in lin.groups.items()},
        "group_rows": {g: _plain(rs) for g, rs in lin.group_rows.items()},
        "all_rows": {t: list(rs) for t, rs in lin.all_rows.items()},
        "keys": [[r, json.dumps(tag(_untuple_key(k), {}))] for r, k in lin.keys.items()],
        "rows_of": lin.rows_of,
        "sides": [[t, [[a, b] for a, b in m.items()]] for t, m in lin.sides],
        "lookups": {n: [[a, list(rs)] for a, rs in m.items()] for n, m in lin.lookups.items()},
    }


def _untuple_key(k: Any) -> Any:
    return k                                    # a row key: tuples, kept by tagged JSON


def _lineage_of(j: Any) -> Lineage | None:
    if j is None:
        return None

    def scope(s: Any) -> Any:
        return tuple(s) if isinstance(s, list) else s

    return Lineage(
        columns=MappingProxyType({cid: tuple((t, c, scope(s)) for t, c, s in srcs) for cid, srcs in j["columns"]}),
        rows=MappingProxyType({a: b for a, b in j["rows"]}),
        groups=MappingProxyType({g: MappingProxyType({a: b for a, b in m}) for g, m in j["groups"].items()}),
        group_rows=MappingProxyType({g: tuple(tuple(x) for x in rs) for g, rs in j["group_rows"].items()}),
        all_rows=MappingProxyType({t: tuple(rs) for t, rs in j["all_rows"].items()}),
        keys=MappingProxyType({r: untag(json.loads(k), Path(".")) for r, k in j["keys"]}),
        rows_of=j["rows_of"],
        sides=tuple((t, MappingProxyType({a: b for a, b in m})) for t, m in j["sides"]),
        lookups=MappingProxyType({n: MappingProxyType({a: tuple(rs) for a, rs in m})
                                  for n, m in j["lookups"].items()}))


# ── a kernel ────────────────────────────────────────────────────────────────

def save(kernel: Any, path: str | Path, known: dict | None = None, later: bool = False,
         lost: set | None = None) -> Any:
    """*kernel* into the folder *path*; the report: what couldn't be kept.
    *known* (a kernel kept in its folder, D74): each table already in it, by
    ``id`` → (the table, its folder); only new tables are written, the
    workflow file replaced whole, and a table nothing refers to removed.
    *later* (D74, in the background): the outputs aren't written here; what
    to write is returned as a job for ``finish`` (a data step is written
    now: it's small, and its loss is shown in the workflow)."""
    from .kernel import _pick_places
    from .text import _pick_text, to_text
    root = Path(path)
    root.mkdir(parents=True, exist_ok=True)
    report: list[dict] = []
    written: dict[int, str] = {}
    count = [0]
    used: dict[int, tuple] = {}

    pending: list = []                                   # (table, folder, step): written by finish
    if known is not None and lost:                       # a deferred write that failed: not there
        for key in [k for k, (_, f) in known.items() if f in lost]:
            del known[key]

    def keep(t: Table, step: str, what: str, defer: bool = False) -> str | None:
        if known is not None and id(t) in known and known[id(t)][0] is t:
            used[id(t)] = known[id(t)]
            return known[id(t)][1]
        if id(t) in written:
            return written[id(t)]
        count[0] += 1
        if known is None:
            folder = f"tables/{t.id}-{count[0]}"
        else:                                            # a name never used before in this folder
            import secrets
            folder = f"tables/{t.id}-{secrets.token_hex(6)}"
        if defer:
            pending.append((t, folder, step))
            written[id(t)] = folder
            used[id(t)] = (t, folder)
            return folder
        problems = write_table(t, root / folder)
        if problems:
            report.append({"step": step, "what": what, "reasons": problems})
            return None
        written[id(t)] = folder
        used[id(t)] = (t, folder)
        return folder

    steps = []
    for name in kernel._step_names:
        s = kernel._steps[name]
        entry: dict[str, Any] = {"name": name, "identity": s.identity, "table_id": s.table_id,
                                 "empty": s.empty}
        if s.notes:
            entry["notes"] = s.notes
        if s.data is not None and not s.empty:
            entry["data"] = keep(s.data, name, "its data")
            if entry["data"] is None:
                entry["data_lost"] = True
            elif s.source != "inline":                   # D16: now in a file, the step reads it
                s.source = f"{entry['data']}/table.parquet"
            entry["source"] = s.source
        if s.written is not None:                 # what it holds as written
            entry["as_written"] = s.written
        if s.refused is not None:                 # D52: kept as written, read again on load
            entry["refused"] = s.refused[0]
        if s.provisional is not None:             # what was written: opened again once known (D12, D17)
            from .surface import surface_text
            entry["written"] = surface_text(s.provisional)
            if s.waits_for is not None:
                entry["waits_for"] = s.waits_for
        if s.expression is not None:
            entry["expression"] = to_text(s.expression)
            entry["held"] = [[_plain(where), _pick_text(h.pick), h.table, _plain(h.row_ids),
                              _plain(h.numbers), _plain(h.column_ids), h.replaced, _plain(h.condition_columns)]
                             for where, h in s.held.items()]
        steps.append(entry)
    records = []
    named = {s.identity: n for n, s in kernel._steps.items()}
    for r in kernel.store.all():
        name = named.get(r.identity, r.identity)      # a removed step's runs: by its identity
        if True:
            folder = keep(r.output, name, "an output", defer=later)
            if folder is None:
                continue                         # not kept: the step re-runs (promise 4)
            records.append({"run_key": r.run_key, "identity": r.identity, "version": r.version,
                            "copy_of": r.copy_of, "at": r.at, "took": r.took, "serial": r.serial,
                            "calls": r.calls,
                            "spec_id": r.spec_id, "tool": r.tool,
                            "inputs": _plain(r.inputs), "output": folder, "warnings": list(r.warnings),
                            "problems": [[p.condition, p.message, p.fix] for p in r.problems],
                            "cancelled": r.cancelled})
    from .resources import Env
    specs = [{"name": sp.name, "type": sp.type_name,       # a secret by its name only (D6, D30)
              "settings": {k: ({"env": v.name} if isinstance(v, Env) else v) for k, v in sp.settings}}
             for sp in kernel.workflow._specs.values()]
    workflow = {"format": FORMAT, "next_table": kernel._next_table,
                "next_identity": kernel.workflow._next_identity, "steps": steps, "records": records,
                # the runs each step hides (undone or cleared), by identity; the undo chain
                # itself is the session's, not saved
                "hidden": {i: sorted(s) for i, s in kernel._hidden.items() if s},
                "resources": sorted(kernel.resources), "specs": specs,
                "changes": kernel.workflow._changes,
                "sections": kernel.workflow._ordered_sections(),
                # its history (D35): every change, in order, with who made it
                "version": kernel.workflow.version,
                "log": [{"version": e.version, "kind": e.kind, "step": e.step, "written": e.written,
                         "canonical": e.canonical, "said": list(e.said),
                         "problems": [list(p) for p in e.problems], "by": e.by, "at": e.at,
                         "identity": e.identity}
                        for e in kernel.workflow._log],
                "notes": kernel.workflow.notes}
    # a data step that couldn't be kept: its table saved with those cells invalid
    for entry in steps:
        if entry.pop("data_lost", False):
            s = kernel._steps[entry["name"]]
            entry["data"] = _save_invalid(s.data, root, entry["name"], report, count)
    drop: set = set()
    if known is not None:                                # what it refers to now; what it no longer does
        before = {f for _, f in known.values()}
        known.clear()
        known.update(used)
        drop = before - {f for _, f in used.values()} - {e["data"] for e in steps if e.get("data")}
    job = (root, workflow, report, pending, drop, known is not None and not later)
    if later:
        return job
    finish(job)
    return report


def finish(job: tuple, lost_out: set | None = None) -> list[dict]:
    """A save's last part (D74: on the kernel's writer, in order): the
    outputs it deferred written, then the report and the workflow file
    (last: it names the tables), then, kept in its folder, every table it
    doesn't name removed. An output that can't be kept is left out of the
    file, said in the report: its step re-runs (promise 4)."""
    root, workflow, report, pending, drop, scan = job
    lost = set()
    for t, folder, step in pending:
        problems = write_table(t, root / folder)
        if problems:
            report.append({"step": step, "what": "an output", "reasons": problems})
            lost.add(folder)
    if lost:
        workflow = {**workflow, "records": [r for r in workflow["records"] if r["output"] not in lost]}
        if lost_out is not None:
            lost_out |= lost
    _replace(root / "report.json", json.dumps(report, indent=1))
    _replace(root / "workflow.json", json.dumps(workflow, indent=1))
    import shutil
    for folder in drop | lost:                           # what this save no longer refers to
        shutil.rmtree(root / folder, ignore_errors=True)
    if scan:                                             # nothing else in flight: anything left over
        named = {r["output"] for r in workflow["records"]} | \
                {e["data"] for e in workflow["steps"] if e.get("data")}
        for folder in (root / "tables").glob("*") if (root / "tables").exists() else ():
            if f"tables/{folder.name}" not in named:
                shutil.rmtree(folder, ignore_errors=True)
        used = set()                                     # big cells' files no table names (D74)
        for meta in (root / "tables").glob("*/meta.json") if (root / "tables").exists() else ():
            used |= set(json.loads(meta.read_text()).get("media", ()))
        for f in (root / "media").glob("*") if (root / "media").exists() else ():
            if f.name not in used:
                f.unlink(missing_ok=True)
    return report


def _replace(path: Path, text: str) -> None:
    """*path*'s text, replaced whole: a reader sees the old file or the new one, never half."""
    import os
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def _save_invalid(t: Table, root: Path, step: str, report: list, count: list) -> str | None:
    """A data step's table with the columns that couldn't be kept made invalid
    cells, saying why: its data can't be re-made, so the loss is shown."""
    files: dict[str, bytes] = {}
    data = t.data.copy()
    states = dict(t.states)
    for name in t.names:
        try:
            for v in data[name].tolist():
                tag(v, files)
        except CantKeep as e:
            cid = t.column_id(name)
            data[name] = pd.Series([None] * len(data), index=data.index, dtype=object)
            for r in t.row_ids:
                states[CellId(t.id, r, cid)] = CellState("invalid", f"couldn't be saved: {e}")
    lost = Table(t.id, data, t.column_ids, MappingProxyType(states), t.key, t.next_row,
                 t.next_column, t.replaced, t.lineage)
    count[0] += 1
    folder = f"tables/{t.id}-{count[0]}"
    problems = write_table(lost, root / folder)
    return None if problems else folder


def load(path: str | Path, tools: Iterable[Tool | Callable] = (),
         resources: Mapping[str, Any] | None = None, resource_types: Iterable[type] = (),
         loaded: Any = None) -> Any:
    """The kernel saved in the folder *path*: its tools from *tools* (the
    catalog: nothing is imported), its resources from *resources*. Runs
    nothing."""
    from .kernel import Kernel
    from .store import MemoryStore, Record
    from .text import from_text
    root = Path(path)
    w = json.loads((root / "workflow.json").read_text())
    if w.get("format") != FORMAT:
        raise ValueError(f"this folder's format is {w.get('format')!r}; this core reads {FORMAT}")
    from .resources import Env, ResourceSpec
    from .workflow import Workflow
    k = Kernel(tools=tools, resources=resource_types, loaded=loaded, live=resources)
    for name, changes in w.get("changes", {}).items():  # a workflow's changes to ready-made ones
        k.workflow._changes[name] = changes
    k.workflow._sections = {s: list(ms) for s, ms in w.get("sections", {}).items()}
    k.workflow._notes = w.get("notes", "")
    from .workflow import LogEntry
    k.workflow._log = [LogEntry(e["version"], e["kind"], e["step"], e["written"], e["canonical"],
                                tuple(e["said"]), tuple(tuple(p) for p in e["problems"]), e["by"], e["at"],
                                e.get("identity"))
                       for e in w.get("log", ())]
    k.workflow.version = w.get("version", 0)
    for sp in w.get("specs", ()):                       # rebuilt from the spec when first needed (D26)
        settings = tuple((key, Env(v["env"]) if isinstance(v, dict) and set(v) == {"env"} else v)
                         for key, v in sp["settings"].items())
        k.workflow._specs[sp["name"]] = ResourceSpec(sp["name"], sp["type"], settings)
    tables: dict[str, Table] = {}

    def table(folder: str) -> Table:
        if folder not in tables:
            tables[folder] = read_table(root / folder)
        return tables[folder]

    from .kernel import _Step
    for entry in w["steps"]:
        name = entry["name"]
        if entry.get("identity"):
            step = _Step(name, entry["table_id"], notes=entry.get("notes", ""), identity=entry["identity"])
        else:                                             # saved before identities: one now
            step = k.workflow._new_step(name)
            step.table_id, step.notes = entry["table_id"], entry.get("notes", "")
        if entry["empty"]:
            step.data, step.empty = Table.of(pd.DataFrame({name: ["empty"]}), id=entry["table_id"]), True
        elif entry.get("data"):
            step.data = table(entry["data"])
            step.source = entry.get("source", f"{entry['data']}/table.parquet")
        if "written" in entry:
            from .surface import read
            step.provisional, step.waits_for = read(entry["written"], k.tools), entry.get("waits_for")
        if "expression" in entry:
            step.expression = from_text(entry["expression"], {**k.tools, **k.workflow.resource_tools()})
            for where, pick_text, tid, row_ids, numbers, column_ids, replaced, cond in entry["held"]:
                pick = from_text(f"x[mod.calls.once()](p={pick_text})", [Tool("x")]).binding("p")
                step.held[_tuples(where)] = Held(pick, tid, _tuples(row_ids), _tuples(numbers),
                                                 _tuples(column_ids), replaced, _tuples(cond) or ())
        step.written = entry.get("as_written", next(          # saved before: the log's latest
            (e["written"] for e in reversed(w.get("log", [])) if e.get("step") == name and e.get("written")
             and e.get("kind") in ("set", "insert")), None))
        k._steps[name] = step
        if "refused" in entry:                    # D52: read again; still refused, kept as written
            k.workflow._set(name, entry["refused"])
    k._next_table = w["next_table"]
    k.workflow._next_identity = max(w.get("next_identity", 0), k.workflow._next_identity)
    identity_of = {n: s.identity for n, s in k._steps.items()}
    store = MemoryStore()
    for r in w["records"]:
        identity = r.get("identity") or identity_of.get(r.get("step"), r.get("step"))
        store.put(Record(r["run_key"], identity, r["spec_id"], r["tool"], _tuples(r["inputs"]),
                         table(r["output"]), tuple(r["warnings"]),
                         tuple(Problem(*p) for p in r["problems"]), r["cancelled"],
                         version=r.get("version", 0), copy_of=r.get("copy_of"), at=r.get("at"),
                         serial=r.get("serial", 0), took=r.get("took"), calls=r.get("calls")))
    k.store = store
    k._serial = max((r.serial for r in store.all()), default=0)
    k._hidden = {i: set(s) for i, s in w.get("hidden", {}).items()}
    k._read_from = {id(t): (t, f) for f, t in tables.items()}     # what's in the folder already (D74)
    return k
