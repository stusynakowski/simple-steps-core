"""The app's plotly_charts example rich-cells: an image, a table and a figure
each in a cell. One of its steps doesn't run as written, and says so: city_chart
declares no return type, so as a source its value is read as a table (D59)."""

from __future__ import annotations

from ...lang import mod, wf
from .. import Example
from ..standard import to_rows
from . import tools as T
from ._expected import EXPECTED

TOOLS = (to_rows, T.swatch, T.brightness, T.profile, T.city_chart)


def write(w) -> None:
    w["readings"] = to_rows[mod.source()](data='{"city": ["SF", "NYC", "SF", "LA"], "n": [1, 2, 3, 2]}')
    w["swatches"] = T.swatch[mod.map(), mod.name("swatch")](wf["readings"])
    w["bright"] = T.brightness[mod.map(), mod.name("brightness")](wf["swatches"])
    w["profiles"] = T.profile[mod.map(), mod.name("profile")](wf["readings"])
    w["chart"] = T.city_chart[mod.source()](cities=["SF", "NYC", "LA"], counts=[2, 1, 1])


EXAMPLE = Example(
    name="rich-cells",
    title="Rich cells",
    about="The app's plotly_charts example: images, tables and a Plotly figure in cells.",
    tools=TOOLS,
    write=write,
    expected=EXPECTED.get("rich-cells", {}),
    needs=("plotly",),
)
