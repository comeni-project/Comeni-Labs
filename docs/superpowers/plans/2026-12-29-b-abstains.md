# One gate for open choices, shared by every study condition: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** From a saved, freshly built `pipeline.yml` alone, say whether any choice was left to chance, using Comeni's one definition of an open question, so the case studies can gate every condition (A, B, C) the same way before executing anything.

**Architecture:** `comeni_core.artifact.questions.open_questions(pipeline)` stays the single owner of "what is still open". Three gaps in it are closed at their source: a rule tie on a setting, a rule that could not apply to a setting because a fact is unknown, and a tie in how a step is wired. The agent's facts are recorded as the model's, not the person's, so a guess cannot pass as a statement. A read-only verb, `mendel questions <pipeline.yml> [--json]`, refuses anything that is not a fresh built pipeline, prints the open list and exits 3 when it is not empty. Building and emitting are unchanged.

**Tech Stack:** Python 3.12, Pydantic v2, pytest; packages `comeni-core`, `mendel-resolver`, `mendel-compiler`, `mendel-api`; `make client` for the API schema.

**Spec:** `docs/superpowers/specs/2026-12-29-case-study-readiness-design.md`, §§ 1–2.

**Revisions.** R1 (abstaining resolver + `IR.open_choices` + `build --abstain`) was replaced after three reviews (a second owner of "open"; a mark facts never get; a gate on B only). R2 gated on the record with `open_questions`. R3 (this) follows six round-2 reviews: R2's verb accepted a starter and never ran past the `--out` check; it passed silent guesses (rule that cannot apply on an optional setting, wiring ties, agent facts recorded as said); its fixture pointers could not make a setting tie; its mutations changed tests instead of code. R4
follows three round-3 reviews: R3 recorded the agent's facts as `MODEL_READ`, which means "the AI
read the data" (wrong prose, a false `CHARACTERISE` point, and a guess overriding a measurement);
"a rule that cannot apply" was underspecified and, placed early, would have opened the three curated
STAR settings derived from `genome_length`; the tie fixture could not produce its case (b); "stale"
named the wrong check; the wiring-tie key was wrong and may have no answer path in the app.

## Global Constraints

- `open_questions` is the only definition of an open question. A question it adds is marked where it arises (the resolver), not inferred later from candidate counts.
- `mendel build`, `emit`, `upgrade`, `publish` keep their behaviour; `tests/artifact/test_starter.py::test_a_starter_builds_the_example_byte_for_byte` stays green.
- A tier-4 setting whose only option is the tool's own default, on an omittable route, with no rule targeting it, is not open (decided 2026-12-29).
- Diagnostics: declared in `diagnostics.yml` with `emitted_by, concern, says, fires_on, refuses, fix, explanation` (`comeni_core/diagnostics.py:52-72`); `says` is static; counts go in the call-site message. The verb's code is `MD0234` (`concern: pipeline-file`, the band of `MD0230`–`MD0233`).
- Behaviour changes in the app are intended and stated (§ App behaviour); none is silent.
- Database-backed tests run through the Make targets against the test databases (`make test-db`, then `make check` with `MENDEL_TEST_DATABASE_URL`/`WIENER_TEST_DATABASE_URL` set), never bare pytest.
- A guard is shown to fail by breaking the **implementation** it guards, and recorded in `tests/fixtures/guard-ledger.md`.

## App behaviour this changes (intended)

