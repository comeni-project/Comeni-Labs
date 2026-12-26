# One Condition Parser Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A rule's `when` is read once, at load, into typed objects that every reader asks; each
measured-fact kind and each route is one class in one registry; port filling, emitting and the
goal's facts each have one home.

**Architecture:** `comeni-core` gains `logic/condition.py` (`Expectation`, one class per test,
`EXPECTATIONS`, `When`; it replaces `logic/when.py`) and `declared/fact_kinds.py` (`FactKind`, one
class per `MeasurementKind`, `FACT_KINDS`). `spell/routes.py` gains `Route` and `ROUTES`;
`spell/directives.py` gains `Unit` and `UNITS`. `mendel-compiler` gains `emission.py` and a `Call`
in `emit.py`. Models hold `When`, which serializes back to the text as written.

**Tech Stack:** Python 3, Pydantic v2, pytest, Nextflow/Groovy text.

**Spec:** [one condition parser](../specs/2026-12-21-one-condition-parser-design.md).

## Global Constraints

- **Research before each task** (operator, 2026-12-22): run the `code-health` skill on the task's
  code first. Read `.claude/skills/code-health/references/smells.md`, look up the principle and the
  named refactoring the task applies, and name both in the commit message. Run it again on the
  branch when the plan ends.
- Each fix starts as a failing test, run and seen to fail for the stated reason. A guard gets a
  row in `tests/fixtures/guard-ledger.md` recording how it was broken and that it failed.
- Pure packages (`comeni-core`, `mendel-resolver`, `mendel-compiler`, `mendel-authoring`,
  `comeni-flow`) do no network I/O.
- `tests/golden/example/main.nf`, `tests/golden/spine/main.nf` and
  `tests/fixtures/pipeline-v11/pipeline.yml` do not change. `tests/artifact/test_pipeline_v11.py`,
  `tests/artifact/test_starter.py` and `tests/emit/test_fan_in.py` hold them; run them, and
  `git diff --exit-code tests/golden tests/fixtures`, in every task that touches emission or models.
- Rules and contracts dump to the bytes they load from, so `digest_of` does not move.
  `make client` produces no diff in `frontend/src/api`.
- Tests do not import other test modules; shared helpers go in `tests/support/` or the
  package's `*_tests.py` module (`packages/mendel-resolver/tests/mendel_resolver_tests.py`).
- **Test commands.** Pure-package tests run by path: `uv run pytest packages/comeni-core/tests
  packages/mendel-resolver/tests packages/mendel-compiler/tests -q`, plus named files under
  `tests/` that have no database fixtures (`tests/guards`, `tests/registry`, `tests/emit/<file>`,
  `tests/artifact/<file>`). Anything in `mendel-api`, `mendel-agent` or `wiener-api` runs only
  through `make test-db && make test`, after confirming the database URLs. Never run bare
  `uv run pytest` over `packages/`.
- New diagnostics are declared in `packages/comeni-core/src/comeni_core/diagnostics.yml` and
  emitted through `coded()`; regenerate `docs/reference/pipelines/diagnostics.md` with
  `uv run python tools/generate_diagnostics_doc.py`.
- No registry change is needed (v0.9.2 uses `{}`, `">= 70"`, `"< 70"`; no contract has
  `constraints`; quast has `produced_when`). If a task finds one, stop and add a separate registry
  step to this plan's ledger.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Stay on
  `feat/one-source-of-truth`; do not push.

## Review Focus

1. `">= 70.0"` on an integer fact: loads, matches 100, and the run-time condition is unchanged.
2. `"< beta"`, `{not: x, in: [y]}`: refused at load, with the file, decision and fact named.
3. `> 70` with `< 70` on one fact: MD0311 names 70.
4. A pipeline built before and after: `main.nf`, `nextflow.config` and `pipeline.yml` identical.
5. A rule or contract dumped after load: the same JSON, so digests do not move.
6. Text people and the agent read about a condition (module page, agent tool output, router
   excerpts): unchanged.
7. A new `MeasurementKind` member with no class: a test fails, not the run.

---

