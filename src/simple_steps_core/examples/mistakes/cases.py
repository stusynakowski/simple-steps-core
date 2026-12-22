"""Every mistake in the app's bad_examples, with its correction (the app's
bad_cases.py, in the new core's syntax; moved into core 2026-12-21).

One entry per case: the expression written wrong, what Simple Steps does with it
(refuses it, warns, or runs it and fails rows), the words it used (the old
engine's: the new core says it its own way, so they're a guide, not checked),
why, and the expression written right. The corrected workflow is an example
(``examples.get("corrected")``); a mistake can't be one, since a refused step
isn't kept (D52 will keep it, invalid). The app's UI and agent can check each
case themselves: a mistake goes wrong, its fix runs.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    id: str          # the step's name in both workflows
    category: str
    bad: str         # the expression, written wrong
    kind: str        # "refused" (can't run), "warns" (runs, with a warning), "fails" (rows fail)
    says: str        # words the refusal, warning or row error contains
    why: str
    fixed: str       # the expression, written right


#: Good steps both workflows start with; the cases read them.
SOURCES = [
    ("readings", """to_rows[mod.source()](data='{"city": ["SF", "NYC", "LA"], "n": [1, 0, 2]}')"""),
    ("more", """to_rows[mod.source()](data='{"city": ["BOS"], "n": [5]}')"""),
    ("gappy", """to_rows[mod.source()](data='{"n": [1, null, 3]}')"""),
    ("people", """to_rows[mod.source()](data='{"first": ["Ada", "Bo"], "last": ["Lovelace", "Bell"]}')"""),
    ("scored", 'double_n[mod.map()](wf["readings"])'),
    ("doubled", 'double_n[mod.map(), mod.name("n")](wf["readings"])'),
]

#: Extra good steps only the corrected workflow needs, before the cases.
CORRECTED_SETUP = [
    ("people_named", 'mod.rename(columns={"first": "name"})(wf["people"])'),
]

CASES = [
    # ── referring to steps ───────────────────────────────────────────────
    Case("bare_name", "Referring to steps",
         'double_n[mod.map()](readings)', "refused", 'readings is not defined. To use the step "readings", write wf["readings"]',
         "A step is only ever wf[\"name\"]; a bare name means nothing.",
         'double_n[mod.map()](wf["readings"])'),
    Case("quoted_name", "Referring to steps",
         'double_n[mod.map()]("readings")', "refused", '"readings" is a string. Did you mean wf["readings"]?',
         "A quoted string is text, never a step.",
         'double_n[mod.map()](wf["readings"])'),
    Case("missing_step", "Referring to steps",
         'double_n[mod.map()](wf["reading"])', "refused", "input 'reading', which is not an earlier step",
         "There's no step called that (a typo), or it hasn't run yet.",
         'double_n[mod.map()](wf["readings"])'),
    Case("two_inputs", "Referring to steps",
         'double_n[mod.map()](wf["readings"], wf["more"])', "refused", 'a step reads one input: to combine steps use join',
         "A step reads one input. Reading several is a combine.",
         'stack(wf["readings"], wf["more"])'),

    # ── tools and modifiers ──────────────────────────────────────────────
    Case("unknown_tool", "Tools and modifiers",
         'dubble_n[mod.map()](wf["readings"])', "refused", "'dubble_n' is not in this workflow's catalog",
         "The tool name is misspelt.",
         'double_n[mod.map()](wf["readings"])'),
    Case("unknown_modifier", "Tools and modifiers",
         'double_n[mod.mapp()](wf["readings"])', "refused", "no modifier 'mapp'",
         "The modifier name is misspelt.",
         'double_n[mod.map()](wf["readings"])'),
    Case("misspelt_setting", "Tools and modifiers",
         'double_n[mod.map(nme="doubled")](wf["readings"])', "refused", "map takes no parameter 'nme'; it accepts name",
         "map has no setting nme.",
         'double_n[mod.map(), mod.name("doubled")](wf["readings"])'),
    Case("missing_setting", "Tools and modifiers",
         'double_n[mod.map(), mod.retry()](wf["readings"])', "refused", 'retry needs times= — it has no default',
         "retry has no default number of tries.",
         'double_n[mod.map(), mod.retry(times=2)](wf["readings"])'),
    Case("setting_is_a_step", "Tools and modifiers",
         'mod.sort(by=wf["readings"])(wf["readings"])', "refused", "sort's by= reads 'readings', which holds DataFrame; it must be str",
         "A modifier's settings are literals: sort by a column name.",
         'mod.sort(by="n")(wf["readings"])'),
    Case("not_a_literal", "Tools and modifiers",
         'greet[mod.map()](wf["readings"], name=str.upper("ada"))', "refused", "str.upper is not a tool",
         "An argument is a literal or a step — the formula bar runs no code. Every argument "
         "given, nothing gives the rows, so the fix is one call (D72).",
         'greet[mod.source()](name="ADA")'),

    # ── columns and types ────────────────────────────────────────────────
    Case("missing_column", "Columns and types",
         'mod.select(columns=["score"])(wf["readings"])', "refused", "select names 'score', which the input does not have (it has city, n)",
         "readings has no score column.",
         'mod.select(columns=["n"])(wf["readings"])'),
    Case("parameter_not_a_column", "Columns and types",
         'greet[mod.map()](wf["people"])', "refused", "greet() needs 'name', which 'people' does not have (it has first, last)",
         "greet reads the column called name, or the one text column; people "
         "has two (first, last). Rename one (people_named), or bind it: "
         "name=wf['people'][cols['first']].",
         'greet[mod.map()](wf["people_named"])'),
    Case("zip_shares_a_column", "Columns and types",
         'zip_(wf["readings"], wf["doubled"])', "refused", "zip_: 'n' is in both 'readings' and 'doubled'; rename one",
         "doubled names its result n, like the readings' own n; side by side, one "
         "would have to win. Give the result its own name.",
         'zip_(wf["readings"], wf["scored"])'),
    Case("nullable_column", "Columns and types",
         'add_one[mod.map()](wf["gappy"])', "refused", 'gappy.n can be None, but add_one() takes n: int; accept int | None, or filter the Nones first',
         "gappy.n has a gap, but add_one takes n: int. Use a tool that "
         "accepts int | None.",
         'add_one_or_zero[mod.map()](wf["gappy"])'),
    Case("table_returns_text", "Columns and types",
         'describe_text[mod.pipe()](wf["readings"])', "fails", 'table expects a DataFrame back, got str',
         "mod.pipe() makes the tool's DataFrame the step's grid; this tool "
         "returns a sentence.",
         'describe_rows[mod.pipe()](wf["readings"])'),

    # ── runs, but warns ──────────────────────────────────────────────────
    Case("argument_hides_column", "Columns and types",
         'label[mod.map()](wf["readings"], city="Paris")', "refused", "no argument gives them",
         "city=\"Paris\" would be used for every row and the city column ignored: refused, not "
         "warned (D72; 1.x ran it with a warning).",
         'label[mod.map()](wf["readings"])'),

    # ── runs, but rows fail ──────────────────────────────────────────────
    Case("uncaught_failure", "Runs, but rows fail",
         'reciprocal[mod.map()](wf["readings"])', "fails", 'ZeroDivisionError: division by zero',
         "NYC's n is 0. A failure nothing catches stops Run All.",
         'reciprocal[mod.map(), mod.try_except(default=0.0)](wf["readings"])'),
]
