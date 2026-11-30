"""The canonical core: the new instruction set (roadmap phase 3, a full
rewrite, owner 2026-11-29). Built beside today's engine, which it replaces
at the switch (phase 6, as 2.0). The design is docs/design/expression-grammar/.
"""

from .components import (CLASSES, CORE_TOOLS, REQUIRED, WORDS, Applied, Expression,
                         Group, Key, Literal, Modifier, Parameter, Pick, Resource, Tool,
                         Window, core, group, key, mod, res, source, wf, window)
from .conditions import Problem, check
from .text import TYPES, TextError, from_text, to_text

__all__ = ["CLASSES", "CORE_TOOLS", "REQUIRED", "TYPES", "WORDS", "Applied", "Expression",
           "Group", "Key", "Literal", "Modifier", "Parameter", "Pick", "Problem", "Resource", "TextError",
           "Tool", "Window", "check", "core", "from_text", "group", "key", "mod", "source", "to_text",
           "window", "wf", "res"]
