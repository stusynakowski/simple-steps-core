"""The app's standard tools that the examples share (core-handover: "The
app's standard tools"). One copy: an example that needs one imports it here."""

from __future__ import annotations

import json

import pandas as pd

from ..lang import simple_step_tool


@simple_step_tool
def to_rows(data: str = '{"column1": ["a", "b", "c"]}') -> pd.DataFrame:
    """
    Expand inline data into rows. Accepts a JSON string — a list, an object
    with column→values, or a list of records.

    Examples:
        =to_rows(data='[1, 2, 3]')
        =to_rows(data='{"name": ["alice", "bob"], "score": [85, 92]}')
        =to_rows(data='[{"name": "alice", "score": 85}, {"name": "bob", "score": 92}]')
    """
    if not data or not data.strip():
        raise ValueError("data is required — provide a JSON object or array of objects")

    parsed = json.loads(data)

    if isinstance(parsed, dict):
        # {"col": [values]} → DataFrame
        return pd.DataFrame(parsed)
    elif isinstance(parsed, list):
        if len(parsed) == 0:
            return pd.DataFrame()
        if isinstance(parsed[0], dict):
            # [{"col": val}, ...] → DataFrame
            return pd.DataFrame(parsed)
        else:
            # ["a", "b", "c"] → single column
            return pd.DataFrame({"value": parsed})
    else:
        # Scalar → 1×1
        return pd.DataFrame({"value": [parsed]})
