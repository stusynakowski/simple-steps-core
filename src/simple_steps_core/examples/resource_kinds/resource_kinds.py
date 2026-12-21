"""The app's resource_kinds example: one resource of every kind (a database,
a file system, a worker pool, a model, an API) and a ready-made, locked one,
each read by a bound tool. (The app's saved workflow also gives each
resource notes and a colour for its resource column: the UI's extras, not
here.)"""

from __future__ import annotations

from ...lang import mod, res, wf
from .. import Example
from . import tools as T
from ._expected import EXPECTED

TOOLS = (T.to_rows,)
TYPES = tuple(T.TYPES)


def write(w) -> None:
    w.define("db", "CityDB")
    w.define("files", "MemoryFS")
    w.define("pool", "WorkerPool", workers=2)
    w.define("llm", "EchoLLM", model="echo-1")
    w.define("weather", "WeatherAPI", units="C")
    w["cities"] = T.to_rows[mod.source()](data='{"city": ["SF", "NYC", "LA"]}')
    w["regions"] = res["db"].lookup[mod.map()](wf["cities"])
    w["temps"] = res["weather"].temperature[mod.map()](wf["cities"])
    w["paths"] = T.to_rows[mod.source()](data='{"path": ["readme.txt", "todo.txt"]}')
    w["texts"] = res["files"].read[mod.map()](wf["paths"])
    w["sizes"] = res["files"].size[mod.map()](wf["paths"])
    w["numbers"] = T.to_rows[mod.source()](data='{"x": [1, 2, 3]}')
    w["squares"] = res["pool"].square[mod.map()](wf["numbers"])
    w["pool_info"] = res["pool"].whoami[mod.source()]()
    w["answer"] = res["llm"].complete[mod.source()](prompt="hello")
    w["policy"] = res["shared_fs"].read[mod.source()](path="policy.txt")


EXAMPLE = Example(
    name="resource-kinds",
    title="Resource kinds",
    about="One resource of every kind, for the resource column, and a ready-made locked one.",
    tools=TOOLS,
    write=write,
    expected=EXPECTED.get("resource-kinds", {}),
    types=TYPES,
    loaded=T.ready_made,
)
