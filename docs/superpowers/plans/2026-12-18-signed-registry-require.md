# Signed registry releases, required (#661, steps 4–5) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Registry code runs on the server only when the registry signed it and it is unchanged. `require` becomes the default, and the old position-based trust setting goes.

**Spec:** `docs/superpowers/specs/2026-12-15-registry-trust-design.md`. Follows `2026-12-15-signed-registry-releases.md`, steps 1–3, merged in #664 and #666. Registry v0.9.1 is the first signed release.

## Global Constraints

- The signer is `https://github.com/comeni-project/Comeni-Registry/.github/workflows/sign-release.yml@refs/tags/<tag>`, with the GitHub Actions OIDC issuer.
- Tests never reach Sigstore or GitHub. The recorded v0.9.1 bundle is verified against a recorded trust root.
- A layer other than the release in use (position 0) never runs code. This holds the default of today's `MENDEL_TRUSTED_LAYERS`, `[0]`, without the setting.

## Deviations from the spec, decided here

- **No new dev switch.** The escape is the existing `MENDEL_REGISTRY_SIGNATURES=warn`, set in a developer's `.env`. Dev Compose passes it through with `require` as its default, since dev follows signed releases too. The production overlay pins `require` on api, mendel-worker and ai-worker, ignoring `.env`. `tests/repo/test_compose.py` holds both.
- **No Dockerfile check.** Dev and production both follow releases (`MENDEL_REGISTRIES_ROOT`), and the worker follows at start. Under `require`, the bundled registry's pieces simply wait for the first verified release. A build-time check would need the network and Sigstore inside the image build to cover those first seconds.

## Review Focus

1. **The test suite runs on the unsigned submodule.** Expected: `mendel-api` tests opt into `warn` through one fixture, and the fingerprint tests set the mode they test. Pinned by the suite staying green with `require` as the default.
2. **A set `MENDEL_TRUSTED_LAYERS`.** Expected: it is ignored, with a warning that names it. Pinned in Task 2.
3. **A piece in the own layer (position 1).** Expected: it never runs, in either mode. Pinned in Task 2.

### Task 1: The real bundle, verified offline

**Files:**
- `packages/mendel-api/tests/fixtures/registry-v0.9.1/` holds `layer-manifest.json`, `layer-manifest.json.sigstore.json` and `trusted_root.json`, the Sigstore production trust root at recording time.
- `registry_trust.py` gains a `trusted_root: Path | None` parameter on `sigstore_verify`. It is for tests only; production uses `Verifier.production()`.
- Test: `test_registry_trust.py`.

- [x] Write the tests: `test_the_v0_9_1_bundle_verifies_offline`, `test_the_v0_9_1_bundle_is_refused_for_another_tag` and `test_one_changed_byte_is_refused`. Run them. Expected: FAIL (no parameter).
- [x] Implement with sigstore's verifier built from the recorded trust root. Run. Expected: PASS, with no network (the Verifier is built from the file).
- [x] Commit.

### Task 2: `require` by default; the setting goes

**Files:** `settings.py`, `services/measurers.py`, `packages/mendel-api/tests/conftest.py` (via `mendel_api_tests/fixtures.py`), `docker-compose.yml`, `docker-compose.prod.yml`, `tests/repo/test_compose.py`, the docs and `.env.example`.

- [x] Write the tests:
  - `test_require_is_the_default`
  - `test_trusted_layers_is_ignored_and_says_so`
  - `test_a_piece_in_the_own_layer_never_runs` (an overlay at position 1 under `warn`)
  - `test_prod_requires_signatures_and_dev_warns` (compose)

  Run them. Expected: FAIL.
- [x] Implement:
  - `registry_signatures` defaults to `"require"`.
  - `trusted_layers` is removed; `_trusted` becomes `origin == 0`. A set `MENDEL_TRUSTED_LAYERS` logs a warning once at start.
  - The test fixture sets `warn`.
  - Compose: dev `MENDEL_REGISTRY_SIGNATURES: ${MENDEL_REGISTRY_SIGNATURES:-warn}`; prod `require`.
- [x] Guard evidence: with the prod overlay set to `warn`, the compose test fails. Record it in the ledger.
- [x] Docs: the how-to's "Signed releases" section, `.env.example`, CHANGELOG (breaking: `MENDEL_TRUSTED_LAYERS` removed, `require` default).
- [x] `make check`, push, open the PR, then merge once CI is green (the operator's go-ahead, 2026-12-18). Restart the dev workers and confirm Settings says v0.9.1 is signed.

## Executed (2026-12-18)

- Registry v0.9.0 was published but not signed: the workflow's self-check refused the identity (`comeni-registry` against GitHub's `Comeni-Registry`; identities compare exactly). Fixed in #666 and comeni-registry#37. v0.9.1 is signed, and its real bundle verifies with Comeni's verifier.
- The tests on overlay trust now use an overlay layer rather than `trusted_layers=[]`; the inspection test of "nothing runs" uses `require` on the unsigned checkout.
- Found on the dev stack: the services' home is `/`, so Sigstore could not keep its trust root (`PermissionError: '/.cache'`) and the error escaped `follow`. Now any failure to verify is `Untrusted` with its reason (`test_a_verifier_that_cannot_start_is_untrusted_never_a_crash`), and Compose points `XDG_CACHE_HOME`/`XDG_DATA_HOME` at `/tmp` (`test_the_worker_can_keep_sigstores_trust_root`). Afterwards the dev worker followed v0.9.1 and recorded it `verified`; under `require` the API offers its pieces.
