# Interactive components for tools, resources and data

> **Status (owner, 2026-12-01): wanted, details still to be worked out.**
> *"I know I will want this but the details still need to be hashed out;
> for now we need placeholders."* Until then core builds **placeholders
> only**: `ui=` and `panel=` accepted and carried by the decorators (literals
> under `extras["simple_steps.ui"]`, a panel held by the catalog), never
> hashed and not yet checked; an empty cell-type registry hook. The rules and
> the requirements below are the direction, not yet the specification.

> **2026-12-01, a design for the owner's review** (phase 3; no code yet).
> The owner: *"I will need components in the library that would allow me to
> create interactive resources, functions and tools. I need a framework to
> establish those rules and conditions for declaring interactive UI
> components in the tool and resource, data declaration"*; developers are
> trusted. Built on the app's own designs, [137](../../../../Simple_Steps/docs/dev_plan/137-ui-components.md)
> (widgets, views) and [139](../../../../Simple_Steps/docs/dev_plan/139-interactive-panels.md)
> (panels), written when core couldn't hold them. Since then core owns the
> declaring (D4: `@simple_step_tool`, `@simple_step_resource`), describes
> each parameter in full (D5), and can run a tool on data without a step
> (D2, `k.explore`). **Decided** (owner, 2026-12-01: yes to §7's four
> recommendations): core declares and checks, the app renders and runs;
> widgets checked against their types, narrowing never widening; custom
> elements both ways; panels on 139's run model, held by core's catalog.

## 1. The principle: core declares and checks, the app renders

| Core | The app |
|---|---|
| **what** a tool, resource or value offers: its components, declared in Python beside it | **how** each is drawn: the renderers, in the frontend |
| **the rules** a declaration must meet, checked when it is declared (§5) | the panel runner (§4), the sandbox for custom HTML |
| **the bridge to the workflow**: every component that changes the workflow does it through the canonical text (§2) | the clicks and keystrokes that produce that text |
| the description of it all as plain data, in `Catalog.describe()` (M5) | reading that description; nothing else |

**Core never draws, the app never decides meaning.** A component is a
proposal for text; the text is what a step is.

## 2. The rule every component obeys: it writes the canonical text, or nothing

The formula stays the truth (137 R-A, 139 principle 1; core's D0). A
component may:

- **write a literal** into a step's text (`threshold=0.42`), or a **pick**
  (`channel=wf["s"]["red"]`), or a **resource** (`db=res["clinic"]`);
- **propose a whole step** (`add_step`), sent as the same edit a user typing
  the text would send (`k["s"] = "…"`);
- **show** something (a value, a table, a plot), changing nothing.

It may **never** hold state the text doesn't: typing the text by hand gives
the same step, and the same panel shows it. So a script, a Python session
and the UI still agree (app-surface.md §8), whatever components were used.

## 3. Three subjects, three layers

| | **Tools** (each parameter; the result) | **Resources** (each setting; what it holds) | **Data** (a value in a cell) |
|---|---|---|---|
| **1. From the types, nothing declared** | the parameter's description (D5): `float` a number, `bool` a toggle, `Literal[…]`/`Enum` a choice, `Annotated[float, Range(0, 1)]` a slider, a date a date picker, a `Path` a file | the same, from `__init__`'s parameters; `env("KEY")` settings shown as secrets | core's cell types (M11): a type name, a summary (`"64×64 RGB image"`), a preview, a view of a named kind |
| **2. Named, choosing among the app's built-ins** | `ui={"args": {"t": {"widget": "slider", "step": 0.01}}, "result": "matrix"}` | `ui={"settings": {"password": {"widget": "secret"}}}` | a cell type names its view kind and options |
| **3. Your own** | a **panel** (§4) | a **panel** | a **panel**; or a custom view kind |

Most tools need only layer 1, which needs nothing written: core's type
reading already gives the app what to draw. Layer 2 overrides it with
options; layer 3 adds a panel.

## 4. Panels: the library of interactive components

A **panel** is a Python function the developer attaches when declaring,
run by the app beside the workflow (139's model, kept):

```python
@simple_step_tool(category="Imaging", panel=tune_threshold)
def threshold_image(image: np.ndarray, threshold: float = 0.5) -> np.ndarray: ...

def tune_threshold(ui, ctx):
    t = ui.slider("threshold", 0.0, 1.0, value=0.5, step=0.01)
    ui.view(ctx.explore(threshold=t))          # core's k.explore: the tool on the pick, no step
    if ui.button("Add as step"):
        ui.add_step(threshold=t)                # the canonical text, sent as an edit

@simple_step_resource(panel=chat)
class LLM:
    def __init__(self, model: str, api_key: str = env("ANTHROPIC_API_KEY")): ...
    @simple_step_tool
    def ask(self, prompt: str) -> str: ...      # a tool on the resource (M3)

register_cell_type(CellType("volume", matches=is_volume, summary=…, view=…, panel=inspect_volume))
```

- **The elements** (139 §4.3): inputs (`text`, `number`, `slider`, `select`,
  `multiselect`, `checkbox`, `colour`, `date`, `file`, `column`, `code`,
  `secret`), actions (`button`, `form`), outputs (`view`, `table`, `image`,
  `plotly`, `matrix`, `json`, `text`, `markdown`, `progress`, `error`,
  `html`), layout (`columns`, `tabs`, `expander`), chat (`message`,
  `chat_input`), and the hand-offs (`add_step`, `set_settings`).
- **The run model** (139 §4.2): top to bottom on each interaction, values
  kept by key; slow work in a `form`; `ui.cache` for pure calls.
- **`ctx`** gives what the panel is for: the tool and the pick it was opened
  on (`ctx.pick`, `ctx.explore(…)`); the resource's live object (one per
  kernel, D6); the cell's value; and the kernel's read calls (`view`,
  `check`). **Its only writing calls are `add_step` and `set_settings`**,
  each an edit through the kernel (§2).
- **Where it runs**: on the server, in the kernel's process, as a job (off
  the event loop, cancellable), like a run. Never in the browser.
