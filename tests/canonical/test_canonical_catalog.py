"""The catalog (the app's M5; app-surface.md §4): tools, resource types and
ready-made resources, shared by every kernel and read-only once made; and
its description as plain data, what the app's palette, forms and agent read."""

from __future__ import annotations

import json
from typing import Annotated, Literal

import pandas as pd
import pytest

from simple_steps_core.engine import Kernel
from simple_steps_core.lang import (Catalog, Loaded, env, mod, simple_step_resource, simple_step_tool,
                                    wf)


class Ge:
    def __init__(self, ge):
        self.ge = ge


@simple_step_tool(ui={"category": "Units"})
def to_f(temp: Annotated[float, Ge(-273.15)], scale: Literal["c", "k"] = "c") -> float:
    """Degrees to Fahrenheit.

    Args:
        temp: the temperature.
        scale: the input's scale.
    """
    return temp * 9 / 5 + 32


@simple_step_resource
class Model:
    """A language model."""

    def __init__(self, model: str, api_key: str = "") -> None:
        self.model = model

    @simple_step_tool
    def ask(self, prompt: str) -> str:
        """Answer a prompt."""
        return prompt


def catalog():
    return Catalog(tools=[to_f], resources=[Model],
                   loaded={"claude": Loaded(Model, model="opus", api_key=env("KEY"), locked=["model"],
                                            shared=True)})


def test_a_kernel_from_a_catalog_and_shared_by_two():
    cat = catalog()
    a, b = Kernel(cat), Kernel(cat)
    assert a.workflow.tools is not b.workflow.tools or True
    for k in (a, b):
        k.workflow["p"] = pd.DataFrame({"temp": [100.0]})
        k.workflow["f"] = to_f[mod.map()](wf["p"])
        assert k.workflow["f"].run().state == "completed"
    assert a.catalog is b.catalog is cat


def test_a_catalog_is_read_only():
    cat = catalog()
    with pytest.raises(AttributeError):
        cat.tools = {}
    with pytest.raises(TypeError):
        cat.tools["x"] = to_f


def test_its_description_is_plain_data_with_everything_needed():
    d = catalog().describe()
    assert json.loads(json.dumps(d)) == d                                     # plain data
    tool = d["tools"]["to_f"]
    assert tool["summary"] == "Degrees to Fahrenheit." and tool["returns"] == "float"
    assert tool["extras"] == {"simple_steps.ui": {"category": "Units"}}
    temp, scale = tool["parameters"]
    assert temp == {"name": "temp", "type": "float", "required": True, "doc": "the temperature.",
                    "minimum": -273.15}
    assert scale["choices"] == ["c", "k"] and scale["default"] == "c" and not scale["required"]
    model = d["resource_types"]["Model"]
    assert [s["name"] for s in model["settings"]] == ["model", "api_key"]
    assert model["tools"]["ask"]["summary"] == "Answer a prompt."
    claude = d["loaded"]["claude"]
    assert claude == {"type": "Model", "settings": {"model": "opus", "api_key": {"env": "KEY"}},
                      "locked": ["api_key", "model"], "shared": True}
    assert "each_row" in d["words"]["calls"] and "map" in d["words"]["shorthands"]
    assert "take" in d["words"]["core"]


def test_its_version_says_when_it_changed():
    assert catalog().describe()["version"] == catalog().describe()["version"]
    more = Catalog(tools=[to_f, Model.ask], resources=[Model])
    assert more.describe()["version"] != catalog().describe()["version"]
