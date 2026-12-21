"""Every tool of every example, switched to under every verb and run (the
app's switch sweep, REQ-FORM-006, for the new core; owner, 2026-12-21:
robustness first). A switch may complete, fail its cells, or be refused,
saying why: what it may never do is raise from inside core. Python's own
mistakes are the only exception (D52), and a switch written by the editor
never makes one."""

from __future__ import annotations

import pytest

from simple_steps_core import examples

VERBS = ("map", "filter", "expand", "collapse", "pipe", "auto", "source")
#: tools a sweep skips: each waits (slow_double sleeps per row by default)
SLOW = {"slow_double"}
WORDS = {"completed", "failed", "invalid", "stale", "staged"}


def _name(tool) -> str:
    return getattr(tool, "name", None) or tool.__name__


def _switches(name: str):
    example = examples.get(name)
    first = examples.open(name).workflow.steps[0]
    for tool in example.tools:
        t = _name(tool)
        if t in SLOW:
            continue
        for verb in VERBS:
            yield t, verb, (f"{t}[mod.source()]()" if verb == "source"
                            else f'{t}[mod.{verb}()](wf["{first}"])')


@pytest.mark.parametrize("name", examples.names())
def test_every_switch_runs_or_says_why_never_raises(name):
    if examples.missing(name):
        pytest.skip(f"{name} needs {', '.join(examples.missing(name))}")
    k = examples.open(name)
    w = k.workflow
    w.run()
    raised = []
    for t, verb, text in _switches(name):
        try:
            w["sweep"] = text
            w["sweep"].run()
            st = w["sweep"].status
            assert str(st) in WORDS, st
            if st == "invalid":
                assert st.problems, f"{text}: invalid, saying nothing"
            if st == "failed":
                assert st.why, f"{text}: failed, saying nothing"
        except Exception as e:                       # noqa: BLE001 (what the sweep is for)
            raised.append(f"{text}: {type(e).__name__}: {e}"[:200])
        finally:
            if "sweep" in w.steps:
                w.remove("sweep", force=True)
    assert not raised, "\n".join(raised)
