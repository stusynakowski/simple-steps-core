"""The canonical core: the new instruction set (roadmap phase 3, a full
rewrite, owner 2026-11-29). Built beside today's engine, which it replaces
at the switch (phase 6, as 2.0). The design is docs/design/expression-grammar/.
"""

from .components import (CLASSES, CORE_TOOLS, REQUIRED, WORDS, Applied, Expression,
                         Literal, Modifier, Parameter, Pick, Resource, Tool, core,
                         mod, source)

__all__ = ["CLASSES", "CORE_TOOLS", "REQUIRED", "WORDS", "Applied", "Expression",
           "Literal", "Modifier", "Parameter", "Pick", "Resource", "Tool", "core",
           "mod", "source"]
