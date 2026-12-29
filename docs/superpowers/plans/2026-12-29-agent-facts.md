# A fact the agent sets is the model's: plan outline

> **Status:** outline from the review of `2026-12-29-b-abstains.md` (rounds 3–4). The five decisions below were approved by the operator on 2026-12-29; the full plan comes next.

**Goal:** A fact the builder agent sets is recorded, saved and rebuilt as the model's statement: never as the person's, never as a characteriser's read of the data.

**Why:** today `set_fact` ignores the actor and stores `PERSON_SAID` (`mendel-api services/decisions.py:328-330`), so a model's guess reads as the person's statement in `pipeline.yml`, the canvas and the report. CLAUDE.md requires each AI choice to be visible as the AI's. The case-study protocol depends on it (status row 7, ML11).

## Decisions (approved 2026-12-29)

1. **A new `ValueSource` member, `model_said`**, distinct from `model` (which every reader treats as the characteriser: `premises.py:52`, `materialise.py:271/822`, `pipeline.py` MD0225, the report's wording). Mappings stay one-to-one (`mendel_authoring/decisions.py` `_SOURCE`/`_ORIGIN`). `Measured.by` stays a contract id and is left unset; the agent's name is already in decision provenance. No routing on strings.
2. **Schema 11 → 12**, with an upgrade step in the chain (`comeni_core/artifact/upgrade.py`): a v11 file has no `model_said`, so the step only bumps the version.
3. **A later measurement replaces the AI's fact.** Consistent with MI0228 ("only the person can say the measurement is wrong") and `_beside` ("the AI may not contradict the data"): `MODEL_SAID` is not in `_SAID`; `Measured._one_measurer` is unchanged.
4. **It counts as AI use** under MD0225: a pipeline that declares no AI point but holds a model-said fact is refused, as one with a model-read fact is.
5. **Saved drafts are not rewritten.** Facts the agent set before this change stay attributed to the person; the changelog says so.

## Work, in order

- `FactOrigin.MODEL_SAID`; `PremiseOrigin` member and prose ("said by the AI, not measured"); `ValueSource.MODEL_SAID`.
- `set_fact`: origin follows `actor_kind`.
- Every map over origins or sources: find with `grep -rn "MODEL_READ\|ValueSource.MODEL" packages`; at least `premises.py` `_BY_SOURCE`, `mendel_authoring/decisions.py` `_SOURCE`/`_ORIGIN`, `materialise.py`, `pipeline.py` (MD0225), `comeni_report/facts.py` and `wording.py`, `mendel_api/services/build.py` `evidence_of`, `data/facts.py` `_SAID`.
- Alembic migration replacing the `origin` check constraints on `pipeline_observation` and `pipeline_input_revision` (`decision_models.py:142,201`), with a downgrade, following `c7e1a4d9f305_fact_varies.py`; decide the shape stamp.
- The API's `FactSource` (`mendel_api/authoring/types.py:142-150`) and the Literal in `routes/authoring.py:87`; `make client`; `npx tsc -b`.
- `docs/reference/pipelines/pipeline-schema.md`; CHANGELOG.

## Tests (each seen to fail first)

- The agent's fact is stored as `MODEL_SAID` and saved as `source: model_said`; a person's stays `said`; a characteriser read stays `model`.
- **Round trip:** save, load, `Decisions.from_goal`, rebuild: the premise origin, the report wording and `ai.used` survive, for all three sources.
- A later measurement replaces an AI-said fact.
- MD0225 refuses a pipeline with a model-said fact and no declared AI point.
- The migration applies and rolls back (through Make, against the test databases).
- A v11 file upgrades to v12 unchanged in meaning.
