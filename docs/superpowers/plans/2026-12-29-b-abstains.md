# One gate for open choices, shared by every study condition: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The case studies can tell, from a saved `pipeline.yml` alone, whether any choice was left open, using the one definition of "open" the app already uses; every condition (A, B, C) is gated by it before anything is executed.

**Architecture:** No new resolver and no second definition. `comeni_core.artifact.questions.open_questions(pipeline)` stays the single owner of "what is still open"; it gains the one case it misses (a rule tie on an optional setting). A new read-only verb, `mendel questions <pipeline.yml>`, prints that list and exits 3 when it is not empty. The study runs it on every condition's saved record and executes only pipelines with no open questions. Building and emitting are unchanged.

**Tech Stack:** Python 3.12, Pydantic v2, pytest; packages `comeni-core`, `mendel-compiler`.

**Spec:** `docs/superpowers/specs/2026-12-29-case-study-readiness-design.md`, sections 1 and 2 (revised with this plan).

**Revision 2 (2026-12-29), after three independent reviews.** Revision 1 added `AbstainingResolver`, an `IR.open_choices()` with its own rule and a `mendel build --abstain` flag. The reviews found: a second owner of "open" that disagreed with `open_questions` on real starters (sheet-given facts and per-sample `!stop` fallbacks blocked; an empty non-omittable setting passed); an abstain mark that `FactDecision`s (`resolve.py:515`, hard-coded `flag-only`) never receive; abstention living in a CLI flag rather than in the record, so `emit`/`upgrade` could undo it; stale `main.nf` left beside a refused build in a reused `--out`; and, above all, a gate applied to B but not to A and C, which would bias every executed comparison. This revision answers all of them by gating on the record, for every condition, with the existing owner.

## Global Constraints

- `open_questions` stays the only definition of an open question; nothing else computes one (CLAUDE.md: one owner per piece of knowledge).
- `mendel build`, `emit`, `upgrade` and `publish` behave exactly as today; `tests/artifact/test_starter.py::test_a_starter_builds_the_example_byte_for_byte` stays green.
- A tier-4 setting whose only option is the tool's own default, on an omittable route, is not open (decided 2026-12-29). A rule tie (two or more values from rule rows) is open on any route.
- Diagnostics are declared in `packages/comeni-core/src/comeni_core/diagnostics.yml` with every required field (`emitted_by`, `concern`, `says`, `fires_on`, `refuses`, `fix`, `explanation`; check `comeni_core/diagnostics.py` for the full list) and raised through `coded()`. Routing and resolution use the `MD03xx` band; the next free code is `MD0351`.
- No live model calls in tests.

## Review Focus

1. The example starter (`examples/rnaseq.yml`): no open questions (its `seq_platform` is `via: ext`, omittable, tool default).
2. Without `read_length`: the aligner is open (`star_align`, kind tool). Without `strandedness` or `paired`: `fact.strandedness` / `fact.paired` are open.
3. With `varies: [strandedness]`: the fact comes from each sample's row, so it is **not** open. With `varies: [read_length]`: the branched pipeline's `if_no_row` fallback (`!stop`) is not a question, so nothing is open.
4. A rule tie on an omittable setting: open, with the tied values as its choices.
5. A human pin in a starter (`_by_person`, `human_override`) is never open.

Known gap, out of scope, recorded: a run-time setting whose fallback is QUESTION emits `null` for a sample no row covers; `open_questions` skips settings with `at_run`, so the gate does not see it. It needs its own design.

---

### Task 1: A rule tie on an optional setting is an open question

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/artifact/questions.py`
- Test: `packages/comeni-core/tests/test_open_questions.py` (create if absent; else extend the existing questions test, found by `grep -rln open_questions packages/comeni-core/tests tests`)

**Interfaces:**
- Produces: unchanged signature `open_questions(pipeline: Pipeline) -> list[OpenQuestion]`; a tied setting yields `OpenQuestion(key=f"{step}.{name}", kind=SETTING, choices=[str(v) for v in tie values])`.

- [ ] **Step 1: Find how a tie is recorded.** A tie comes from `resolve.py:822-826` (`_ask(param, context, [pin.value for pin in ties])`). Build a pipeline with a tie (reuse the `tied` fixture in `packages/mendel-resolver/tests/test_evidence.py` or the rule corpus in `tests/fixtures/rule-corpus/`), load its `pipeline.yml`, and note what distinguishes the tied setting from an unanswered one: the matching decision in `pipeline.decisions` (key `<step>.<name>`) with two or more non-`None` candidates is the expected signal. If an unanswered enum setting also records several candidates, the signal is not enough: record a ruling and mark ties at their source instead.
- [ ] **Step 2: Write the failing test** `test_a_rule_tie_on_an_optional_setting_is_open`: the tied setting's key is in `{q.key for q in open_questions(p)}` and its `choices` are the tied values. Also `test_an_optional_setting_left_to_the_tool_is_not_open` on the example starter (`star_align.seq_platform` absent).
- [ ] **Step 3: Run, expect the first to FAIL** (today the omittable route skips it) and the second to pass (characterisation; break it by deleting the `OMITTABLE` condition and confirm it fails, then restore).
- [ ] **Step 4: Implement** in `open_questions`: a setting is open when `_open(setting.why)`, `setting.at_run is None`, and either its route is not omittable or its decision is a tie. Read the decision through `pipeline.decisions` once, keyed by `key`; no switch on decision kind beyond what the function already does.
- [ ] **Step 5: Run, expect PASS**, then `uv run pytest tests -q -k "question or open" ` to see every existing reader of `open_questions` still green.
- [ ] **Step 6: Commit** `fix(core): a rule tie is an open question on any route`.

### Task 2: Pin the gate's behaviour on real starters

**Files:**
- Test: `tests/artifact/test_open_gate.py`
- Fixtures: `tests/fixtures/open-gate/` — starters derived from `examples/rnaseq.yml`: `no_read_length.yml`, `no_strandedness.yml`, `no_paired.yml`, `varies_strandedness.yml` (no `strandedness`, `constraints.varies: [strandedness]`), `varies_read_length.yml` (no `read_length`, `constraints.varies: [read_length]`)

**Interfaces:**
- Consumes: `mendel_compiler.cli.main(["build", ...])`, `pipeline_file.load`, `open_questions`.

- [ ] **Step 1: Write the tests**, one per Review Focus line 1–3, each building into `tmp_path` and asserting the exact set of keys: `set()`; `{"star_align"}`; `{"fact.strandedness"}`; `{"fact.paired"}`; `set()`; `set()`. Pin each key after one build if the step id differs.
- [ ] **Step 2: Run.** These characterise existing behaviour and should pass. For each, show it can fail: change the expected set by one key and watch it fail, then restore. Record in the guard ledger (`tests/fixtures/guard-ledger.md`) that these tests guard the study's gate, with the mutation observed.
- [ ] **Step 3: Commit** `test: what the study's gate sees on real starters`.