### Task 1: The goal's facts, one list (X16)

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/goal/premise.py`
- Modify: `packages/comeni-core/src/comeni_core/logic/when.py` (`GOAL_SHAPED`)
- Modify: `packages/mendel-resolver/src/mendel_resolver/rules/format.py` (`_GOAL_FACTS`),
  `rules/validate.py:23,485,500`, `rules/table.py:41,202`, `premises.py:72-117` (`_RESERVED`)
- Create: `tests/guards/test_one_goal_list.py`

**Interfaces:** Produces `REQUIRED_STATES: str`, `GOAL_FACTS: frozenset[str]` in
`comeni_core.goal.premise`.

- [x] **Failing test.** `test_one_goal_list.py::test_the_goal_facts_are_named_once`: walks
  `packages/*/src/**/*.py` with `ast` and collects every string constant `"required_states"`.
  Allowed outside `goal/premise.py`, in an `EXCEPTIONS` dict with reasons: `goal/asked.py` (the
  goal model's field name), `artifact/landed.py` (the list of goal parts not looked for),
  `mendel_api/migration_data/*.py` (frozen migration data). Asserts the scan found hits and that
  every other hit is gone. Also asserts `GOAL_FACTS == frozenset({REQUIRED_STATES})`.
- [x] Run `uv run pytest tests/guards/test_one_goal_list.py -q`. Expected: fails with hits in
  `when.py`, `format.py`, `premises.py` and an `ImportError` for `GOAL_FACTS`.
- [x] Implement: declare both names in `goal/premise.py`; import them in the five modules; delete
  `GOAL_SHAPED`, `_GOAL_FACTS`, `_RESERVED`. Leave the excepted modules alone.
- [x] Run the guard and `uv run pytest packages/comeni-core/tests packages/mendel-resolver/tests -q`.
  Expected: pass.
- [x] Break it once (put the literal back in `format.py`), see the guard fail, restore; ledger row.
- [x] Commit: `refactor: the goal's when facts are listed once`.

### Task 2: One class per measured-fact kind (X15)

**Files:**
- Create: `packages/comeni-core/src/comeni_core/declared/fact_kinds.py`
- Modify: `packages/comeni-core/src/comeni_core/declared/measurement.py` (`check` delegates;
  delete `coerce`)
- Modify: `packages/comeni-core/src/comeni_core/declared/contract.py` (`ParamDomain.refuse`
  delegates; a validator refuses unsettable kinds)
- Create: `packages/comeni-core/tests/test_fact_kinds.py`
- Modify: message assertions in `packages/comeni-core/tests/test_measurement.py:95,108,267`,
  `packages/mendel-resolver/tests/test_rules.py:660`, and any other found by
  `grep -rn "is not a declared value\|is a boolean, got\|is an integer, got\|is a number, got\|has minimum\|has maximum\|coerce" packages/*/tests tests`

**Interfaces:** Produces `FactKind`, `IntegerKind`, `NumberKind`, `BooleanKind`, `EnumKind`,
`KeyKind`, `SampleRefKind`, `FACT_KINDS: Mapping[MeasurementKind, FactKind]`,
`fact_kind(kind: MeasurementKind) -> FactKind`, `OVERLAY_VALUE`. Class attributes `ordered`,
`whole`, `row_only`, `refers_to_row`, `settable`, `python_type`, `TEXT`; methods `refuse`,
`points`, `bounded`, `fits`, `cell_groovy` (signatures in the spec). No `parse_text`: nothing in
production reads a fact from text.

- [x] **Failing tests** in `test_fact_kinds.py`:
  - `test_every_kind_has_one_class`: `set(FACT_KINDS) == set(MeasurementKind)` and each value's
    `kind` is its key.
  - `test_param_domain_and_measurement_check_give_one_answer`: for a table covering every branch
    (enum outside its values, boolean given text, number given text, integer given 1.5, below
    minimum, above maximum), `ParamDomain(kind=…, …).refuse("m", v)` equals the text of the
    `BadMeasurementValueError` from `MeasurementRegistry.check("m", v)`, and both equal the
    `ParamDomain` wording in the spec's table (`"m has minimum 1, and 0 is below it"`,
    `"m accepts a, b, and 'x' is none of them"`, …).
  - `test_a_row_only_kind_is_no_setting`: `ParamDomain(kind="key")` raises `ValidationError`.
  - `test_ordered_kinds_are_the_numbers`: `{k for k, c in FACT_KINDS.items() if c.ordered} ==
    {INTEGER, NUMBER}`.
- [x] Run `uv run pytest packages/comeni-core/tests/test_fact_kinds.py -q`. Expected: `ImportError`.
- [x] Implement `fact_kinds.py`. `refuse` holds today's branches, one per class, in `ParamDomain`'s
  wording for every branch (the spec lists the pairs). `MeasurementRegistry.check(measurement_id,
  value)` keeps the list and scope handling and the `row_only` refusal, and calls
  `fact_kind(m.kind).refuse(measurement_id, value, values=m.values, minimum=m.minimum,
  maximum=m.maximum)`, raising on a reason. `ParamDomain.refuse(name, value)` calls the same. Add a
  `model_validator` to `ParamDomain` refusing `not fact_kind(self.kind).settable`. Delete
  `MeasurementRegistry.coerce` and its tests.
- [x] Run the new tests and `uv run pytest packages/comeni-core/tests packages/mendel-resolver/tests -q`;
  update the message assertions listed above. Then `make test-db && make test` (stated facts reach
  the API with these messages). Expected: pass.
- [x] Commit: `refactor: one class per measured-fact kind`.

### Task 3: The samplesheet cell parse from the kind (X15)

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/declared/fact_kinds.py` (`cell_groovy`)
- Modify: `packages/mendel-compiler/src/mendel_compiler/sheet.py:118-125,168-198,421`
- Modify: `packages/comeni-core/tests/test_fact_kinds.py`

**Interfaces:** Consumes `fact_kind`. Produces `FactKind.cell_groovy(*, where: str, listed: str,
minimum: float | None, maximum: float | None) -> str`. `_stated_cell(fact)` becomes
`fact_kind(fact.kind).cell_groovy(...)`; `_references` (`:125`) selects with
`fact_kind(f.kind).refers_to_row`; `:421` likewise asks the class.

- [x] **Failing tests:** `test_each_kind_spells_its_cell`: for each kind, `cell_groovy(...)` for a
  fixed `where`/`listed`/bounds equals the string `sheet._stated_cell` returns today (record the
  six strings as literals in the test before changing `sheet.py`).
  `test_the_cell_pattern_is_the_class_pattern`: `IntegerKind.TEXT` and `KeyKind.TEXT` appear in
  their `cell_groovy` output.
- [x] Run `uv run pytest packages/comeni-core/tests/test_fact_kinds.py -q`. Expected:
  `AttributeError: cell_groovy`.
- [x] Implement: move the branches of `_stated_cell` into the classes (`_Ordered` holds the bounds
  wrapper and `_shown`); `sheet.py` keeps `literal()` and passes `listed`.
- [x] Run the tests, `uv run pytest tests/emit/test_samplesheet.py tests/emit/test_fan_in.py
  tests/artifact/test_pipeline_v11.py tests/artifact/test_starter.py -q` and the golden diff.
  Expected: pass, no diff.
- [x] Commit: `refactor: a samplesheet cell is parsed as its kind says`.

### Task 4: No branch on a measured-fact kind outside its class (X15)

**Files:**
- Modify: `packages/mendel-resolver/src/mendel_resolver/cases.py:18,55-85,112-125` (`ORDERED`,
  `_points`, `_bounded`, `_OTHER` → `OVERLAY_VALUE`)
- Modify: `packages/mendel-resolver/src/mendel_resolver/rules/validate.py:33,185-188,195,410`
- Modify: `packages/mendel-resolver/src/mendel_resolver/layers.py:298-299`, `at_run.py:366,373`,
  `premises.py:232`, `resolve.py:769`
- Modify: `packages/comeni-core/src/comeni_core/declared/measurement.py:101`,
  `declared/constraints.py:290-296`, `artifact/materialise.py:216,555`
- Modify: `packages/mendel-api/src/mendel_api/services/rules_ai.py:45` (`TESTABLE`),
  `services/proposals.py:122`
- Modify: `tools/generate_types.py:23-25,71` (`_RETURN` → `FactKind.python_type`)
- Create: `tests/guards/test_one_fact_kind.py`

**Interfaces:** Consumes `FactKind.ordered`, `whole`, `row_only`, `python_type`, `points`,
`bounded`, `fits`. `cases._points` becomes `fact_kind(kind).points(cuts, values, extensible)` with
`cuts` gathered by the existing code for now (Task 7 moves it to `Expectation.cuts`).
`rules_ai.TESTABLE` becomes `tuple(k for k, c in FACT_KINDS.items() if not c.row_only)`.

- [x] **Failing test:** `test_one_fact_kind.py::test_no_module_branches_on_a_fact_kind`: AST walk
  of `packages/*/src` and `tools/`. Flag every attribute `MeasurementKind.<MEMBER>` anywhere, and
  every `Compare` whose one side is an attribute chain ending `.kind.value` and whose other side is
  a string constant that is a `MeasurementKind` value. Outside `fact_kinds.py` and the enum's own
  module, allowed only in an `EXCEPTIONS` dict keyed by `(file, function)` with reasons: the join
  checks in `layers.py` (`Join.BY_KEY` names the kind it needs). Assert the scan saw files and the
  flagged set equals the exceptions.
