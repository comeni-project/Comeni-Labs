# A fact the agent sets is the model's: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A fact the builder agent sets is stored, saved, rebuilt and shown as the model's statement: never as the person's, never as a characteriser's read of the data.

**Architecture:** One new value in each of the three vocabularies that carry a fact's origin (`FactOrigin`, `ValueSource`, `PremiseOrigin`), mapped one-to-one wherever origins are mapped today. `set_fact` takes its origin from the actor. The saved file carries the new source, so the schema moves to 12 with an upgrade step; the database's origin check constraints take the new value by migration; the API's `FactSource` and the generated client follow. Every reader that treats `ValueSource.MODEL` as "the characteriser read the data" is checked and given an explicit answer for the new value.

**Tech Stack:** Python 3.12, Pydantic v2, SQLAlchemy/Alembic (Postgres), FastAPI, the generated TypeScript client.

**Spec:** the approved decisions below (operator, 2026-12-29), from the review of `2026-12-29-b-abstains.md` rounds 3–4; the case-study protocol's status row 7 and ML11 depend on the result.

## Decisions (approved 2026-12-29)

1. **A new member, `model_said`**, in `FactOrigin`, `ValueSource` and `PremiseOrigin`, distinct from `model_read` / `model` (the characteriser). Mappings stay one-to-one. `Measured.by` stays a contract id and is left unset; the agent's name is already in decision provenance. No routing on strings.
2. **Schema 11 → 12**, with an upgrade step: a version-11 file has no `model_said`, so the step only bumps the version. (A field omitted when empty moves no digest and needs no bump, as `emitted.runs` and `ParamDecision.tied` did not; a new value in a closed vocabulary does, because a 0.0.7 reader cannot read it.)
3. **A later measurement replaces the AI's fact**, consistent with MI0228 ("only the person can say the measurement is wrong") and `_beside` ("the AI may not contradict the data"): `MODEL_SAID` is not in `_SAID`; `Measured._one_measurer` is unchanged.
4. **It counts as AI use** under MD0225: a pipeline that declares no AI point but holds a model-said fact is refused, as one with a model-read fact is. It adds no `CHARACTERISE` point (the characteriser did not run); the builder's own point is `PROMPT` / `TIER_4`, recorded where the agent ran.
5. **Saved drafts are not rewritten.** Facts the agent set before this change stay attributed to the person; the changelog says so.

## Global Constraints

- `PremiseOrigin` → prose (`goal/premise.py` `_ORIGIN_PROSE`) is total: the new member gets reader-facing prose, "said by the AI, not measured".
- Every map over `FactOrigin`, `ValueSource` or `PremiseOrigin` stays one-to-one where it is inverted (`mendel_authoring/decisions.py` `_SOURCE`/`_ORIGIN`).
- The schema bump follows `comeni_core/artifact/upgrade.py`'s rule: a step class and a fixture of the old version (`tests/fixtures/old-pipelines/v11.yml`); `tests/artifact/test_upgrade.py` fails until both exist.
- Database tests run through the Make targets against the test databases; the migration has a downgrade.
- `make client` regenerates `frontend/src/api/`; it is never edited by hand; `npx tsc -b` passes.
- No live model calls in tests.

## Review Focus