- A rule tie, a rule that cannot apply to a setting, and (if answerable, Task 3) a wiring tie become open questions wherever `open_questions` is read: the canvas standing (`mendel-api services/build.py:723`, `Standing.OPEN`), the drafts tally (`drafts.py:190-201`, optional → open), the agent's `open_values` (`mendel_agent/build.py:47`) and the report (`comeni_report/facts.py:311`). The curated registry has no `hit: unique` rule and no setting rule with a non-empty `when` today, so no curated starter changes; the three curated STAR setting rules (`registry/rules/star_index.yml`, `when: {}` with `then: {fact: …}` from `genome_length`) stay tier 3 at run time because the new check runs after the run-time branch.
- A fact the builder agent sets is recorded as **said by the AI** (a new origin, distinct from `MODEL_READ`, which means the characteriser read the data) instead of as the person's. The report says "said by the AI, not measured"; it is evidence of the same weight as a person's statement; it adds no `CHARACTERISE` AI point; and when the data measures a different value, both are shown, exactly as for a person's statement (#510). Saved drafts keep their existing records: facts the agent set before this change stay attributed to the person (nothing is rewritten).
- The app's Run lock (`frontend/src/build/living/LivingHeader.tsx:73`) counts open **settings** only, not open tools or facts. This plan does not change it. **Decision for the operator:** align the Run lock with `open_questions` (a person could no longer run with an unknown strandedness), or keep the difference and document it. Recorded in the design.

## Known gaps, recorded, out of scope

- A fact the model sets is not open: the decision maker owns it, and it is graded RESOLVED (AI premise) where a rule reads it (protocol, status row 7).

