# One gate for open choices, shared by every study condition: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** From a saved, freshly built `pipeline.yml` alone, say whether any choice was left to chance, using Comeni's one definition of an open question, so the case studies can gate every condition (A, B, C) the same way before executing anything.

**Architecture:** `comeni_core.artifact.questions.open_questions(pipeline)` stays the single owner of "what is still open". Three gaps in it are closed at their source: a rule tie on a setting, a rule that could not apply to a setting because a fact is unknown, and a tie in how a step is wired. The agent's facts are recorded as the model's, not the person's, so a guess cannot pass as a statement. A read-only verb, `mendel questions <pipeline.yml> [--json]`, refuses anything that is not a fresh built pipeline, prints the open list and exits 3 when it is not empty. Building and emitting are unchanged.

**Tech Stack:** Python 3.12, Pydantic v2, pytest; packages `comeni-core`, `mendel-resolver`, `mendel-compiler`, `mendel-api`; `make client` for the API schema.

**Spec:** `docs/superpowers/specs/2026-12-29-case-study-readiness-design.md`, §§ 1–2.

**Revisions.** R1 (abstaining resolver + `IR.open_choices` + `build --abstain`) was replaced after three reviews (a second owner of "open"; a mark facts never get; a gate on B only). R2 gated on the record with `open_questions`. R3 (this) follows six round-2 reviews: R2's verb accepted a starter and never ran past the `--out` check; it passed silent guesses (rule that cannot apply on an optional setting, wiring ties, agent facts recorded as said); its fixture pointers could not make a setting tie; its mutations changed tests instead of code.

## Global Constraints

- `open_questions` is the only definition of an open question. A question it adds is marked where it arises (the resolver), not inferred later from candidate counts.
- `mendel build`, `emit`, `upgrade`, `publish` keep their behaviour; `tests/artifact/test_starter.py::test_a_starter_builds_the_example_byte_for_byte` stays green.
- A tier-4 setting whose only option is the tool's own default, on an omittable route, with no rule targeting it, is not open (decided 2026-12-29).
- Diagnostics: declared in `diagnostics.yml` with `emitted_by, concern, says, fires_on, refuses, fix, explanation` (`comeni_core/diagnostics.py:52-72`); `says` is static; counts go in the call-site message. The verb's code is `MD0234` (`concern: pipeline-file`, the band of `MD0230`–`MD0233`).
- Behaviour changes in the app are intended and stated (§ App behaviour); none is silent.
- Database-backed tests run through the Make targets against the test databases (`make test-db`, then `make check` with `MENDEL_TEST_DATABASE_URL`/`WIENER_TEST_DATABASE_URL` set), never bare pytest.
- A guard is shown to fail by breaking the **implementation** it guards, and recorded in `tests/fixtures/guard-ledger.md`.

## App behaviour this changes (intended)

- A rule tie, a rule that cannot apply to a setting, and a wiring tie become open questions wherever `open_questions` is read: the canvas standing (`mendel-api services/build.py:723`, `Standing.OPEN`), the drafts tally (`drafts.py:190-201`, optional → open), the agent's `open_values` (`mendel_agent/build.py:47`) and the report (`comeni_report/facts.py:311`). The curated registry has no `hit: unique` rule today, so no curated starter changes.
- A fact the builder agent sets is recorded as the model's (`MODEL_READ`; `source: model` in `pipeline.yml`) instead of the person's. The report and the canvas then attribute it to the AI.
- The app's Run lock (`frontend/src/build/living/LivingHeader.tsx:73`) counts open **settings** only, not open tools or facts. This plan does not change it. **Decision for the operator:** align the Run lock with `open_questions` (a person could no longer run with an unknown strandedness), or keep the difference and document it. Recorded in the design.

## Known gaps, recorded, out of scope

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

### Task 1: The agent's facts are the model's

**Files:** `packages/mendel-api/src/mendel_api/services/decisions.py` (`set_fact`, ~line 311); the path from `FactOrigin.MODEL_READ` to the goal's `Measured.source` (`mendel_authoring/decisions.py:297-304`); tests beside the existing `set_fact` tests (`grep -rn "def test.*set_fact\|set_fact(" packages/mendel-api/tests`).

**Interfaces:** Produces: `set_fact(..., actor_kind=ActorKind.MODEL)` stores origin `MODEL_READ`; a built pipeline from that draft records the fact with `source: model`.

- [ ] **Step 1: Failing test**: set a fact with `actor_kind=ActorKind.MODEL`; assert the stored origin is `MODEL_READ` and the saved pipeline's measurement entry has `source: model`. A person's `set_fact` stays `PERSON_SAID` / `said`.
- [ ] **Step 2: Run (Make target), expect FAIL** (`PERSON_SAID`).
- [ ] **Step 3: Implement**: origin follows `actor_kind`. Confirm `MODEL_READ` already maps to `ValueSource.MODEL` in the goal; if not, map it there (one place).
- [ ] **Step 4: Run, expect PASS**; run the agent's tool tests that call `set_fact`.
- [ ] **Step 5: Commit** `fix(api): a fact the agent sets is the model's, not the person's`.

### Task 2: Ties and inapplicable rules on settings are marked where they arise

**Files:** `packages/comeni-core/src/comeni_core/plan/decision.py` (`ParamDecision`); `packages/mendel-resolver/src/mendel_resolver/resolve.py` (`_resolve_param`, the tie at ~821-826); `packages/mendel-resolver/src/mendel_resolver/rules/table.py` (a helper beside `unapplied_implementation`, ~381); tests in `packages/mendel-resolver/tests/test_rules.py` beside `test_unique_with_two_matching_rows_is_a_tier_4_question` (~892).