1. **Round trip:** a model-said fact survives save → load → `Decisions.from_goal` → rebuild with its origin, its prose and `ai.used` unchanged; a characteriser read stays `model_read`; a person's statement stays `said`.
2. A later measurement that disagrees **replaces** a model-said fact (and is shown beside a person's, as today).
3. MD0225 refuses a pipeline declaring no AI point that holds a model-said fact.
4. A version-11 file reads as version 12 with nothing else changed; a version-12 file is refused by 0.0.7's reader with MD0207, not a validation error.
5. Existing drafts with agent-set facts load unchanged (attributed to the person).

---

### Task 1: The vocabulary and its maps

**Files:** `packages/comeni-core/src/comeni_core/review/answer.py` (`ValueSource`), `packages/comeni-core/src/comeni_core/goal/premise.py` (`PremiseOrigin`, `_ORIGIN_PROSE`), `packages/mendel-authoring/src/mendel_authoring/decisions.py` (`FactOrigin`, `_SOURCE`), `packages/mendel-resolver/src/mendel_resolver/premises.py` (`_BY_SOURCE`). Tests beside each module's existing tests.

**Interfaces:** Produces `ValueSource.MODEL_SAID = "model_said"`, `PremiseOrigin.MODEL_SAID`, `FactOrigin.MODEL_SAID`; `_SOURCE[FactOrigin.MODEL_SAID] = ValueSource.MODEL_SAID`; `_BY_SOURCE[ValueSource.MODEL_SAID] = PremiseOrigin.MODEL_SAID`.

- [ ] **Step 1: Failing tests**: each map's inverse is total and one-to-one (`_ORIGIN[_SOURCE[o]] == o` for every origin with a source); `_BY_SOURCE` covers every `ValueSource`; the premise prose for `MODEL_SAID` is "said by the AI, not measured".
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** the three members and the map entries.
- [ ] **Step 4: Run, expect PASS**; run `packages/comeni-core/tests` and `packages/mendel-resolver/tests`.
- [ ] **Step 5: Commit** `feat(core): a fact the model said has its own origin`.

### Task 2: Schema 12

**Files:** `packages/comeni-core/src/comeni_core/artifact/pipeline.py` (`SCHEMA_VERSION`), `packages/comeni-core/src/comeni_core/artifact/upgrade.py` (`ElevenToTwelve`), `tests/fixtures/old-pipelines/v11.yml` (copied from `tests/fixtures/saved-pipeline/pipeline.yml` before the bump), `tests/artifact/test_upgrade.py`, `tests/support/pipeline.py` (`RELEASED_SCHEMA_VERSION` to 11, the version 0.0.7 shipped). Golden files and fixtures that pin the current version: regenerate with `make fixtures` and fix literal `version: 11` only where a test means "the current version" (prefer `SCHEMA_VERSION`).

- [ ] **Step 1: Failing tests**: a version-11 file reads as version 12 with nothing else changed; upgrading 11 loses nothing but the number; a file at 13 is still refused with MD0207.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**; `make fixtures`; review the diff (only `version:` lines and digests should move).
- [ ] **Step 4: Run** `tests/artifact tests/emit packages/comeni-core/tests` → green.
- [ ] **Step 5: Commit** `feat(core): schema 12 (a fact the model said)`.

### Task 3: The agent's facts are stored as the model's

**Files:** `packages/mendel-api/src/mendel_api/services/decisions.py` (`set_fact`, ~311: origin follows `actor_kind`), a migration in `packages/mendel-api/migrations/versions/` replacing both `ck_<table>_origin` constraints on `pipeline_observation` and `pipeline_input_revision` with `model_said` added (pattern: `c7e1a4d9f305_fact_varies.py`, including its shape stamp; the stamp's function returns the blocks unchanged because every older row is already valid), `packages/mendel-api/src/mendel_api/authoring/types.py` (`FactSource.MODEL_SAID`, `KnownFact.origin` Literal), `packages/mendel-api/src/mendel_api/routes/authoring.py:87` (Literal), `make client`.

- [ ] **Step 1: Failing tests** (Make target): `set_fact(..., actor_kind=ActorKind.MODEL)` stores `model_said`; a person's stays `person_said`; the migration applies and rolls back on the test database; the API returns `model_said` for an agent's fact.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**; `make client`; `cd frontend && npx tsc -b`.
- [ ] **Step 4: Run** the mendel-api pipeline and migration tests and the agent's tool tests through Make → green.
- [ ] **Step 5: Commit** `fix(api): a fact the agent sets is stored as the model's`.

### Task 4: Every reader answers for the new source

**Files:** each site from `grep -rn "MODEL_READ\|ValueSource.MODEL\b" packages --include=*.py` outside tests; at the time of writing: `comeni_core/artifact/materialise.py` (reason ~271; `_read_upstream` ~816 adds `CHARACTERISE` only for `MODEL`), `comeni_core/artifact/pipeline.py` (MD0225 ~828-846: count `MODEL_SAID` sources and premises too), `comeni_core/plan/decision.py`, `comeni_core/plan/tiers.py`, `comeni_core/settings/catalogue.py`, `comeni_report/facts.py` and `wording.py` (prose: "said by the AI, not measured"), `mendel_api/services/build.py` (`evidence_of`: a statement, not `read_by_ai`), `mendel_api/services/data/facts.py` (`_SAID` excludes `MODEL_SAID`: a measurement replaces it), `mendel_api/services/drafts.py`, `services/models.py`, `services/blueprint.py`, `mendel_authoring/drawing.py`, `mendel_resolver/resolve.py`, `router.py`. Each site gets an explicit answer for `MODEL_SAID`; a site where it should behave like `SAID` or like `MODEL` says why in one line.

- [ ] **Step 1: Failing tests:**
  - **round trip** (Review Focus 1): build a goal with three facts (`said`, `model_said`, `model`), save, load, `Decisions.from_goal`, rebuild; assert each premise origin, the report wording and `ai.used` survive;
  - the materialised reason for a model-said fact is "said by the AI, not measured" and `ai.used` gains no `characterise`;
  - MD0225 refuses a model-said fact with `ai.available: []`;
  - `evidence_of` ranks a model-said premise as a statement;
  - a later measurement that disagrees replaces a model-said fact; a person's statement keeps today's behaviour (both shown).
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**, one site at a time.
- [ ] **Step 4: Run** `make check` against the test databases → green.
- [ ] **Step 5: Commit** `fix: every reader tells a fact the model said from one it read`.

### Task 5: Documentation, changelog, checks

- [ ] `docs/reference/pipelines/pipeline-schema.md`: `source: model_said`; schema 12.
- [ ] `CHANGELOG.md` Unreleased: comeni-core (schema 12, the new source), mendel-api (agent facts, migration), comeni-report (wording); **saved drafts are not rewritten** (decision 5).
- [ ] `code-health` skill on the branch diff.
- [ ] `make check` → green; `make verify` (the saved schema changed). Commit `docs: a fact the model said`.