- [x] Run `uv run pytest tests/guards/test_one_fact_kind.py -q`. Expected: fails listing
  `cases.py`, `validate.py` (three sites), `at_run.py`, `premises.py`, `resolve.py`,
  `measurement.py`, `constraints.py`, `materialise.py` (two), `rules_ai.py`, `proposals.py`,
  `sheet.py` (if Task 3 left any), `generate_types.py`, `layers.py:298`.
- [x] Implement each site with the class attribute or method; delete both `_ORDERED`/`ORDERED`
  sets and the `fits` dict (`validate.py:185`) in favour of `fact_kind(kind).fits(fact_kind(domain.kind))`.
  `generate_types.py` writes `fact_kind(k).python_type` and skips kinds where it is `None`.
- [x] Run the guard, `uv run pytest packages/comeni-core/tests packages/mendel-resolver/tests -q`,
  `uv run python tools/generate_types.py --check`, then `make test-db && make test`. Expected: pass.
- [x] Break it once (restore `ORDERED` in `cases.py`), see it fail, restore; ledger row.
- [x] Commit: `refactor: fact kinds are asked, not branched on`.

### Task 5: Expectations, one class per test (X2)

**Files:**
- Create: `packages/comeni-core/src/comeni_core/logic/condition.py`
- Modify: `packages/comeni-core/src/comeni_core/diagnostics.yml` (add `MD0350`)
- Modify: `docs/reference/pipelines/diagnostics.md` (regenerated)
- Create: `packages/comeni-core/tests/test_condition.py`

**Interfaces:** Produces `PredicateError(ValueError)` (moved here; `logic/when.py` re-imports it
until Task 8), `ConditionError(PredicateError)`, `Expectation` (abstract `claims`, `read`, `holds`,
`at_run(fact) -> AtRunCondition`; concrete `positive`, `about_presence`, `literals`, `cuts`,
`probes`, `refusal(kind) -> str | None` (uncoded), `words`, `__str__`), `Absent`, `Present`, `Not`,
`In`, `Compare`, `Equals`, `EXPECTATIONS`, `MISSING`, `expectation(raw) -> Expectation`. `MD0350`:
emitted_by core, concern routing, says "a `when` comparison does not compare a number", fires_on
[build, upgrade], refuses true.

- [x] **Failing tests** in `test_condition.py`:
  - `test_each_shape_is_claimed_by_exactly_one_class`: for `"absent"`, `"present"`,
    `{"not": "a"}`, `{"in": ["a"]}`, `">= 70"`, `"< beta"`, `"fast"`, `True`, `3`,
    `"alignment.cram"`: exactly one class in `EXPECTATIONS` has `claims(raw)` true, and it is the
    expected one (`"< beta"` is claimed by `Compare`, which then refuses it in `read`).
  - `test_nothing_claims_a_mixed_mapping`: no class claims `{"not": "a", "in": ["b"]}` or
    `{"between": [1, 2]}`; `expectation()` of each raises `ConditionError` with `"MD0305"`.
  - `test_not_with_a_list_is_refused`: `expectation({"not": ["a", "b"]})` raises `"MD0305"`.
  - `test_a_decimal_boundary_compares_an_integer`: `expectation(">= 70.0").holds(100) is True`,
    `.holds(69) is False`, `.at_run("n") == AtRunCondition(fact="n", test=AtRunTest.GE,
    operand=[70.0])`.
  - `test_a_comparison_needs_a_number`: `expectation("< beta")` raises `ConditionError` with
    `"MD0350"`.
  - `test_a_comparison_refuses_a_text_value`: `expectation("< 70").holds("x")` raises
    `PredicateError` with `"MD0350"`.
  - `test_an_expectation_is_returned_unchanged`: `expectation(e) is e` for a parsed `e`.
  - `test_the_source_is_kept_and_printed`: for every shape, `.source == raw` and
    `str(expectation(raw)) == str(raw)`.
  - `test_refusal_by_kind`: `expectation(">= 70.5").refusal(IntegerKind())` and
    `expectation(">= 70").refusal(EnumKind())` are non-empty and carry no `MD` code;
    `expectation(">= 70.0").refusal(IntegerKind()) is None`.
  - `test_missing_passes_only_absent`: `holds(MISSING)` is true for `Absent` only.
  - `test_presence_tests_say_so`: `about_presence()` is true for `Absent`, `Present` only.
  - `test_at_run_is_todays_spelling`: for each valid shape, `.at_run("f")` equals
    `comeni_core.plan.at_run.condition_of("f", raw)`.
- [x] Run `uv run pytest packages/comeni-core/tests/test_condition.py -q`. Expected: `ImportError`.
- [x] Implement `condition.py` and declare `MD0350`; regenerate the diagnostics page. `Compare`
  holds `op: str` and `literal: float`; the operator table lives here only. `expectation()` returns
  an `Expectation` unchanged, otherwise collects the classes that claim `raw`, raises MD0305 for
  none, and asserts there is not more than one.
- [x] Run the tests and `uv run python tools/generate_diagnostics_doc.py --check`. Expected: pass.
- [x] Commit: `feat: a when condition is one typed expectation`.

