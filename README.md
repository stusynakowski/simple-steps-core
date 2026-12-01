# simple-steps-core

> **Released as 1.0.x (described below); the Simple Steps app runs on it.**
> **2.0, the new core, is being built** on branch `core-handover`: its user
> guide is [docs/guide.md](docs/guide.md), every object and method
> [docs/reference.md](docs/reference.md), its design [docs/design/](docs/design/README.md).
> 1.x's own design is in [docs/old/1.x/](docs/old/1.x/).

**The engine of Simple Steps: linear workflows of tidy tables, built from plain
Python functions.** Each step is one line that applies a tool to earlier steps'
data, and holds one table: rows are samples, columns are variables, and each
cell holds whatever is meaningful there (a number, a document, an image, a
chart). Every row traces back to the rows it came from, and every cell to the
input cells it was computed from; core never guesses how rows match; and it keeps a state per
cell, so slow, failable steps (transcription, LLMs, model inference) can be
checked before they run and re-run a row at a time, in a Python session or
behind the app's UI. Why it's built this way is the app's
[why-we-are-building-this.md](https://github.com/stusynakowski/Simple_Steps/blob/main/docs/why-we-are-building-this.md).

It is a **backend library — it ships no UI** and depends on `pandas` and
`pyarrow` (which saves a session's tables as Parquet) alone.

## Install

```bash
python -m pip install simple-steps-core

# local dev
python -m venv .venv && source .venv/bin/activate
python -m pip install -e ".[dev]"
```

## The model in one minute

```python
import pandas as pd
from simple_steps_core import Catalog, Kernel, tool, mod, wf

@tool
def readings() -> pd.DataFrame:
    return pd.DataFrame({"city": ["SF", "NYC", "LA"], "n": [1, 2, 3]})

@tool
def scale(n: int, weight: int = 1) -> int:
    return n * 10 * weight

k = Kernel(Catalog(tools=[readings, scale]))      # what this workflow may use
k["r"] = readings[mod.source()]()                 # a source step
k["scored"] = scale[mod.map()](wf["r"], weight=2) # one value per row
k.run_all()

k.step("scored").data["scored"].tolist()          # [20, 40, 60]: named after its step
k                                                 # a table of the steps
```

```
Kernel: 2 steps, 2 tools (+ built-ins), 0 resources
#  step    formula                              state      shape  problem
0  r       readings[mod.source()]()             completed  3×2
1  scored  scale[mod.map()](wf["r"], weight=2)  completed  3×1
```

Three ideas carry the whole model:

- **A tool call produces one cell.** How calls become rows and columns is the
  step's **shape verb** (`map`, `filter`, `expand`, `collapse`, `group`,
  `widen`, `sweep`, `table`, …), written in brackets or inferred from the
  tool's types: `scale(wf["r"])` is a `map`.
- **Every output is a tidy grid:** a DataFrame with row ids, typed columns
  and a state per cell (`known`, `failed`, `blocked`, …), so a failure stays
  pinned to its row.
- **Status reacts, computing waits.** Editing a step marks what it affects
  `stale`, with the reason; nothing runs until you ask (`k.needs_run()`).

## Examples

| Example | Shows | Run |
|---|---|---|
| [examples/kernel_session.py](examples/kernel_session.py) | a kernel session start to finish: a catalog, building a workflow, seeing and changing its data, saving, loading and running | `python examples/kernel_session.py` |
| [examples/all_orchestrations/](examples/all_orchestrations/) | every shape verb, both fan-out chains (`group`→`collapse`, `expand`→`widen`), execution modifiers, resources, saving, checking, failure handling and verb inference | `python examples/all_orchestrations/pipeline.py` |

Each has a test that runs it (`tests/integration/`).

## Documentation

| doc | what |
|---|---|
| [docs/design/](docs/design/README.md) | **the redesign**: the object model, the grid model, step expressions, outputs, extensions, interactive sessions, and the plan |
| [shape-algebra.md](docs/old/pre-redesign/shape-algebra.md) | the concept: verbs, tidy intent, row/column conventions |
| [grid-model.md](docs/old/pre-redesign/grid-model.md) | how `grid.py` was built, before it was split into modules |
| [step-expressions.md](docs/old/pre-redesign/step-expressions.md) | the step grammar, as written before the redesign |

The three older docs use some retired words (ledger, `over=`, payload). They
are folded into `docs/design/` as the redesign lands.

## Develop

```bash
./scripts/run_checks.sh          # lint + tests
pytest -q                        # the suite
```

## Project structure

- `src/simple_steps_core` — the library: one module per object (`kernel`,
  `catalog`, `workflow`, `step`, `operation`, `modifiers`, `references`,
  `output`, `specs`, `problems`, …). The public API is what the package
  exports; see [cleanup-plan.md §3](docs/old/cleanup-plan.md#3-the-new-package-layout).
- `examples` — the two examples above.
- `tests` — unit and integration suites.
- `docs` — the documents above.