- **Custom elements** (trusted developers): a developer's own element is a
  frontend component registered by name with the app and named from Python
  (`ui.component("my_picker", …)`), or ad hoc HTML in a sandboxed frame
  (`ui.html`). Either way the element returns a value to the panel, never
  writes the workflow itself.

## 5. The rules core checks when something is declared

Each is checked at `@simple_step_tool` / `@simple_step_resource` /
`register_cell_type`, and a broken declaration is a **warning in the
catalog**, never a failure: the tool, resource or type works without the
broken part, its parameters falling back to layer 1.

| # | Rule |
|---|---|
| **UC1** | `ui` holds literals only (text, numbers, booleans, lists, dicts of them): it goes in `extras["simple_steps.ui"]`, carried, **never hashed**, never in a step's text or run key (CLAUDE.md's extras rule) |
| **UC2** | a widget names a parameter (or a setting) the tool (or resource) has |
| **UC3** | **a widget fits its parameter's type**: what it writes is a value the parameter takes. `slider`/`number` a number type, with `min ≤ default ≤ max`; `select` options within a `Literal`'s or `Enum`'s choices when the type has them; `checkbox` a `bool`; `date` a date; `file` a path (`str`/`Path`); `column` a parameter bound to a pick; `secret` a `str` setting |
| **UC4** | a widget named but unknown to the app's renderers is a warning at describe time (core keeps the app's list of names in the description's contract, not in its code) |
| **UC5** | a panel is a plain function of `(ui, ctx)`, not `async`; it is held by the catalog beside the declaration, never in `extras` (a function isn't a literal), never saved, never hashed |
| **UC6** | a panel's writes are only `add_step` (a step's text, read and checked by core like any edit) and `set_settings` (a resource's spec, D6); a panel's own state is never saved; a `secret` never reaches a file or a log |
| **UC7** | a cell type's summary, preview and view are plain data (the view a named kind with its options); the registry hangs off the catalog, never module state |
| **UC8** | layer 2 never contradicts layer 1: a declared widget may narrow what the type allows (a slider's range within a `float`), never widen it (a free text box for a `Literal`) |

## 6. What this asks of core, and when

| Piece | Where in the plan |
|---|---|
| `ui=` and `panel=` on `@simple_step_tool` and `@simple_step_resource`; UC1–UC3, UC5, UC8 checked; carried in `describe()` | phase 4, with M2 (the decorators) and M3/M4 (resources) |
| `Annotated` ranges, units and `Literal`/`Enum` choices read into the description (D5) | phase 4, M2 |
| the cell-type registry on the catalog, with `panel=` (UC7) | phase 7, M11 |
| `k.explore` (a tool on a pick, no step), and `ctx.explore` on it | phase 6, M9 |
| a panel run as a cancellable job in the kernel's process | phase 7, with the run worker |

Nothing in this design is built by core in the app's place: the renderers,
the panel runner and the sandbox stay the app's (137, 139).

## 7. Decided (owner, 2026-12-01)

| # | Decided |
|---|---|
| UD1 | **Core owns the declaring and the rules** (UC1–UC8) and describes them; the app owns drawing and running (§1) |
| UD2 | **Panels are held by core's catalog**, beside the declaration, never saved or hashed (UC5) |
| UD3 | **A widget is checked against its parameter's type**: it may narrow what the type allows, never widen it; a mismatch is a warning and the parameter falls back to its type (UC3, UC8) |
| UD4 | **Custom elements both ways**: a frontend component registered by name for lasting elements; `ui.html` in a sandboxed frame for ad hoc pages |
| UD5 | **Panels run on 139's model**: top to bottom on each interaction, values by key, slow work in a form, `ui.cache`; trying a tool is `ctx.explore`; the only writes are `add_step` and `set_settings` |