### Task 6: `When`, and matching through it (X2: the crash)

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/logic/condition.py` (add `When`)
- Modify: `packages/comeni-core/src/comeni_core/logic/when.py` (`matches` and `tier_of_row`
  delegate to `When.parse(...)`; `_one`, `_comparable`, `_OPS` deleted; `PredicateError`
  re-exported from `condition`)
- Modify: `packages/comeni-core/tests/test_when.py` (`:62` expects `PredicateError`, which
  `ConditionError` subclasses: unchanged)

**Interfaces:** Produces `When(Mapping[str, Expectation])` with `parse`, `raw`, `extended`,
`matches`, `tier`, `facts`, `at_run(*, prefix="")`, `words`, `__str__`, `__repr__`,
`__get_pydantic_core_schema__`, `__get_pydantic_json_schema__`. `When.parse` accepts values that
are raw or already `Expectation`s, and prefixes a `ConditionError` with its fact
(`"<fact>: MD0350 …"` keeps the code first: write `coded(code, f"{fact!r}: …")`).

- [x] **Failing tests** in `test_when.py`:
  - `test_a_decimal_boundary_on_an_integer_fact_matches`: `matches({"read_length": ">= 70.0"},
    {"read_length": _F(100)}) is True` (today: `TypeError`).
  - `test_a_word_comparison_is_refused_not_compared`: `matches({"grade": "< beta"},
    {"grade": _F("alpha")})` raises `ConditionError` with `"MD0350"` and `"grade"` (today: `True`).
  - `test_when_round_trips`: for `{"a": ">= 70.0", "b": {"in": [1, 2]}, "c": "absent"}`,
    `When.parse(x).raw() == x` with the same key order; a pydantic model with a `When` field
    (`default_factory=When`) dumps with `model_dump(mode="json")` and `model_dump_json()` to the
    input; `str(When.parse(x)) == str(x)`.
  - `test_when_takes_parsed_expectations`: `When.parse({**When.parse({"a": "present"}),
    "b": 3})["a"]` is the same `Present`.
  - `test_when_extended`: `When.parse({"a": 1}).extended({"b": "absent"}).raw() == {"a": 1,
    "b": "absent"}`.
  - `test_when_json_schema_is_unchanged`: the JSON schema of a model with a `When` field equals
    that of the same model with `dict[str, ParamValue | dict[str, ParamValue | list[ParamValue]]]`.
- [x] Run `uv run pytest packages/comeni-core/tests/test_when.py -q`. Expected: the first fails with
  `TypeError`, the second returns `True`, the others `ImportError`.
- [x] Implement `When`; the cohort check (MD0312, skipped for `GOAL_FACTS`) moves into
  `When.matches`. `matches`/`tier_of_row` become one-line wrappers.
- [x] Run `uv run pytest packages/comeni-core/tests packages/mendel-resolver/tests
  tests/emit/test_at_run_agreement.py tests/registry -q`. Expected: pass.
- [x] Commit: `fix: a when condition is read one way at build time`.

### Task 7: Rule rows hold `When`; the resolver asks it (X2)

**Files:**
- Modify: `packages/mendel-resolver/src/mendel_resolver/rules/format.py` (`DecisionRow.when: When
  = Field(default_factory=When)`; delete `_OPS`, `_comparison`, `Predicate`, `DecisionRow.matches`)
- Modify: `rules/__init__.py:24,29,43` (drop the `Predicate` and `_comparison` re-exports)
- Modify: `rules/table.py:108-122` (`parse()` wraps `ValidationError` from
  `Derivation.model_validate` and `Decision.model_validate` as `RuleValidationError` naming the
  file, the decision key read from the raw block, and the first error's message)
- Modify: `rules/validate.py:475-520` (`row.when[fact].refusal(fact_kind(kind))`, coded MD0310
  here, for declared and derived facts; the `{not: list}` check is gone, `Not.read` does it)
- Modify: `cases.py` (cuts from `Expectation.cuts()`), `at_run.py:321-358` (delete `_spelled`;
  `rows_of` uses `row.when[key].holds(...)` and `row.when[key].at_run(key)` per fact, since it
  keeps some facts and substitutes others), `router.py:777,813,835` (print through `__str__`),
  `proposals.py:188` (`row.model_copy(update={"when": row.when.extended(dict.fromkeys(missing,
  "absent"))})`), `premises.py`, `table.py`, `router.py`, `proposals.py` (callers of
  `matches`/`tier_of_row` → `When` methods)
- Modify: readers outside the resolver that print a rule's `when`:
  `mendel_api/services/module_page.py:219`, `mendel_api/services/data/kinds.py:186`,
  `mendel_agent/read.py:211-218`; they keep `str(test)`, which `__str__` makes today's text
- Modify: `packages/mendel-resolver/tests/test_rules.py`, `test_cases.py`, `test_at_run.py`,
  `test_proposals.py`

**Interfaces:** Consumes `When`, `Expectation.cuts`, `refusal`, `at_run`, `holds`, `positive`,
`extended`.

- [x] **Failing tests** in `test_rules.py`:
  - `test_a_word_comparison_is_refused_at_load`: loading a table whose row has
    `when: {grade: "< beta"}` raises `RuleValidationError` with `"MD0350"`, the file name, the
    decision key and `grade` in the text.
  - `test_not_with_in_is_refused_at_load`: `when: {grade: {not: a, in: [b]}}` raises
    `RuleValidationError` with `"MD0305"`.
  - `test_a_derived_integer_with_a_decimal_boundary_is_refused`: a derivation of kind integer
    tested with `">= 70.5"` raises `"MD0310"` (today: loads).
  - `test_a_rule_row_dumps_as_written`: `DecisionRow.model_validate({"when": {"n": ">= 70.0"},
    "then": 1}).model_dump(mode="json")["when"] == {"n": ">= 70.0"}`.
  - The existing `:1252` (`RuleValidationError`, `MD0305.*strandedness.*`in``) must still pass.
  In `test_at_run.py`: `test_a_run_time_row_spells_its_condition_once`: the `AtRunRow.when` for
  `{read_length: ">= 70"}` is `[AtRunCondition(fact="read_length", test=GE, operand=[70.0])]`.
  In `test_proposals.py`: `test_a_row_widened_with_absent_facts_still_matches`: a proposal row
  extended at `proposals.py:188` is a `DecisionRow` whose `when` is a `When`, matches a profile
  missing those facts, and dumps the added `absent`s.
- [x] Run `uv run pytest packages/mendel-resolver/tests -q`. Expected: the three refusal tests fail
  (no refusal, or a `ValidationError`); the proposal test fails on `.matches` of a dict.
- [x] Implement.
- [x] Run `uv run pytest packages/mendel-resolver/tests packages/comeni-core/tests tests/registry
  tests/emit/test_at_run_agreement.py tests/artifact/test_pipeline_v11.py
  tests/artifact/test_starter.py -q`, the golden diff, then `make test-db && make test` (module
  page, agent read tool, data kinds). Expected: pass, no diff.
- [x] Commit: `fix: rule conditions are parsed once, when the rule loads`.

### Task 8: Contract conditions hold `When`; core readers ask it (X2)

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/declared/contract.py`: `ConstraintRow.when`,
  `Group.when` (`:532`), `OutputPort.produced_when` (`:209`, and its serializer at `:238`) and
  `InputPort.select` (`:103`) become `When` / `When | None`; `InputPort` gains a validator keeping
  `select`'s keys `MeasurementId`s and its expectations to `about_presence()` or `Equals`;
  `_when_keys` (`:536-555`) asks `expectation.about_presence()`; `_types_named` (`:560`) reads
  `literals()`; `check_against` (`:640-648`) passes `When`s
- Modify: `declared/constraints.py`: `:81,86` (`{key: PRESENT, **group.when}` → `group.when` with
  the presence test added through `When.parse`), `as_type`, `condition_words` (`:116-124`),
  `_subject`, the sample-row words (`:138-145`), `:251` (`matches(group.when, …)` →
  `group.when.matches(...)`), `_literals` → `Expectation.probes()`, `_values`
