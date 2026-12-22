"""The examples (simple_steps_core.examples), each run in core: ✓ when every
step gives what it should, ✗ with each difference.

    .venv/bin/python scripts/examples.py              # check
    .venv/bin/python scripts/examples.py --record     # write what each step gives now as
                                                      # what it should; review the diff

Recording never decides what's right: it writes down what core gives today,
and the diff (git diff src/simple_steps_core/examples) is what gets reviewed.
"""

from __future__ import annotations

import importlib
import pprint
import sys
from pathlib import Path

from simple_steps_core import examples


def record() -> None:
    by_file: dict[Path, dict] = {}
    for name in examples.names():
        if examples.missing(name):
            raise SystemExit(f"can't record {name}: it needs {', '.join(examples.missing(name))}")
        example = examples.get(name)
        module = importlib.import_module(example.write.__module__)
        path = Path(module.__file__).with_name("_expected.py")
        by_file.setdefault(path, {})[name] = examples.run(name)
    for name in examples.scenarios():                  # workflows changed over time
        sc = examples.scenario(name)
        path = Path(importlib.import_module(sc.tools[0].fn.__module__ if hasattr(sc.tools[0], "fn")
                                            else sc.tools[0].__module__).__file__).with_name("_expected.py")
        by_file.setdefault(path, {})[name] = examples.play(name)
    for path, found in by_file.items():
        path.write_text('"""What each step of these examples should give, recorded by\n'
                        "scripts/examples.py --record from a run in core and reviewed as a diff:\n"
                        'not hand-written."""\n\n'
                        f"EXPECTED: dict = {pprint.pformat(found, width=110, sort_dicts=False)}\n")
        print(f"recorded {', '.join(found)} -> {path}")


def main() -> int:
    if "--record" in sys.argv:
        record()
        return 0
    bad = 0
    for name in examples.names():
        if examples.missing(name):
            print(f"- {name}: skipped, it needs {', '.join(examples.missing(name))}")
            continue
        wrong = examples.check(name)
        steps = len(examples.get(name).expected)
        print(f"{'✓' if not wrong else '✗'} {name}: {steps} steps"
              + "".join(f"\n    {w}" for w in wrong[:20]))
        bad += bool(wrong)
    for name in examples.scenarios():
        wrong = examples.compare_scenario(name, examples.play(name))
        print(f"{'✓' if not wrong else '✗'} {name}: {len(examples.scenario(name).stages)} stages"
              + "".join(f"\n    {w}" for w in wrong[:20]))
        bad += bool(wrong)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
