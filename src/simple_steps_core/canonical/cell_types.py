"""Cell types: what a cell holds, said in a short line (the app's M11, owner
2026-12-22: "name + summary in core"). A value richer than text or a number
(an image, a chart, a table, a dict) has a **cell type**: its name and its
**summary** (``"64×64 RGB image"``, ``"bar chart · 1 trace"``, ``"table
40×3"``), what the agent and a Python session read. Text, numbers, dates and
missing values have none. Drawing a cell (a thumbnail, the full view) is the
app's.

The types are the kernel's (no state here): ``Kernel(cell_types=[…])`` puts
yours ahead of the built-ins, ``image``, ``chart``, ``table``, ``json``,
``text``, the first that matches wins. The summaries are the app's own texts
(its ``cell_types.py``), so its grid shows the same. Pillow and Plotly are
recognized by their module names: neither is imported.
"""

from __future__ import annotations

import dataclasses
import datetime as _dt
import decimal
from dataclasses import dataclass
from typing import Any, Callable

#: a collection this short is shown in full; a longer one as a count
SHORT = 60


@dataclass(frozen=True)
class CellType:
    """One kind of value: its *name*, how it's recognized (*matches*), and its
    *summary*, a short line."""

    name: str
    matches: Callable[[Any], bool]
    summary: Callable[[Any], str]


def is_plain(value: Any) -> bool:
    """Text, numbers, dates, None and missing values: no cell type."""
    import numpy as np
    import pandas as pd
    return (value is None or value is pd.NaT or value is pd.NA
            or isinstance(value, (str, bool, int, float, np.generic, _dt.date, _dt.time, _dt.timedelta,
                                  decimal.Decimal, pd.Timestamp, pd.Timedelta)))


def type_of(value: Any, types: tuple) -> CellType | None:
    """The first of *types* that matches *value*; None for a plain value."""
    if is_plain(value):
        return None
    for t in types:
        try:
            if t.matches(value):
                return t
        except Exception:                                # a type that can't tell: not it
            continue
    return None


def summary_of(value: Any, types: tuple) -> tuple[str | None, str | None]:
    """*value*'s cell type's name and its summary; (None, None) when plain.
    A summary that fails says so, never raises."""
    if type(value).__name__ == "Stored":                 # a big cell on disk (D74): said without reading
        return value.cell_type, value.summary
    t = type_of(value, types)
    if t is None:
        return None, None
    try:
        return t.name, str(t.summary(value))
    except Exception as e:
        return t.name, f"<{type(value).__name__}: {e}>"


# ── the built-ins ───────────────────────────────────────────────────────────

def _is_image_array(value: Any) -> bool:
    """A uint8 array shaped like an image: H×W (grey), H×W×3 (RGB), H×W×4 (RGBA)."""
    import numpy as np
    if not isinstance(value, np.ndarray) or value.dtype != np.uint8:
        return False
    if value.ndim == 2:
        return min(value.shape) >= 8                     # a tiny 2-D byte array is data, not a picture
    return value.ndim == 3 and value.shape[2] in (3, 4) and min(value.shape[:2]) >= 1


def _is_pil_image(value: Any) -> bool:
    return type(value).__module__.startswith("PIL.") and hasattr(value, "size") and hasattr(value, "save")


def _image_summary(value: Any) -> str:
    import numpy as np
    if isinstance(value, np.ndarray):
        width, height = int(value.shape[1]), int(value.shape[0])
        mode = {2: "grey"}.get(value.ndim) or ("RGB" if value.shape[2] == 3 else "RGBA")
        return f"{width}×{height} {mode} image"
    width, height = (int(v) for v in value.size)
    fmt = f" {value.format}" if getattr(value, "format", None) else ""
    return f"{width}×{height}{fmt} {value.mode} image"


def _is_chart(value: Any) -> bool:
    return type(value).__module__.startswith("plotly.") and hasattr(value, "to_json") and hasattr(value, "data")


def _chart_summary(value: Any) -> str:
    kinds = sorted({getattr(trace, "type", None) or "trace" for trace in value.data})
    n = len(value.data)
    title = getattr(getattr(value.layout, "title", None), "text", None)
    what = f"{' + '.join(kinds)} chart" if kinds else "empty chart"
    return f"{what} · {n} trace{'' if n == 1 else 's'}" + (f" · {title}" if title else "")


def _is_table(value: Any) -> bool:
    import pandas as pd
    return isinstance(value, pd.DataFrame)


def _is_json_like(value: Any) -> bool:
    import numpy as np
    return (isinstance(value, (dict, list, tuple, set, frozenset, np.ndarray)) or hasattr(value, "model_dump")
            or (dataclasses.is_dataclass(value) and not isinstance(value, type)))


def _json_summary(value: Any) -> str:
    import numpy as np
    text = str(value)
    if len(text) <= SHORT:
        return text
    if isinstance(value, dict):
        return f"{{{len(value)} keys}}"
    if hasattr(value, "model_dump"):
        return f"{{{len(value.model_dump())} keys}}"
    if dataclasses.is_dataclass(value):
        return f"{{{len(dataclasses.fields(value))} keys}}"
    if isinstance(value, np.ndarray):
        return f"array {'×'.join(str(d) for d in value.shape)} {value.dtype}"
    return f"[{len(value)} items]"


def _text_summary(value: Any) -> str:
    text = repr(value)
    return text if len(text) <= SHORT else text[: SHORT - 1] + "…"


#: tried after the kernel's own, in this order; ``text`` matches anything
BUILT_IN: tuple[CellType, ...] = (
    CellType("image", lambda v: _is_image_array(v) or _is_pil_image(v), _image_summary),
    CellType("chart", _is_chart, _chart_summary),
    CellType("table", _is_table, lambda v: f"table {len(v)}×{len(v.columns)}"),
    CellType("json", _is_json_like, _json_summary),
    CellType("text", lambda v: True, _text_summary),
)