- Modify: `artifact/materialise.py:470-476,558-570,622-628` (`_select`, fact rows →
  `When.at_run(prefix="fact.")`)
- Modify: `plan/at_run.py` (delete `condition_of`, `_ORDERED_TESTS`; move Task 5's
  `test_at_run_is_todays_spelling` to compare against recorded literals first)
- Delete: `logic/when.py`; `Fact` and `PredicateError` live in `condition.py`
- Modify: callers of `logic.when`: `declared/constraints.py:30`, resolver `cases.py`,
  `proposals.py`, `premises.py`, `rules/table.py`, `rules/validate.py`, `router.py`, `at_run.py`;
  tests `packages/comeni-core/tests/test_when.py` (rename `test_condition_when.py`, use `When`),
  `tests/emit/test_at_run_agreement.py:14`, `tests/registry/test_varies.py:46,71`
- Modify: `mendel_api/services/build.py:586-588` (iterates `group.when` keys: unchanged, check)
- Create: `packages/comeni-core/tests/fixtures/contract-with-conditions.yml` (a contract with
  `constraints`, `groups`, `select`, `produced_when` and an `{in: […]}` value)

**Interfaces:** Consumes `When.at_run(prefix=…)`, `Expectation.about_presence`, `words`, `literals`,
`probes`.

- [x] **Failing tests:**
  - `test_contract_constraints.py::test_a_contract_row_with_not_and_in_is_refused`: a contract
    whose constraint row has `when: {param.mode: {not: a, in: [b]}}` fails to load with `"MD0305"`
    (today: loads, read `in`-first).
  - `test_contract_constraints.py::test_a_group_row_reads_its_condition`: a contract with a
    group whose `when` is `{param.mode: fast}` builds rows (`constraints.py:81`) whose `when` is a
    `When` holding a `Present` and an `Equals`, and the group still applies in a setup with
    `mode = fast`.
  - `test_contract_constraints.py::test_a_given_condition_still_loads`: a contract with
    `produced_when: {given.reference: present}` loads (guards `_when_keys`).
  - `test_contract_constraints.py::test_select_keeps_its_grammar`: `select: {status: tumor}` and
    `{control: present}` load; `select: {depth: ">= 10"}` and `select: {"Bad Id": x}` are refused.
  - `test_digest.py::test_conditions_do_not_move_a_digest`: `digest_of(contract)` for
    `registry/tools/nf-core/quast/contract.yml` and the new fixture equals digests recorded as
    literals in the test before this task's implementation.
  - `test_constraints_evaluate.py::test_a_sample_rule_reads_its_condition_once`: the
    `SampleRule.when` for a `fact.paired: true` row equals `[AtRunCondition(fact="paired",
    test=EQ, operand=[True])]`.
  - `test_constraints_check.py::test_condition_words_are_unchanged`: `condition_words` for
    `given.`, `param.` and `type.` conditions (with `{in:}` and `{not:}`) equals today's text,
    recorded as literals.
- [x] Run `uv run pytest packages/comeni-core/tests -q`. Expected: the first loads (no error);
  the group and select tests fail on types; the digest and words tests pass (they guard the move).
- [x] Implement; no core module reads a raw condition.
- [x] Run `uv run pytest packages/comeni-core/tests packages/mendel-resolver/tests
  packages/mendel-compiler/tests tests/emit/test_at_run_agreement.py tests/registry
  tests/artifact/test_pipeline_v11.py tests/artifact/test_starter.py tests/emit/test_fan_in.py -q`,
  the golden diff, `make client` with `git diff --exit-code frontend/src/api`, then
  `make test-db && make test`. Expected: pass, no diff.
- [x] Commit: `fix: contract conditions are parsed once, when the contract loads`.

### Task 9: One coverage algorithm (X2)

**Files:**
- Modify: `packages/mendel-resolver/src/mendel_resolver/rules/validate.py` (delete
  `_sole_premise`, `_uncovered_interval`, `_uncovered_values`, `_check_exhaustive`; drop
  `len(facts) > 1` at `:563`; apply `fact_kind(kind).bounded(...)` to a declared fact's points, as
  `cases()` does; MD0311 adds the overlay hint when the gap is `OVERLAY_VALUE`)
- Modify: `packages/mendel-resolver/src/mendel_resolver/rules/table.py:226` (one call)
- Modify: `packages/mendel-resolver/tests/test_rules.py`, `test_cases.py`

**Interfaces:** `check_table(decision, *, measurements, derived) -> list[str]` unchanged.

- [x] **Failing tests** in `test_rules.py`:
  - `test_strict_bounds_leave_the_boundary_uncovered`: rows `"> 70"` and `"< 70"` on
    `read_length` (integer) raise `"MD0311"` naming `read_length = 70` (today: loads).
  - `test_an_extensible_enum_needs_a_catch_all`: rows naming every value of an extensible enum
    raise `"MD0311"` with the overlay hint.
  - `test_a_declared_minimum_is_no_gap`: rows `">= 0"` on a fact declared `minimum: 0` load (the
    enumeration must not try −1).
  - `test_one_fact_boolean_and_equality_tables_are_checked`: a boolean table naming only `true`,
    and an integer table `{n: 1}`, `{n: 2}`, each raise `"MD0311"`.
  Update, not add: `test_a_gap_in_an_ordered_domain_is_refused` (`:574`, matches
  `"between 50 and 70"`; now the enumerated value) and the docstring of
  `test_two_complementary_comparisons_are_exhaustive` (`:560`, which describes the deleted logic;
  the test itself still passes). `test_rows_over_several_premises_are_checked_for_completeness`
  (`:638`) stays as is.
- [x] Run `uv run pytest packages/mendel-resolver/tests/test_rules.py -q`. Expected: the strict,
  boolean and equality tests load cleanly (no refusal).
- [x] Implement.
- [x] Run `uv run pytest packages/mendel-resolver/tests tests/registry -q`, then
  `make test-db && make test` (rule fixtures outside the resolver). Expected: pass.
- [x] Commit: `fix: one coverage check for one fact or several`.

### Task 10: Guard: nothing outside the parser reads a condition (X2)

**Files:**
- Create: `tests/guards/test_one_condition_parser.py`

