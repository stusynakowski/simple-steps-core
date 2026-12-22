"""Big cells on disk, a handle in memory (D74; object-model §18 OS4, OS5,
OS8; the data manager's ``inline``; owner, 2026-12-22: "for big cells like
images or videos we write [to disk] the raw data but keep all of the
necessary info to retrieve it in memory during the session").

In a kernel kept in a folder, a run's big cells are each written once to the
folder's ``media/``, named by their content, and the cell holds a ``Stored``:
its file, its kind, the value's type, its cell type and summary, how JSON
describes it, and its version text. **A handle is never what a tool gets**:
the value is read from its file when a call is made (``loaded``), and when a
cell's value is asked for; a summary, a type, a version need no file. Until
the background writer has written its file, a handle keeps its value.

Big: an image, a chart, or any other value over ``inline`` bytes (1 MB by
default, a kernel setting) that can be kept without pickle (an array, text,
bytes, a list or dict JSON gives back as it was). What can't be kept so
stays in memory, as before.
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from typing import Any

#: a value over this many bytes is a big cell (D74; ``Kernel(inline=…)``)
INLINE = 1_000_000


class Stored:
    """A big cell's value, on disk: what the cell holds instead of it."""

    __slots__ = ("file", "kind", "type_name", "cell_type", "summary", "described", "version_text",
                 "root", "_value")

    def __init__(self, file: str, kind: str, type_name: str, cell_type: str | None, summary: str | None,
                 described: Any, version_text: str, root: Path | None, value: Any = None) -> None:
        self.file, self.kind, self.type_name = file, kind, type_name
        self.cell_type, self.summary = cell_type, summary
        self.described, self.version_text = described, version_text
        self.root, self._value = root, value

    @property
    def path(self) -> Path:
        return Path(self.root) / "media" / self.file

    @property
    def written(self) -> bool:
        return self._value is None

    def load(self) -> Any:
        """The value: kept until its file is written, then read from it."""
        value = self._value
        if value is not None:
            return value
        return decode(self.kind, self.path.read_bytes())

    def raw(self) -> bytes:
        """Its file's bytes (written or not yet)."""
        value = self._value
        return encode(self.kind, value) if value is not None else self.path.read_bytes()

    def write(self) -> None:
        """Its file written (once: the name is its content), then its value let go."""
        value = self._value
        if value is None:
            return
        if not self.path.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_bytes(encode(self.kind, value))
            tmp.replace(self.path)
        self._value = None

    @property
    def value_type(self) -> type:
        """The type of the value it stands for, without reading it."""
        import importlib
        module, _, name = self.type_name.rpartition(".")
        try:
            return getattr(importlib.import_module(module or "builtins"), name)
        except (ImportError, AttributeError):
            return object

    def meta(self) -> dict:
        return {"file": self.file, "kind": self.kind, "type": self.type_name, "cell_type": self.cell_type,
                "summary": self.summary, "described": self.described, "version": self.version_text}

    @classmethod
    def of_meta(cls, m: dict, root: Path) -> "Stored":
        return cls(m["file"], m["kind"], m["type"], m.get("cell_type"), m.get("summary"), m.get("described"),
                   m["version"], root)

    def __repr__(self) -> str:
        return f"Stored({self.summary or self.kind})"

    def __eq__(self, other: Any) -> bool:
        return isinstance(other, Stored) and other.version_text == self.version_text

    def __hash__(self) -> int:
        return hash(self.version_text)


# ── what's big, and how it's kept ───────────────────────────────────────────

def version_text(value: Any) -> str:
    """A cell's value as its table's version reads it: an array by its
    content (its repr leaves out the middle of a big one), a handle as the
    value it stands for, anything else by its repr."""
    if isinstance(value, Stored):
        return value.version_text
    if _is_array(value):
        return f"ndarray {value.dtype} {value.shape} {hashlib.sha256(value.tobytes()).hexdigest()}"
    kind = _kind(value)
    if kind == "png":                               # its repr names where it is in memory
        return f"image {value.mode} {value.size} {hashlib.sha256(value.tobytes()).hexdigest()}"
    if kind == "plotly":
        return f"figure {hashlib.sha256(value.to_json().encode()).hexdigest()}"
    return repr(value)


def _is_array(value: Any) -> bool:
    import sys
    np = sys.modules.get("numpy")
    return np is not None and isinstance(value, np.ndarray) and value.dtype.kind not in "OV"


def _kind(value: Any) -> str | None:
    """How *value* is kept on its own, without pickle; None when it can't be."""
    if _is_array(value):
        return "npy"
    module = type(value).__module__
    if module.startswith("PIL.") and hasattr(value, "save") and hasattr(value, "mode"):
        return "png"
    if module.startswith("plotly.") and hasattr(value, "to_json"):
        return "plotly"
    if isinstance(value, str):
        return "txt"
    if isinstance(value, bytes):
        return "bin"
    if type(value) in (list, dict):
        return "json"
    return None


