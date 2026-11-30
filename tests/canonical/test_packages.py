"""simple_steps_core.lang and simple_steps_core.engine (owner, 2026-12-01, D3;
the app's M1): the language layer imports without pandas, numpy or the old
engine, so it can run in a browser (Pyodide) and a server alike; the engine
brings the data and running."""

from __future__ import annotations

import subprocess
import sys

LANG_NAMES = ["Tool", "Pick", "Literal", "Resource", "Expression", "Modifier", "mod", "core", "wf",
              "res", "cols", "row", "group", "window", "key", "read", "from_text", "to_text",
              "surface_text", "check", "open_", "plan", "Schema", "Column", "Rows", "Problem",
              "TextError", "join", "stack", "zip_", "cross", "load_table", "pivot", "melt",
              "unpivot", "fill", "copy"]


def fresh(code: str) -> str:
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout


def test_lang_imports_no_pandas_and_no_old_engine():
    out = fresh("import sys, simple_steps_core.lang as L\n"
                "print(sorted(m for m in ('pandas', 'numpy', 'simple_steps_core.workflow',"
                " 'simple_steps_core.canonical.run', 'simple_steps_core.canonical.kernel') if m in sys.modules))")
    assert out.strip() == "[]"


def test_lang_reads_checks_and_plans_without_pandas():
    out = fresh(
        "import sys\n"
        "from simple_steps_core.lang import Tool, Schema, Column, Rows, read, open_, plan, to_text\n"
        "def to_f(temp: float) -> float: ...\n"
        "s = {'p': Schema((Column('temp', float, 'declared', False), Column('ward', str, 'declared', False)), Rows(2, 2))}\n"
        "o = open_(read('to_f[mod.map()](wf[\"p\"])', [to_f]), s, 'f')\n"
        "print(to_text(o.expression)); print(plan(o.expression, s, 'f').schema.names)\n"
        "print('pandas' in sys.modules)")
    lines = out.strip().splitlines()
    assert lines[0] == 'to_f[mod.calls.each_row(), mod.output.place("row")](temp=wf["p"]["temp"])'
    assert lines[1] == "('f',)" and lines[2] == "False"


def test_lang_has_what_a_terminal_types():
    out = fresh("import simple_steps_core.lang as L\n"
                f"print([n for n in {LANG_NAMES!r} if not hasattr(L, n)])")
    assert out.strip() == "[]"


def test_engine_runs_and_the_old_top_level_still_works():
    out = fresh("from simple_steps_core.engine import Kernel, Workflow\n"
                "import pandas as pd\n"
                "w = Workflow(); w['p'] = pd.DataFrame({'n': [1]}); k = Kernel(w); print(k.state('p').state)\n"
                "import simple_steps_core as old\n"
                "print(old.Kernel.__module__, old.mod is not None)")
    assert out.strip().splitlines() == ["completed", "simple_steps_core.kernel True"]
