"""Core's own reading of files into tables: ``core.load_table`` (owner,
2026-11-30: a shorthand for load_table, landing as a step; several tables
each a cell)."""

from __future__ import annotations

import glob
from pathlib import Path

import pandas as pd

READERS = {".csv": pd.read_csv, ".tsv": lambda p: pd.read_csv(p, sep="\t"), ".parquet": pd.read_parquet,
           ".json": pd.read_json, ".xlsx": None, ".xls": None}


def load_table(path: str | None = None, data: str | None = None,
               sheet: str | None = None) -> pd.DataFrame | dict:
    """The table in the file at *path*: CSV, TSV, Parquet, JSON, Excel (one
    sheet, or *sheet*); a table core saved (``tables/…/table.parquet``) read
    exactly. Several tables, an Excel file's sheets or a pattern matching
    several files (``data/*.csv``), come back as a dict, each a cell. Or the
    table written in the text as JSON, *data* (``'{"n": [1, 2]}'``): a data
    step's own form (owner, 2026-12-01, D14)."""
    if (path is None) == (data is None):
        raise ValueError("load_table reads path= or data=, one of them")
    if data is not None:
        import json
        return pd.DataFrame(json.loads(data))
    folder = Path(path).parent
    if Path(path).name == "table.parquet" and (folder / "meta.json").exists():
        from .saving import read_table                      # core's own: ids, states, tagged cells
        return read_table(folder).frame()
    if any(ch in path for ch in "*?["):
        files = sorted(glob.glob(path))
        if not files:
            raise FileNotFoundError(f"no file matches {path!r}")
        return {f: load_table(f, sheet) for f in files} if len(files) > 1 else load_table(files[0], sheet)
    suffix = Path(path).suffix.lower()
    if suffix not in READERS:
        raise ValueError(f"load_table reads {', '.join(READERS)}; {path!r} is {suffix or 'none of them'}")
    if suffix in (".xlsx", ".xls"):
        sheets = pd.read_excel(path, sheet_name=sheet if sheet is not None else None)
        if isinstance(sheets, dict):
            return next(iter(sheets.values())) if len(sheets) == 1 else sheets
        return sheets
    return READERS[suffix](path)