- A run-time setting whose fallback is QUESTION gives `null` for a sample no row covers; `open_questions` skips `at_run` settings. The study checks samplesheet coverage instead (protocol).
- `_by_unapplied_rule` returns nothing when fewer than two of a rule's named tools are present, so an unknown fact falls through to registry priority (tier 2). More likely once tools are forged in.
- `IR.needs_review` (the CLI's `REVIEW` lines) lists more than `open_questions` (for example `seq_platform`): review is not the same as open. The verb's docs say so.

## Review Focus

1. The example starter: nothing open. Without `read_length`: `star_align` (tool). Without `strandedness` / `paired`: `fact.strandedness` / `fact.paired`. `varies: [strandedness]`: nothing (each sample's row). `varies: [read_length]`: nothing, and its `if_no_row` decision is chosen `!stop`.
2. A `hit: unique` tie on an omittable setting: open, choices deduplicated.
3. A rule targeting an omittable setting whose fact is unknown: open, naming the fact.
4. A fact the agent set: `source: model`, not `said`.
5. A starter, a stale record or a hand-edited record given to the verb: refused, exit 2.

---

### Task 1: A fact the agent sets is said by the AI

**Files:** `packages/mendel-authoring/src/mendel_authoring/decisions.py` (`FactOrigin`, ~47; the mapping to `ValueSource`, ~176); `packages/comeni-core/src/comeni_core/goal/premise.py` (`PremiseOrigin` and its prose, ~68); `packages/mendel-api/src/mendel_api/services/decisions.py` (`set_fact`, ~311); `packages/mendel-api/src/mendel_api/services/data/facts.py` (`_SAID`, `_beside`, ~54-62); `packages/comeni-core/src/comeni_core/artifact/materialise.py` (reason ~271, `_read_upstream` ~816-833); `packages/comeni-report/src/comeni_report/facts.py` (~158); `packages/mendel-api/src/mendel_api/services/build.py` (`evidence_of`, ~87-93). Tests beside the existing `set_fact` tests.

**Interfaces:** Produces: `FactOrigin.MODEL_SAID` and the matching premise origin; `set_fact(..., actor_kind=ActorKind.MODEL)` stores it; the saved pipeline records the fact as the model's (`source: model`, `by: builder-agent`), distinguishable from a characteriser read.

- [ ] **Step 1: Failing tests** (Make target; `set_fact` needs the test databases): (a) the agent's fact is stored as `MODEL_SAID` and saved as the model's with `by: builder-agent`; (b) the report's prose for it is "said by the AI, not measured", not "read by the AI from a sample of the data"; (c) `evidence_of` ranks it as a statement, not `read_by_ai`; (d) `pipeline.ai.used` gains no `characterise`; (e) when the data later measures a different value, the measured value is shown beside it, as for a person's statement; (f) a person's `set_fact` is unchanged.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**: one new origin, mapped once in each place that maps origins today (find them with `grep -rn "MODEL_READ" packages`); `MODEL_READ` keeps its meaning.
- [ ] **Step 4: Run, expect PASS**; run the agent's tool tests that call `set_fact`, and the report tests.
- [ ] **Step 5: Commit** `fix: a fact the agent sets is said by the AI, not by the person or read from the data`.

### Task 2: Ties and inapplicable rules on settings are marked where they arise

**Files:** `packages/comeni-core/src/comeni_core/plan/decision.py` (`ParamDecision`); `packages/mendel-resolver/src/mendel_resolver/resolve.py` (`_resolve_param`, the tie at ~821-826); `packages/mendel-resolver/src/mendel_resolver/rules/table.py` (a helper beside `unapplied_implementation`, ~381); tests in `packages/mendel-resolver/tests/test_rules.py` beside `test_unique_with_two_matching_rows_is_a_tier_4_question` (~892).

**Interfaces:** Produces: `ParamDecision.tied: bool = False` and `ParamDecision.unknown: list[MeasurementId] = []` (both excluded from YAML when empty, as `ProducerDecision.unknown` is); `RuleTable.unapplied_value(roles, param, premises, implementation=None) -> tuple[Decision, list[str]] | None`: the decision targeting `param` (found with `decision_for(roles, param, implementation)`, `table.py:279`, so a rule limited to one tool by `when_implementation` never opens another tool's setting) for which **no row's `when` matches** the visible premises because a fact it reads is unknown, and those facts. A row whose `when` matches but whose `then: {fact: …}` is not yet known is **not** "cannot apply": that is the run-time lookup's case.

- [ ] **Step 1: Failing tests**: (a) the `UNIQUE` world in `test_rules.py` yields a `ParamDecision` with `tied=True` and candidates deduplicated; (b) a world with a rule on an omittable setting whose rows all read `read_length` (declare it in the test registry), with `read_length` absent, yields a tier-4 `ParamDecision` with `unknown=["read_length"]` (today it is tier 4 with `[None]` and no record of the rule, or tier 2 from a default).
(c) characterisation: the example starter keeps `index_building.sa_index_nbases`, `index_building.memory` and `alignment.memory` as tier 3 at run time (`at_run` set, `fallback_is: tool`), and (d) duplicate tie values are deduplicated (a `unique` rule whose two matching rows give the same value plus a third giving another).
- [ ] **Step 2: Run, expect (a), (b), (d) to FAIL** (no such fields) and (c) to pass; break (c) by moving the new check before the run-time branch and confirm it fails, then restore.
- [ ] **Step 3: Implement.** Tie path: set `tied=True`, dedupe values in order. New helper on `RuleTable` as specified above. `_resolve_param` consults it **after** the deferral and run-time branches (`resolve.py` ~856-874) and before tier 2 (the contract default); when it returns a decision, it asks with the rule's values (dedupe) and records `unknown`. A rule that cannot apply is a question, not a default (invariant 4, as the router already does for tools).
- [ ] **Step 4: Run, expect PASS**; then `uv run pytest packages/mendel-resolver/tests -q` and `tests/emit -q` (goldens must not move: the curated registry has no `unique` rule and no setting rule with a non-empty `when`; if a golden moves, stop and record why).
- [ ] **Step 5: Commit** `feat(resolver): a tie or an inapplicable rule on a setting is recorded as such`.

### Task 3: `open_questions` reads those marks, and wiring ties

**Files:** `packages/comeni-core/src/comeni_core/artifact/questions.py`; tests in `tests/artifact/test_questions.py` (extend; do not create a second file); `make client` (new `QuestionKind` value); `frontend/src/build/living/fake.ts:49` if it must handle the new kind.

**Interfaces:** Consumes: Task 2's fields. Produces: a setting is open when `_open(setting.why)`, `setting.at_run is None`, and (route not omittable, or its decision is `tied`, or its decision has `unknown`). `QuestionKind.WIRING`: a `SourceDecision` at tier 4 settled by nobody is open, key `<step>.<port>` (confirm the decision key at Step 1), choices its candidates.

- [ ] **Step 1: Failing tests** built through `mendel build` into `tmp_path` with an overlay layer (`--registry registry --registry <overlay>`), the overlay holding:
  ```yaml
  decisions:
    - decides: {effect: param, of: alignment, name: seq_platform}
      hit: unique
      because: "<why>"
      cite: "<source>"
      rows:
        - {when: {n_samples: ">= 2"}, then: ILLUMINA, because: "<why>"}
        - {when: {}, then: BGI, because: "<why>"}
  ```
  (a) with `n_samples: 12`: `star_align.seq_platform` open, choices `["ILLUMINA", "BGI"]`. (b) A **second** overlay with complementary rows and no catch-all, `{when: {n_samples: ">= 2"}, then: ILLUMINA}` and `{when: {n_samples: "< 2"}, then: BGI}` (`n_samples` has `minimum: 1`, so MD0311 is satisfied), built without `n_samples`: open, `why_open` names `n_samples`. (With the first overlay, the catch-all row applies without `n_samples`, so (b) would not be a question.) (c) Wiring tie: key `<node>.source:<port>` (`Ambiguity.key()`), built from the `two_equally_good_sources` fixture (`packages/mendel-resolver/tests/mendel_resolver_tests.py:142`), not through `mendel build`; no curated starter produces one.
- [ ] **Step 2: Answer path for wiring.** Confirm the app can answer a wiring question (a person pins a source; `PortChoice` mentions "a source pinned"; check the agent's change tools and the canvas). **If it cannot**, do not add `QuestionKind.WIRING`: an open question nothing can close would sit in every tally. Record a ruling, list wiring ties as a known gap (no curated starter produces one), and drop test (c).
- [ ] **Step 3: Run, expect FAIL.**
- [ ] **Step 4: Implement** in `open_questions`, reading each decision once by key. If `WIRING` is added, run `make client` and `npx tsc -b`, and handle the new value wherever a map over `QuestionKind` needs it.
- [ ] **Step 5: Run, expect PASS**; then the readers' tests through Make: `packages/mendel-agent/tests/test_read_tools.py`, `packages/comeni-report/tests/test_sections.py`, `packages/mendel-api/tests/pipelines/test_drafts*.py`; add one mendel-api standing test: a tied setting is `Standing.OPEN`.
- [ ] **Step 6: Commit** `feat(core): ties and inapplicable rules are open questions`.

### Task 4: Pin what the gate sees on real starters

**Files:** `tests/artifact/test_questions.py`; fixtures `tests/fixtures/open-gate/` (`no_paired.yml`, `varies_read_length.yml`; reuse the file's existing GOALS for the cases it already covers).

- [ ] **Step 1: Tests**: `fact.paired` open without `paired`; with `varies: [read_length]` nothing open **and** the decision `star_align.if_no_row.implementation:alignment` has `chosen == "!stop"`.
- [ ] **Step 2: Show each guard fails against its defect**, by breaking `questions.py` (drop `if measurement in stated` → the varies case fails; drop `setting.via not in OMITTABLE` → the example fails; drop the fact loop → `no_paired` fails) and the resolver (put `!stop` second in `_fallback`, `resolve.py:1105` → the `!stop` assertion fails). Restore each. Record in the guard ledger.
- [ ] **Step 3: Commit** `test: what the study's gate sees on real starters`.

### Task 5: `mendel questions`

**Files:** `cli/parse.py` (verb in choices and help; `--json` flag), `cli/__init__.py` (dispatch after the `--check`/`--dry-run`/`--force` guards and **before** the `--out` branch; refuse `--json` on every other verb **before** the early returns of `docs`, `conformance`, `lint` and `manifest`, so no verb silently accepts it; refuse `--out`, `--gate`, `--registry` on `questions`), `cli/artifact_verbs.py` (the verb), `diagnostics.yml` (`MD0234`; add `questions` to `MD0233`'s `fires_on`), `tools/generate_diagnostics_doc.py`; tests in `tests/artifact/test_questions.py`.

**Interfaces:** `mendel questions <pipeline.yml> [--json]`.
- Refuses, exit 2: a starter (`_refuse_a_starter`, `artifact_verbs.py:35-43`); a record with no `emitted` stamp; `pipeline_file.is_stale(pipeline)` (MD0213, `pipeline_file.py:174`: the file changed since it was emitted); `pipeline_file.stale_reasons(pipeline)` non-empty (MD0223); `pipeline_file.hand_edited(directory, pipeline)` non-empty.
- Nothing open: exit 0, no output.
- Something open: exit 3; stdout one line per question `OPEN  <key>  <what> — <why_open>`; stderr the `MD0234` line with the count.
- `--json`: stdout a list of objects with exactly `key, kind, step, subject, what, why_open, choices` (`OpenQuestion.model_dump(mode="json")`); this field list is the study's interface and is pinned by a test.

- [ ] **Step 1: Failing tests**: exit 3 and the literal line for `OPEN  star_align` (no `read_length`); exit 0 and empty stdout (example, built); a literal `--json` for the no-`strandedness` build, `[{"key": "fact.strandedness", "kind": "fact", "step": null, "subject": "strandedness", "what": "strandedness", "why_open": <as built>, "choices": ["forward", "reverse", "unstranded"]}]` (pin `why_open` after one run); exit 2 with `MD0233` on the starter itself; exit 2 on a built pipeline whose `main.nf` was edited (hand-edited); exit 2 on a built pipeline whose `pipeline.yml` was edited after the build (a tier-4 decision deleted); `--json` on `emit` refused with a message naming `--json`; `--out` on `questions` refused.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run, expect PASS**; `tests/artifact/test_starter.py` green.
- [ ] **Step 5: Commit** `feat(cli): mendel questions says what a built pipeline left open`.

### Task 6: A starter with the facts the inspectors measured

**Files:** `tests/artifact/test_questions.py`.

**Ruling:** the app keeps a measured fact's pieces only (`mendel_api/services/inspect.py:127-138` → `data/facts.py:22-50` → `mendel_authoring/decisions.py:297-304`: `source: measured`, `pieces` sorted, no evidence). Study starters do the same, so B's facts are recorded as C's are. The inspector report's evidence fields do not fit `Evidence` and are not carried.

- [ ] **Step 1: Test**: take the `read_length` and format pieces from the inspector fixture (`registry/measurers/formats/fastq/piece/fixtures/pair_150/expected.json`: `fastq@1.1.0`, `read_length@1.0.0`), write `{measurement: read_length, value: 150, source: measured, pieces: [sorted]}` into a copy of the example starter, build, and assert: the aligner decision is tier 3 from `read_length` with premise `origin: measured` and those pieces; `open_questions` is empty.
- [ ] **Step 2: Show it can fail**: write the entry as `source: said` with no pieces; the `origin` assertion fails (not the validator). Restore.
- [ ] **Step 3: Commit** `test: a starter may carry facts the inspectors measured`.

### Task 7: Documentation, changelog, checks

- [ ] `docs/reference/pipelines/cli.md`: the verb, its refusals, exit codes 0/2/3, the JSON fields, and that `REVIEW` lines are not open questions.
- [ ] `docs/reference/pipelines/pipeline-schema.md`: `tied` and `unknown` on setting decisions; the new fact origin.
- [ ] `CHANGELOG.md` Unreleased: mendel-api (agent facts), mendel-resolver (ties, inapplicable rules on settings), comeni-core (open questions), mendel-compiler (`questions`).
- [ ] The design doc § 1 if anything moved during implementation.
- [ ] `code-health` skill on the branch diff.
- [ ] `make check` against the test databases → green. Commit `docs: mendel questions`.