### Task 3: `mendel questions <pipeline.yml>`

**Files:**
- Modify: `packages/mendel-compiler/src/mendel_compiler/cli/parse.py` (verb), `cli/__init__.py` (dispatch), a new function in `cli/artifact_verbs.py` (it reads a saved pipeline, as `emit` does)
- Modify: `packages/comeni-core/src/comeni_core/diagnostics.yml` (`MD0351`), then `uv run python tools/generate_diagnostics_doc.py`
- Test: `tests/artifact/test_open_gate.py`

**Interfaces:**
- Consumes: `open_questions`.
- Produces: `mendel questions <pipeline.yml> [--json]`. Exit 0 and no output when nothing is open; exit 3 when something is, printing `  OPEN  <key>  <what> — <why_open>` per question and the `MD0351` line; `--json` prints `[{"key", "kind", "what", "why_open", "choices"}]` (the `OpenQuestion` fields) instead. Exit 2 when the file is not a saved pipeline (a starter included), with the existing loader's refusal.

- [ ] **Step 1: Write the failing tests**: exit 3 and `OPEN  star_align` for the no-`read_length` build; exit 0 and empty output for the example; `--json` parses and equals `[q.model_dump() for q in open_questions(...)]`; exit 2 on a starter. Assert on stdout/stderr text, not only on `SystemExit`.
- [ ] **Step 2: Run, expect FAIL** (`invalid choice: 'questions'`).
- [ ] **Step 3: Implement.** The verb loads with `pipeline_file.load`, calls `open_questions`, prints, returns. Declare `MD0351` (`concern: workflow`, `refuses: false`, says "N choices are still open; nothing decided them", `fix` points at the facts or rules that would settle each). Flags that belong to other verbs (`--out`, `--dry-run`, `--force`, `--check`) are refused on `questions` by the guards that exist; add `questions` to them where a guard lists verbs.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat(cli): mendel questions says what a pipeline left open`.

### Task 4: A starter's measured facts, from a real inspector report

**Files:**
- Test: `tests/artifact/test_open_gate.py`

**Interfaces:**
- Consumes: an inspector report fixture (`registry/measurers/formats/fastq/piece/fixtures/pair_150/expected.json` or the one for `read_length`), the starter's `Measured` model (`comeni_core/goal/profile.py:36`).

- [ ] **Step 1: Find the app's mapping** from an inspector report to a stored fact (`mendel-api/services/decisions.py` `_observe`/`_fact`, and wherever a report becomes an observation's `evidence` and `pieces`). The freeze script must use the same mapping; if it lives inside `mendel-api`, record a ruling on whether to move it to `comeni-core` (one owner) or call it from the script, and keep this task to a test of the result.
- [ ] **Step 2: Write the test** `test_a_measured_starter_builds_on_measured_facts`: map the fixture report through that mapping into `Measured` entries (`source: measured`, `pieces` as the report's list, e.g. `[fastq@1.0.0, read_length@1.0.0]`, its `evidence` as the model accepts it), write them into a copy of the example starter, build, and assert the alignment step's premise for `read_length` has `origin: measured` and the same pieces.
- [ ] **Step 3: Show it can fail**: change the starter entry to `source: said` with no `pieces` and confirm the `origin` assertion fails (not the validator). Restore.
- [ ] **Step 4: Commit** `test: a starter may carry facts the inspectors measured`.

### Task 5: Documentation, changelog, checks

**Files:**
- Modify: `docs/reference/pipelines/cli.md` (the `questions` verb; exit codes 0, 2, 3), `CHANGELOG.md` (Unreleased: comeni-core, mendel-compiler), the design doc's § 1–2 if anything changed during implementation
- Run: the `code-health` skill on the branch diff

- [ ] **Step 1:** Docs and changelog.
- [ ] **Step 2:** `eval make check $TRUTH` → green.
- [ ] **Step 3:** Commit `docs: mendel questions`.