- [x] **Test:** `test_no_module_reads_a_condition_raw`: AST walk of `packages/*/src`; outside
  `comeni_core/logic/condition.py` and `comeni_core/plan/at_run.py` (`AtRunTest` values), flag:
  string constants `">="`, `"<="`, `">"`, `"<"` in a `Dict`, `Set`, `Tuple` or `Compare`;
  subscripts and `.get(...)` with the constants `"in"` or `"not"`; `Compare` nodes testing
  `"absent"`/`"present"`. An `EXCEPTIONS` dict keyed by `(file, function)` names each other hit with
  its reason: Groovy text in `emit.py`; `measurement.py`'s `meta_values[].when` (a value
  translation, not a condition); `mendel_forge/proposals/checks.py:154` (presence of
  `produced_when` in raw YAML before it is a model). Assert the scan saw files and nothing else is
  flagged.
- [x] Show it fails: add a scratch worktree outside the repository at the commit before Task 5
  (`git worktree add <scratch> <sha>`), copy the guard in, run it, record the hits (every reader
  in the spec's table), and remove the worktree with `git worktree remove`.
- [x] Run on the branch: `uv run pytest tests/guards/test_one_condition_parser.py -q`. Expected: pass.
- [x] Ledger row; commit: `test: guard that one parser reads a when condition`.

### Task 11: Port filling, one function (X16)

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/declared/contract.py` (`fills`,
  `Alternative.accepts`)
- Modify: `packages/comeni-core/src/comeni_core/declared/registry.py:121-125` (`producers_of`)
- Modify: `packages/mendel-resolver/src/mendel_resolver/compatibility.py:68`,
  `router.py:128,184,503,537`, `resolve.py:120,545,619,625`, `validate.py:131-135`
- Modify: `packages/mendel-api/src/mendel_api/services/registry_choices.py:84`,
  `services/candidates.py:140-144`
- Create: `tests/guards/test_one_port_fill.py`; modify `packages/comeni-core/tests/test_alternatives.py`

**Interfaces:** Produces `fills(type_id: str, states: Iterable[str], wanted_type: str,
wanted_states: AbstractSet[str]) -> bool` and `Alternative.accepts(self, type_id: str, states:
Iterable[str]) -> bool`.

- [x] **Failing tests:** `test_alternatives.py::test_an_alternative_accepts_its_type_with_more_states`
  (`Alternative(type_id="a.b", states={"s"}).accepts("a.b", ["s", "t"]) is True`; `accepts("a.b",
  [])` and `accepts("a.c", ["s"])` are false). `test_one_port_fill.py::test_port_filling_is_asked_of_the_alternative`:
  AST walk of `packages/*/src` outside `contract.py`; flag a `Compare` with `<=`, `>=` or a call to
  `issubset`/`issuperset` whose operands' source text mentions `state` on both sides (for example
  `states <= port.state`, `alternative.states <= out.state`). `EXCEPTIONS` keyed by
  `(file, function)`: `mendel_forge/proposals/validate.py` (a type's states against the states its
  declaration allows: another question). Expected flags before the fix: the thirteen sites above.
- [x] Run `uv run pytest packages/comeni-core/tests/test_alternatives.py tests/guards/test_one_port_fill.py -q`.
  Expected: `AttributeError: accepts`; the guard lists the sites.
- [x] Implement; each site calls `accepts` or `fills`. `producers_of` keeps its type index and
  filters with `fills`.
- [x] Run `uv run pytest packages/comeni-core/tests packages/mendel-resolver/tests tests/guards -q`
  and `make test-db && make test`. Expected: pass.
- [x] Ledger row; commit: `refactor: whether an output fills a port is one function`.

### Task 12: One emitting entry point (X16)

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/artifact/bundle.py` (`EMITTED_FILES = (WORKFLOW,
  CONFIG)`)
- Create: `packages/mendel-compiler/src/mendel_compiler/emission.py`
- Modify: `mendel_compiler/pipeline_file.py:22,145,299-301` (`EMITTED_FILES` from `bundle`; keep
  the lazy import, now of `emitted`), `cli/report.py:127-130`, `cli/artifact_verbs.py:99-126`,
  `cli/resolve_verbs.py:183-184`, `gates.py:25-48` (`WORKFLOW`), `__init__.py` (export `emitted`)
- Modify: `packages/mendel-api/src/mendel_api/services/gates.py:124-125`, `drafts.py:435-436,573`,
  `imported.py:89-90`, `bundle.py:83,97-98`
- Modify: `packages/wiener-api/src/wiener_api/services/artifacts.py:242` (`CONFIG`)
- Create: `tests/guards/test_one_emission.py`; `packages/mendel-compiler/tests/test_emission.py`

**Interfaces:** Produces `EMITTERS` and `emitted(pipeline: Pipeline) -> dict[str, str]` in
`mendel_compiler.emission`; `EMITTED_FILES` in `comeni_core.artifact.bundle`. `drafts.Emitted` is
built from `emitted(...)`.

- [x] **Failing tests:** `test_emission.py::test_emitted_is_the_pair_in_order`:
  `tuple(emitted(p)) == EMITTED_FILES == (WORKFLOW, CONFIG)` and the texts equal `emit(p)`,
  `emit_config(p)` for the golden example pipeline. `test_one_emission.py::test_emitted_files_are_named_once`:
  AST walk of `packages/*/src`; the constants `"main.nf"` and `"nextflow.config"` appear only in
  `bundle.py`, with `EXCEPTIONS` for a vendored module's own `main.nf` (`measure_module.py`,
  `mendel_api/services/forge/proposals.py`, `mendel_forge/nfcore/parse.py`,
  `mendel_forge/proposals/assemble.py`, `mendel_agent/forge.py`); and `emit_config` is called only
  from `emission.py`.
- [x] Run `uv run pytest packages/mendel-compiler/tests/test_emission.py tests/guards/test_one_emission.py -q`.
  Expected: `ImportError`; the guard lists the nine sites.
- [x] Implement. Each writer loops `for name, text in emitted(pipeline).items()`. Keep each site's
  staging and stamping as it is.
- [x] Run `uv run pytest packages/mendel-compiler/tests tests/guards -q`, then
  `make test-db && make test`. Expected: pass.
- [x] Ledger row; commit: `refactor: one entry point emits a pipeline's files`.

### Task 13: The emitter keeps a call as a structure (X16)

**Files:**
- Modify: `packages/mendel-compiler/src/mendel_compiler/emit.py` (`Call`; `_call` at `:297`;
  the wrappers at `:340-360`, `:520-530`, `:660-672`, `:695`, `:755-775`, `:800-808`; delete
  `_split_args` `:324` and `_split_first` `:777`)
- Create: `packages/mendel-compiler/tests/test_call.py`

**Interfaces:** Produces `Call(process: str, args: tuple[str, ...])` with `with_arg(n: int, arg:
str) -> Call` and `render() -> str`. `_call(...) -> Call`; `_calls(pipeline) -> list[str]`
unchanged in type (renders at its return).

- [x] **Failing test:** `test_call.py::test_a_bracket_in_a_string_keeps_the_arguments`:
  `Call("P", ('ch_a.map { error("(") }', "ch_b")).with_arg(0, "x").render() == "P(x, ch_b)"`, and
  `not hasattr(emit, "_split_args") and not hasattr(emit, "_split_first")`. If a declared label or
  value can reach a wrapper's `error("…")` with a bracket, add a pipeline-level case too.
- [x] Run `uv run pytest packages/mendel-compiler/tests/test_call.py -q`. Expected: `ImportError: Call`.
- [x] Implement. Wrappers receive a `Call`; statements that are not calls stay strings.
- [x] Run `uv run pytest packages/mendel-compiler/tests tests/emit/test_fan_in.py
  tests/emit/test_fan_out.py tests/emit/test_tables.py tests/emit/test_groups.py
  tests/emit/test_samplesheet.py tests/emit/test_at_run_agreement.py
  tests/artifact/test_pipeline_v11.py tests/artifact/test_starter.py -q` and the golden diff.
  Expected: pass, no diff.
- [x] Commit: `refactor: emitted calls are built, not re-parsed`.

### Task 14: Routes and sized directives as classes (X15)

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/spell/routes.py` (`Route`, four classes,
  `ROUTES`, `route`; `OMITTABLE` derived)
- Modify: `packages/comeni-core/src/comeni_core/spell/directives.py` (`Unit`, `UNITS`;
  `UNIT_TEMPLATES` derived)
- Modify: `declared/contract.py:315-359`, `artifact/pipeline.py:209,429,861`,
  `artifact/materialise.py:636`, `mendel_compiler/conformance.py:512,532`,
  `mendel_compiler/emit.py` (`_ext_scope`'s MD0330 check, `_unit`, `_sized`, `_label_memory` →
  `_label_values(unit: Unit)`, `_sized_at_run`), `mendel_resolver/at_run.py:52-56`
- Create: `packages/comeni-core/tests/test_routes.py`, `tests/guards/test_one_route.py`

**Interfaces:** Produces `Route` (`via`, `omittable`, `keyed`, `carried_in_meta`,
`decided_at_run(template: str | None) -> bool`), `ExtRoute`, `MetaRoute`, `DirectiveRoute`,
`PositionalRoute`, `ROUTES: Mapping[Via, Route]`, `route(via: Via) -> Route`; `Unit(directive,
templates, nextflow_type, label_unit)` with `label_pattern() -> str`, `UNITS: Mapping[str, Unit]`.

- [x] **Failing tests:**
  - `test_routes.py::test_every_route_has_one_class`: `set(ROUTES) == set(Via)`.
  - `test_routes.py::test_what_can_be_decided_in_the_run`: `route(Via.EXT).decided_at_run(None)`
    and `route(Via.DIRECTIVE).decided_at_run("{value} GB")` true; `route(Via.DIRECTIVE)
    .decided_at_run(None)`, `route(Via.META).decided_at_run(None)`,
    `route(Via.POSITIONAL).decided_at_run(None)` false.
  - `test_routes.py::test_a_sized_directive_names_its_unit`: `UNITS["memory"].nextflow_type ==
    "MemoryUnit"`, `UNIT_TEMPLATES == {d: u.templates for d, u in UNITS.items()}`, and
    `re.match(UNITS["memory"].label_pattern(), d)` finds the gigabytes in each `RESOURCE_LABELS`
    memory directive.
  - `test_one_route.py::test_no_module_asks_a_question_of_via`: AST walk; outside `routes.py`, flag
    `Compare` nodes with `is`/`is not`/`==`/`!=` against `Via.<MEMBER>`. `EXCEPTIONS` keyed by
    `(file, function)`, each with its reason: `emit.py` `_meta_injection`, `_check_measuring`,
    `_ext_scope`, `_directive_scope` (each gathers its own route's settings for its place in the
    output).
- [x] Run `uv run pytest packages/comeni-core/tests/test_routes.py tests/guards/test_one_route.py -q`.
  Expected: `ImportError`; the guard lists `contract.py`, `pipeline.py` (three), `materialise.py`,
  `conformance.py`, resolver `at_run.py`, and `emit.py`'s MD0330 test inside `_ext_scope`.
- [x] Implement. MD0330 is raised from one helper that asks `route(setting.via).decided_at_run(
  setting.template)`; `_sized` and `_sized_at_run` render `UNITS[setting.name].nextflow_type`, and
  the fallback reads labels through `_label_values(UNITS[setting.name])`.
- [x] Run `uv run pytest packages/comeni-core/tests packages/mendel-resolver/tests
  packages/mendel-compiler/tests tests/emit/test_star_memory.py tests/guards
  tests/artifact/test_pipeline_v11.py tests/artifact/test_starter.py tests/emit/test_fan_in.py -q`
  and the golden diff. Expected: pass, no diff.
- [x] Ledger row; commit: `refactor: a route and a sized directive are classes`.

### Task 15: Close

**Files:** `CHANGELOG.md`, `docs/notes/audits.md` (X2; X15 and X16 building parts), this plan.

- [x] `make check`, then `make verify` (resolution, emission and the saved schema were touched).
- [x] `CHANGELOG.md`, unreleased, by package: comeni-core (conditions refused at load; MD0350; one
  wording for value checks), mendel-resolver (one coverage check; derived integers checked; four
  table shapes newly refused, listed in the spec).
- [x] Check stored rule proposals in the development data (`mendel_api/services/proposals.py:205`
  re-reads them through `DecisionRow.model_validate`): a stored row with `"< word"` or
  `{not, in}` would no longer read. Record what was found in this plan's ledger.
- [x] Mark X2 fixed and X15, X16 fixed for the building part in `docs/notes/audits.md`, naming
  what remains (other kinds, the browser's integer reading, "is this Claude").
- [x] Tick this plan; record deviations; archive plan and spec beside them when done.
- [x] Commit: `docs: one condition parser, recorded`.

---

## Open

- **The browser's integer reading** (`frontend/src/build/Settings.tsx:41-58`,
  `frontend/src/analysis/build/ToolForm.tsx:184-207`): it uses `Number(label)`. Fixing it needs
  the API to publish `FactKind.TEXT`; not planned here.
- **A per-route emitter.** Task 14 leaves four emitter functions as named exceptions. Moving
  emission onto `Route` would rewrite most of `emit.py`.
- **Join kinds in `layers.py`** stay as guard exceptions: `Join` names the fact kind it needs. A
  `Join` class per kind would remove them; it is outside this audit's findings.

Closed by the review (2026-12-21): `registry_lint.py` does not read `when`; `mendel-forge` reads
`produced_when` only for presence on raw YAML (a Task 10 exception); `wiener-api` reads conditions
only as `AtRunCondition`s; the generated API schema holds no contract or rule model, only
`RuleRow.when: dict[str, str]`, which `__str__` keeps (Task 7); measurement `meta_values[].when`
is a different `when` (a Task 10 exception); a derived enum is still not enumerated
(`FactKind.points` returns `None` without declared values).

## Review rulings

Review: `.superpowers/audit-4/plan1-review.md`. Every Critical and Important finding was checked
against the code and taken. Rulings where the fix differs from the review's suggestion:

- **C2.** `_when_keys` asks `expectation.about_presence()` rather than `isinstance(e, Absent |
  Present)`: an `isinstance` on the classes is the kind branch this plan removes.
- **C6.** For contracts, no new wrapper: `declared/layered.py:393` already turns a
  `ValidationError` into MD0002 with the file and the field path, and keeps the `ConditionError`
  text (its code and fact). Rule files get the new wrapper in `table.py`.
- **C7.** One error family rather than one class: `ConditionError` subclasses `PredicateError`, so
  `pytest.raises(PredicateError)` keeps working and a load refusal can still be told from an
  evaluation one.
- **I1.** Disjoint `claims`, with an assertion that at most one class claims, rather than a named
  fallback: `Equals.claims` states what it takes, and no order carries meaning.
- **I4.** `python_type` on `FactKind` rather than a guard exception for `tools/generate_types.py`:
  it is a per-kind fact like the others.
- **I7.** `select` keeps today's grammar (equality, `present`, `absent`) instead of widening it;
  widening is a separate decision for the operator.
- **M1.** `parse_text` dropped rather than wired into fact entry; the browser item stays open.
- **M2.** Taken: `refusal` is uncoded, the validator codes MD0310.
- **M4.** `EMITTED_FILES` moves to `comeni_core.artifact.bundle` beside the names, which avoids the
  cycle and keeps one home for the names.
- **M7.** Taken as a Task 15 step rather than a guess.

## Ledger

- Task 8: Ruling: the plan's fixture param used `key: mode`; a param's key is one of `args`,
  `args2`, `args3`, `prefix`, so it reads `key: args` with a `template` — no cost; the fixture's
  digest was recorded after the fix, before any code moved.
- Task 8: Ruling: `select` is a `When` limited to presence or one value (`Expectation.one_value`)
  and lower-case identifier keys, the grammar it always had — a select written another way is
  refused at load, where it loaded before and read wrong; no registry contract writes one.
- Task 9: Ruling: `test_a_unique_rule_over_a_study_fact_may_still_tie` had a gap below 50 the old
  one-fact check never saw; it gained a `< 50` row, keeping what it tests (an overlap may tie).
  `test_a_declared_minimum_is_no_gap` passes on the old check too: it guards the new enumeration
  against trying values below a declared minimum.
- Task 10: Ruling: two exceptions, both reading a presence rule's answer (`then: absent`), a value
  and not a condition. The guard also found `materialise._fact_cases` still reading a parsed
  condition as a dict (silently no values to try); it now asks `cuts()`.
- Task 11: Ruling: the guard's exception is `router.raise_to` (two states' strength), not the
  forge's `_states_known`, which the scan never flagged.
- Task 13: Ruling: `_calls` returns `list[str | Call]`, not `list[str]` — `_crossing` re-split the
  rendered calls, so it takes the structure and renders; `emit` is unchanged. No declared label
  reaches a wrapper's `error("…")` with a bracket (table and process names are identifiers), so
  no pipeline-level case was added.
- Task 14: Ruling: `Route` gains `written_raw`, `one_writer`, `refusal` and `dropped_per_task`
  beyond the plan's list, so the contract, pipeline and materialise sites ask their route too; the
  messages are unchanged. `_meta_injection` and `_check_measuring` ask `carried_in_meta` rather
  than being exceptions. `Unit` is a `NamedTuple`: comeni-core's purity allowlist has no
  `dataclasses`. A directive decided in the run with no unit is now refused from `_ext_scope`'s
  pass with the same MD0330 text it had from `_directive_scope`.
- Task 15: the development database (`comeni-db`, read only) holds no stored rule proposals, so
  none fails to read under the new parser. `make verify` not run: Nextflow is not installed on this
  machine; it is owed before 0.0.5 is released. Ruling: the plan and spec are archived when plans 2
  and 3 are, so the audit notes' links stay valid until all three are done.

### Final review (2026-12-23)

A fresh reviewer read `ea6f0ce2^..6c1e6be0`. It found nothing critical: the example build was
byte-identical, every digest matched, and 504 condition/value pairs differed from the old matcher
only where intended.

- Final: fixed a contract's `param.<name>` condition is now checked against the setting's kind at
  load (MD0602): `>= 3` on a list setting, `> 1.5` on a whole number —
  `test_a_comparison_on_a_list_setting_is_refused_at_load`,
  `test_a_fractional_boundary_on_a_whole_number_setting_is_refused` RED→GREEN.
- Final: fixed two hand-written port checks in `resolve.py` (`a.states <= source[3]`) now ask
  `Alternative.accepts`; the port guard is widened to a states field on one side and listed both
  first (ledger row updated).
- Final: fixed (minor) the condition guard also flags `x == ABSENT` and `"in" in value`, the route
  guard `via in (Via.…)` and `via == "ext"`, the emission guard an import of `emit` — each checked
  on the review's examples. The single-fact MD0311 keeps its `>= 70` / `< 70` advice for a
  numeric gap. A key or sample kind writes `str` in the typed stubs, not `None`. Rows' parsed
  `when` is read directly rather than re-parsed at ten sites.
- Final: fixed (found by the review, from before this branch) the role vocabulary wrote its
  names in hash order, so its digest changed every run —
  `test_the_role_vocabulary_serialises_its_names_in_order` RED→GREEN; nothing stored pins it.
- Final: Ruling: `OMITTABLE` and `UNIT_TEMPLATES` stay as names computed from `ROUTES` and
  `UNITS` — they cannot drift, and tests patch `OMITTABLE` — cost: two names for one fact.
- Final: Ruling: samplesheet words for a value `1` now read `1`, not `true` (an old equality slip
  the review noted) — an improvement; no stored text depends on it.
- Final: minor (deferred): `frontend/src/registry/LearnedRules.tsx:22-37` reads conditions itself;
  the API could send each row's words. Browser work, with plan 2's served words.
- Final: minor (deferred): `ModuleContract`'s JSON schema for conditions is now the typed grammar
  rather than any object; nothing serves it today.
- Not judged by the review: `make verify` (Nextflow not installed here), the browser.