def _size(value: Any, kind: str) -> int:
    if kind == "npy":
        return int(value.nbytes)
    if kind == "png":
        return value.width * value.height * len(value.getbands())
    if kind == "plotly":
        return len(value.to_json())
    if kind in ("txt", "bin"):
        return len(value)
    import sys
    return sys.getsizeof(value) + sum(sys.getsizeof(v) for v in (value.values() if isinstance(value, dict)
                                                               else value))


def encode(kind: str, value: Any) -> bytes:
    if kind == "npy":
        import numpy as np
        buf = io.BytesIO()
        np.save(buf, value, allow_pickle=False)
        return buf.getvalue()
    if kind == "png":
        buf = io.BytesIO()
        value.save(buf, format="PNG")
        return buf.getvalue()
    if kind == "plotly":
        return value.to_json().encode()
    if kind == "txt":
        return value.encode()
    if kind == "bin":
        return value
    text = json.dumps(value, allow_nan=False)
    if json.loads(text) != value:                   # only what JSON gives back as it was
        raise ValueError("not plain JSON")
    return text.encode()


def decode(kind: str, data: bytes) -> Any:
    if kind == "npy":
        import numpy as np
        array = np.load(io.BytesIO(data), allow_pickle=False)
        array.setflags(write=False)                 # handed out read-only (OS4)
        return array
    if kind == "png":
        from PIL import Image
        image = Image.open(io.BytesIO(data))
        image.load()
        return image
    if kind == "plotly":
        import plotly.io as pio
        return pio.from_json(data.decode())
    if kind == "txt":
        return data.decode()
    if kind == "bin":
        return data
    return json.loads(data.decode())


def big(value: Any, inline: int, summarize: Any, root: Path) -> Stored | None:
    """*value* as a handle when it's a big cell (an image or a chart, or over
    *inline* bytes, and keepable without pickle); None to keep it as it is.
    *summarize*: a value → (its cell type, its summary), the kernel's."""
    if value is None or isinstance(value, Stored):
        return None
    kind = _kind(value)
    if kind is None:
        return None
    cell_type, summary = summarize(value)
    if not (cell_type in ("image", "chart") or _size(value, kind) > inline):
        return None
    try:
        if kind == "json" and _size(value, kind) > inline:
            encode(kind, value)                     # keepable? (checked once, here)
        text = version_text(value)
    except Exception:
        return None
    digest = hashlib.sha256((kind + " " + text).encode()).hexdigest()[:32]
    from .messages import jsonable
    ext = {"npy": ".npy", "png": ".png", "plotly": ".json", "json": ".json", "txt": ".txt", "bin": ".bin"}[kind]
    t = type(value)
    return Stored(digest + ext, kind, f"{t.__module__}.{t.__qualname__}", cell_type, summary,
                  jsonable(value), text, root, value)


def loaded(value: Any) -> Any:
    """*value* as a tool gets it: every handle in it read (a frame only where
    a column holds one), the rest as it is."""
    if isinstance(value, Stored):
        return value.load()
    if isinstance(value, list):
        return [loaded(v) for v in value]
    if isinstance(value, tuple) and not hasattr(type(value), "_fields"):
        return tuple(loaded(v) for v in value)
    if isinstance(value, dict):
        return {k: loaded(v) for k, v in value.items()}
    if hasattr(value, "columns") and hasattr(value, "iloc"):          # a frame
        out = None
        for i in range(value.shape[1]):
            column = value.iloc[:, i]
            if column.dtype == object and any(isinstance(v, Stored) for v in column):
                import pandas as pd
                out = value.copy() if out is None else out
                out.isetitem(i, pd.Series([loaded(v) for v in column], index=value.index, dtype=object))
        return value if out is None else out
    return value


def spill(table: Any, inline: int, summarize: Any, root: Path) -> tuple[Any, dict]:
    """*table* with its big cells as handles (the same table when it has
    none), and each handle by the ``id`` of the value it stands for."""
    import dataclasses

    import pandas as pd
    frame, out, made = table.data, None, {}
    for i in range(frame.shape[1]):
        column = frame.iloc[:, i]
        if column.dtype != object:
            continue
        values = []
        for v in column:
            h = made.get(id(v)) or big(v, inline, summarize, root)
            if h is not None:
                made[id(v)] = h
            values.append(h or v)
        if any(a is not b for a, b in zip(values, column)):
            out = frame.copy() if out is None else out
            out.isetitem(i, pd.Series(values, index=frame.index, dtype=object))
    return (table if out is None else dataclasses.replace(table, data=out)), made
