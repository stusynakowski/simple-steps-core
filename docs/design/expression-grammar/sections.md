# Sections

> **2026-12-01.** The app's groups of steps, in the new core (the app's ask
> M6, 016; owner, 2026-11-30: groups are *"a core component. we will be
> migrating this"*). 1.x built them as **stages** ([model.md](../../old/1.x/model.md),
> 2026-11-17); the new core calls them **sections**: "group" is group-by
> (`group(by=…)`), and "staging" is assigning a step to the workflow.
> The app may keep saying "group" in its UI. **Built** 2026-12-01: the calls are
> methods of the workflow (`w.section(…)`), running them the kernel's
> (`k.run_section`, `k.section_state`).

*Proposed in [../../reference.md](../../reference.md): a `Section` object,
`w.sections[name].run()`, `.status`, `.steps`, in place of `k.run_section` and
`k.section_state`; to be confirmed by the owner.*

## 1. What a section is

A **section** names consecutive steps that do one part of the work, to run
and show them as one. It is not a reference and changes no output: it is
saved with the workflow, and in no run key. Its steps are edited as steps.

*Proposed in [../../reference.md](../../reference.md): a `Section` object,
`w.sections[name].run()`, `.status`, `.steps`, in place of `k.run_section` and
`k.section_state`; to be confirmed by the owner.*

## 2. The rules (1.x's, carried over)

- A section is consecutive steps, `first` to `last`; `first` after `last` is
  refused.
- A step is in one section only (*"'c' is already in section 'clean'; a step
  is in one section"*); defining a name again replaces it.
- Core keeps it valid through the edits (M7):
  - a step inserted inside it joins it; one inserted just after its last
    doesn't;
  - a step moved out leaves it; one moved in joins it; **a move to the place
    a step already has keeps it in** (owner, 2026-11-30: changed from 1.x);
  - removing its first or last step shrinks it; **removing its last step
    removes the section, and says so in the warnings** (owner, 2026-11-30:
    1.x did it silently);
  - renaming a step keeps it in.

*Proposed in [../../reference.md](../../reference.md): a `Section` object,
`w.sections[name].run()`, `.status`, `.steps`, in place of `k.run_section` and
`k.section_state`; to be confirmed by the owner.*

## 3. The calls (owner, 2026-12-01: "as proposed")

| Call | Does |
|---|---|
| `k.section(name, first=, last=)` | defines or replaces a section |
| `k.unsection(name)` | removes the section, never its steps |
| `k.rename_section(old, new)` | renames it |
| `k.sections` | each section's name and steps, in order |
| `k.section_of(step)` | the section a step is in, or None |
| `k.run_section(name)` | runs its steps, in order |
| `k.section_state(name)` | the section read as one big step: its worst step's state, which of its steps need a run, the step whose table it ends with |

Each is also an edit or a read in the app's messages (app-surface.md §6),
and sections are in the snapshot.

*Proposed in [../../reference.md](../../reference.md): a `Section` object,
`w.sections[name].run()`, `.status`, `.steps`, in place of `k.run_section` and
`k.section_state`; to be confirmed by the owner.*

## 4. Running a section (owner, 2026-12-01: "use what's there")

`run_section` runs only its own steps, never a step before it (the app's
C54). A step in it that reads an input outside the section uses that
input's result as it is: if the input is stale or never ran, the step runs
on what there is, and **a warning names the input** ("'f' read 'p', which is
stale"), so it is never silent. A step reading an input that never ran and
has no result is blocked, naming it.

*Proposed in [../../reference.md](../../reference.md): a `Section` object,
`w.sections[name].run()`, `.status`, `.steps`, in place of `k.run_section` and
`k.section_state`; to be confirmed by the owner.*

## 5. Later

Execution settings at a section's level (a time limit, a pace for the
section's run; canonical.md §7's note): not now.