**Interfaces:** Produces: `ParamDecision.tied: bool = False` and `ParamDecision.unknown: list[MeasurementId] = []` (both excluded from YAML when empty, as `ProducerDecision.unknown` is); `RuleTable.unapplied_value(roles, param, premises) -> tuple[Decision, list[str]] | None` (the decision targeting `param` that no row could apply, and the facts it lacked).

- [ ] **Step 1: Failing tests**: (a) the `UNIQUE` world in `test_rules.py` yields a `ParamDecision` with `tied=True` and candidates deduplicated; (b) a world with a rule on an omittable setting that reads `n_samples`, with `n_samples` absent, yields a tier-4 `ParamDecision` with `unknown=["n_samples"]` (today it is tier 4 with `[None]` and no record of the rule, or tier 2 from a default).
- [ ] **Step 2: Run, expect FAIL** (no such fields).
- [ ] **Step 3: Implement.** Tie path: set `tied=True`, dedupe values in order. New helper on `RuleTable` mirrors `unapplied_implementation` for values; `_resolve_param` consults it before the contract default and, when it applies, asks with the rule's values (dedupe) and records `unknown`. A rule that cannot apply is a question, not a default (invariant 4, as the router already does for tools).
- [ ] **Step 4: Run, expect PASS**; then `uv run pytest packages/mendel-resolver/tests -q` and `tests/emit -q` (goldens must not move: the curated registry has neither case; if a golden moves, stop and record why).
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
  (a) with `n_samples: 12`: `star_align.seq_platform` open, choices `["ILLUMINA", "BGI"]`; (b) without `n_samples`: open, `why_open` names `n_samples`; (c) a wiring tie (find or build one: `resolve.py:715-742`): open as `wiring`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** in `open_questions`, reading each decision once by key. Run `make client`; adjust `fake.ts` only if the type check requires it.
- [ ] **Step 4: Run, expect PASS**; then the readers' tests through Make: `packages/mendel-agent/tests/test_read_tools.py`, `packages/comeni-report/tests/test_sections.py`, `packages/mendel-api/tests/pipelines/test_drafts*.py`; add one mendel-api standing test: a tied setting is `Standing.OPEN`.
- [ ] **Step 5: Commit** `feat(core): ties, inapplicable rules and wiring ties are open questions`.

### Task 4: Pin what the gate sees on real starters

**Files:** `tests/artifact/test_questions.py`; fixtures `tests/fixtures/open-gate/` (`no_paired.yml`, `varies_read_length.yml`; reuse the file's existing GOALS for the cases it already covers).

- [ ] **Step 1: Tests**: `fact.paired` open without `paired`; with `varies: [read_length]` nothing open **and** the decision `star_align.if_no_row.implementation:alignment` has `chosen == "!stop"`.
- [ ] **Step 2: Show each guard fails against its defect**, by breaking `questions.py` (drop `if measurement in stated` → the varies case fails; drop `setting.via not in OMITTABLE` → the example fails; drop the fact loop → `no_paired` fails) and the resolver (put `!stop` second in `_fallback`, `resolve.py:1105` → the `!stop` assertion fails). Restore each. Record in the guard ledger.
- [ ] **Step 3: Commit** `test: what the study's gate sees on real starters`.

### Task 5: `mendel questions`

**Files:** `cli/parse.py` (verb in choices and help; `--json` flag), `cli/__init__.py` (dispatch after the `--check`/`--dry-run`/`--force` guards and **before** the `--out` branch; refuse `--json` on every other verb as `--check` is refused; refuse `--out`, `--gate`, `--registry` on `questions`), `cli/artifact_verbs.py` (the verb), `diagnostics.yml` (`MD0234`; add `questions` to `MD0233`'s `fires_on`), `tools/generate_diagnostics_doc.py`; tests in `tests/artifact/test_questions.py`.

**Interfaces:** `mendel questions <pipeline.yml> [--json]`.
- Refuses, exit 2: a starter (`_refuse_a_starter`, `artifact_verbs.py:35-43`); a record with no `emitted` stamp; `pipeline_file.stale_reasons(pipeline)` non-empty; `pipeline_file.hand_edited(directory, pipeline)` non-empty.
- Nothing open: exit 0, no output.
- Something open: exit 3; stdout one line per question `OPEN  <key>  <what> — <why_open>`; stderr the `MD0234` line with the count.
- `--json`: stdout a list of objects with exactly `key, kind, step, subject, what, why_open, choices` (`OpenQuestion.model_dump(mode="json")`); this field list is the study's interface and is pinned by a test.

- [ ] **Step 1: Failing tests**: exit 3 and the literal line for `OPEN  star_align` (no `read_length`); exit 0 and empty stdout (example, built); a literal `--json` for the no-`strandedness` build, `[{"key": "fact.strandedness", "kind": "fact", "step": null, "subject": "strandedness", "what": "strandedness", "why_open": <as built>, "choices": ["forward", "reverse", "unstranded"]}]` (pin `why_open` after one run); exit 2 with `MD0233` on the starter itself; exit 2 on a built pipeline whose `main.nf` was edited (hand-edited); `--json` on `emit` refused with a message naming `--json`; `--out` on `questions` refused.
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
- [ ] `CHANGELOG.md` Unreleased: mendel-api (agent facts), mendel-resolver (ties, inapplicable rules on settings), comeni-core (open questions), mendel-compiler (`questions`).
- [ ] The design doc § 1 if anything moved during implementation.
- [ ] `code-health` skill on the branch diff.
- [ ] `make check` against the test databases → green. Commit `docs: mendel questions`.
