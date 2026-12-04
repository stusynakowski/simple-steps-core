# Encapsulation: keeping the parts apart, enforced

*Owner, 2026-12-04: "my biggest problem with this development is really good
encapsulation between each of the modules in this system. It's mainly my
fault: I induce contradictions and scope creep. I also convey desires for
multiple syntaxes to do the same thing. While we make this dev plan, how do
we ensure this is encapsulated?"*

**The answer:** boundaries enforced by tests, not kept by memory. Then any
number of syntaxes and any new idea can be welcomed, because neither can
spread past the place it belongs.

## 1. Where it stands (measured 2026-12-04)

| Measure | Today |
|---|---|
| modules in the new core (`src/simple_steps_core/canonical/`) | 22, 10,590 lines |
| import links between them | 121 |
| **pairs that import each other** | **16**, among them `kernel` ↔ `workflow`, `run` ↔ `plan` |
| the largest modules | `run` 1,150 lines · `surface` 1,022 · `kernel` 874 (imports 13 others) · `components` 864 (imported by 17) |
| boundaries enforced by a test | **2**: `lang` never loads pandas or the engine (`test_packages.py`); no new mutual import (`test_boundaries.py`, from today) |

Two modules that import each other can't be understood, tested or changed
apart. That, more than any one decision, is where contradictions come from.

## 2. The five mechanisms

| # | Mechanism | Stops | Enforced by |
|---|---|---|---|
| **E1** | **Layers as packages**, matching the [system model](README.md): `lang` (pure) · `objects` · `services` · `managers` · `api`. Each imports only the layers below it | parts reaching into each other | an import test per layer, like `test_packages.py` |
| **E2** | **The ratchet**: today's 16 mutual pairs listed; the list only shrinks | things getting worse while they're fixed | `tests/canonical/test_boundaries.py` (built) |
| **E3** | **One interface per component**: a small public surface; across components, only messages (`k.handle`, [handle](kernel/handle.md)) | hidden coupling | each component tested **alone, with fakes**: a part that needs the whole system to be tested isn't encapsulated |
| **E4** | **Every syntax in one place**: all spellings live in *parse*; plan, run and everything after accept only a canonical `Expression` | syntax spreading into the engine | a registry of spellings, each run four ways to one canonical text (D38); a test that nothing past parse sees a shorthand |
| **E5** | **Gates for scope and contradictions** | creep, and two pages saying different things | the parking lot, one piece at a time, one fact one page, a probe per contradiction (§5) |

## 3. The layers, and today's modules in them

| Layer | May import | Component ([system model](README.md)) | Today's modules |
|---|---|---|---|
| **lang** (pure: no pandas) | nothing of core's but itself | expression, reference, tool, catalog; *parse*; *plan* | `components`, `text`, `surface`, `conditions`, `plan`, `types`, `catalog`, `resources` (the declarations) |
| **objects** | lang, api | workflow, step, ledger, run, sheet, lineage | `workflow`, `view`, and the record parts of `table` and `kernel` |
| **services** | lang, api | *run* (the runner, the job, the worker), *notify*, *save/load* | `run`, `steps`, `core_tools`, `combines`, `percolumn`, `sweep`, `rows`, `cells`, `loading`, `saving` |
| **managers** | lang | data manager, resource manager | the value parts of `table`; `kernel.resource` |
| **api** | lang | messages, `handle`, the interface | none yet (phase 6) |
| **kernel** | everything | wires the layers together; nothing else | `kernel` |

**What has to come apart to get there** (each a piece of its own, with no
change in behaviour):

| Today | Split into |
|---|---|
| `table` (data, ids, states and lineage together) | the grid and the run's record (objects), the values (managers) |
| `kernel` (store, plans, refusals, running, resources) | the ledgers (objects), the run service, the data manager, the resource manager; the kernel only wires |
| `run` ↔ `plan`, `steps` ↔ `plan`, … (mutual) | what both need moved into `lang` (the plan's types) or passed in |

## 4. Many syntaxes, one place (E4)

You may want many ways to write the same thing. That's fine **as long as
every way is a row in one table, and none of them reaches past *parse*.**

| A spelling is | Lives in | Tested by |
|---|---|---|
| one row of the **spelling registry**: what's written → the canonical form it opens into, and what's said | *parse* only | the D38 test: written in Python, again in Python, as text, and its canonical text read back, all four the same (`test_one_canonical_form.py`, `test_surface_roundtrip.py`) |

The rule that makes it safe: **plan, run, the ledger and everything after
take only a canonical `Expression`.** A test hands each of them a shorthand
and checks it's refused. Then a new syntax is one registry row and one test,
and can't contradict anything downstream, because nothing downstream ever
sees it.

## 5. The gates (E5)

| Gate | How |
|---|---|
| **Parking lot** | a new idea goes to plan.md's "Proposed, not yet decided" with no code, until decided |
| **One piece at a time** | each piece names the decision it builds, before code; one piece in progress |
| **One fact, one page** | the system pages own the facts; every other page links to them; when two disagree, the system page wins until changed on purpose |
| **A probe per contradiction** | found by running → a probe in `scripts/contradictions.py` → OPEN until fixed |
| **Rules have tests named after them** | a component's rules (ST1, RN3, F2, …) each have a test named for it, in `tests/canonical/<component>/`, so what's tested can be seen |

## 6. The order

| # | Piece | Changes behaviour? |
|---|---|---|
| 1 | the ratchet, `test_boundaries.py` | no: **built 2026-12-04** |
| 2 | plan piece 1, the ledger, built as its own component in `objects`, tested alone with a fake kernel | yes, as decided (OM25–OM28) |
| 3 | the parse boundary: a test that plan and run refuse a shorthand; the spelling registry as one table | no |
| 4 | splitting `table` and `kernel`, one pair off the ratchet at a time | no |
| 5 | the layers as packages, each with its import test | no |

## 7. Today

Built: E2 (the ratchet) and the `lang` boundary. E1, E3, E4's registry and
"nothing past parse" test, and E5's rule-named tests: target. The tests are
mapped in [../../../tests/README.md](../../../tests/README.md).
