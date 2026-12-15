# Signed registry releases, warn-only first (#661) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The registry signs each release with Sigstore, keyless. Comeni verifies each release on arrival and fingerprints each piece before it runs. In this first pull request a failure only **warns**: it is recorded and logged, and nothing is refused.

**Architecture:** The pure manifest lives in `comeni-core`: the layer's digest and one digest per piece folder, as canonical JSON, built by a small CLI that the registry's workflow runs. Verification is an adapter in `mendel-api` (`services/registry_trust.py`, using sigstore-python). `follow` fetches the two release assets, verifies them and stores the manifest beside the release. `measurers.usable_pieces`, the gate every server inspection passes, compares each piece folder with the stored manifest.

**Tech Stack:** Python 3.12, sigstore-python 4.6, httpx, GitHub Actions (`sigstore/gh-action-sigstore-python`).

**Spec:** `docs/superpowers/specs/2026-12-15-registry-trust-design.md` (rollout steps 1–3; steps 4–5 are a later pull request).

## Global Constraints

- The signer identity is `https://github.com/comeni-project/comeni-registry/.github/workflows/sign-release.yml@refs/tags/<tag>`. The issuer is `https://token.actions.githubusercontent.com`.
- The assets are `layer-manifest.json` and `layer-manifest.json.sigstore.json`.
- Canonical JSON: sorted keys, `separators=(",", ":")`, UTF-8, no trailing newline.
- The layer digest is `comeni_core.artifact.digest.digest_of_directory(layer)`. A piece's digest is `digest_of_directory(piece_folder)`. Piece folders are `measurers/<kind>/<id>` with a `piece/` directory.
- `comeni-core` stays pure: no network. Sigstore and HTTP live in `mendel-api`.
- Tests never call Sigstore or GitHub live. A stub verifier stands in for the real one; a recorded bundle arrives with the first signed release (step 4).
- The new setting `MENDEL_REGISTRY_SIGNATURES` takes `warn` (the default in this pull request) or `require`. `require` is wired and tested, but stays off until a signed release exists.
- In this pull request `MENDEL_TRUSTED_LAYERS`, the Dockerfile and Compose are unchanged (step 5).

## Review Focus

1. **A release with no assets** (every release before the workflow lands). Expected: warn mode switches as today and records "unsigned"; require mode does not switch. Pinned in Task 3.
2. **A piece edited on disk after verification.** Expected: warn mode logs it and still runs the piece; require mode leaves it out of the usable pieces. Pinned in Task 4.
3. **The configured root with no release followed (dev).** Expected: it counts as unsigned. Warn mode runs as today; require mode refuses its pieces. Pinned in Task 4.
4. **A manifest whose JSON is not canonical, or whose tag differs from the release.** Expected: it is untrusted, even with a valid signature. Pinned in Task 2.
5. **Assets that cannot be downloaded (offline).** Expected: the same as "unsigned"; `follow` never raises. Pinned in Task 3.

---

### Task 1: The manifest, in `comeni-core`

**Files:** Create `packages/comeni-core/src/comeni_core/registry_manifest.py`. Test `packages/comeni-core/tests/test_registry_manifest.py`.

**Interfaces (produces):**

```python
SIGNER_ISSUER = "https://token.actions.githubusercontent.com"
def signer_identity(tag: str) -> str     # the URI in Global Constraints
MANIFEST = "layer-manifest.json"; BUNDLE = "layer-manifest.json.sigstore.json"
class LayerManifest(BaseModel): tag: str; commit: str; layer: str; pieces: dict[str, str]  # frozen, extra=forbid
def piece_folders(layer: Path) -> list[Path]
def build(layer: Path, tag: str, commit: str) -> LayerManifest
def canonical(manifest: LayerManifest) -> bytes
def read(raw: bytes) -> LayerManifest     # ValueError unless raw == canonical(parsed)
def main(argv: list[str] | None = None) -> int   # `python -m comeni_core.registry_manifest LAYER --tag T --commit C` writes canonical bytes to stdout
```

- [x] Write the tests: `test_build_names_every_piece_folder` (on a tmp layer with two pieces and a folder with no `piece/`); `test_canonical_round_trips`; `test_read_refuses_non_canonical_bytes` (the same content, re-indented); `test_the_cli_writes_the_canonical_manifest`; `test_signer_identity_names_the_registry_workflow_and_the_tag`. Run them. Expected: FAIL, no module.
- [x] Implement the module and add an `if __name__ == "__main__": raise SystemExit(main())`. Run the tests. Expected: PASS. The purity guard (`make guards`) passes.
- [x] Commit `feat(core): the registry layer manifest a release signs (#661)`.

### Task 2: Verification, in `mendel-api`

**Files:** Create `packages/mendel-api/src/mendel_api/services/registry_trust.py`. Test `packages/mendel-api/tests/test_registry_trust.py`.

**Interfaces (produces):**

```python
class Untrusted(Exception): ...           # the reason, in words
class Verify(Protocol):
    def __call__(self, data: bytes, bundle: bytes, identity: str, issuer: str) -> None: ...
def sigstore_verify(data, bundle, identity, issuer) -> None   # Verifier.production(); Bundle.from_json; policy.Identity; raises Untrusted
def verified(manifest: bytes, bundle: bytes, tag: str, verify: Verify = sigstore_verify) -> LayerManifest
def check_layer(layer: Path, manifest: LayerManifest) -> list[str]   # problems: the layer's digest, each piece's
```

`verified` raises `Untrusted` on a failed signature, a non-canonical manifest, or a manifest whose `tag` is not `tag`.

- [x] Write the tests with a stub `verify` that records its arguments: `test_a_verified_manifest_is_returned` (the stub was called with `signer_identity(tag)` and `SIGNER_ISSUER`); `test_a_failed_signature_is_untrusted`; `test_a_manifest_for_another_tag_is_untrusted`; `test_non_canonical_bytes_are_untrusted`; `test_check_layer_names_a_changed_piece` (tmp layer: build, edit one file, then check); `test_a_bundle_that_is_not_one_is_untrusted` (the real `sigstore_verify` with garbage bytes raises `Untrusted` without reaching the network: it fails at `Bundle.from_json`). Run them. Expected: FAIL.
- [x] Implement. Run. Expected: PASS.
- [x] Commit `feat(api): verify a registry manifest's Sigstore bundle (#661)`.

### Task 3: `follow` fetches, verifies and records

**Files:** Modify `services/github_releases.py` (`asset(tag: str, name: str) -> bytes | None`: the release's asset by name, or `None` when the release has none or cannot be read), `services/registry_releases.py` (`_fetch` verifies, `FollowStatus.signed: dict[str, str]`), and `settings.py` (`registry_signatures: Literal["warn", "require"] = "warn"`). Test `packages/mendel-api/tests/test_registry_releases_signed.py`. Diagnostics: new codes in `diagnostics.yml` for an unsigned and an untrusted release.

**Interfaces:**
- Produces `registry_releases.manifest_of(tag) -> LayerManifest | None` (the stored, verified manifest) and `registry_trust.trusted_manifest(root: Path) -> LayerManifest | None` (the manifest stored beside the folder in use; `None` for the configured root).
- When `_fetch(tag)` verifies a release, it writes `<registries_root>/<tag>/layer-manifest.json`, read-only like the layer. `meta` gains `"signed": "verified" | "unsigned" | "untrusted: <why>"`.
- `_usable(tag)`: in `require` mode, a release that is not `verified` is refused with its reason, like a release that fails to load. In `warn` mode the reason is logged and recorded, and the release is usable.

- [x] Write the tests, with a fake source as the existing `follow` tests use (find it with `grep -rn "def follow" packages/mendel-api/tests`) and a stub verifier: `test_an_unsigned_release_is_followed_in_warn_mode_and_recorded`; `test_an_unsigned_release_is_not_followed_in_require_mode`; `test_a_verified_release_stores_its_manifest`; `test_a_changed_download_is_untrusted` (a manifest whose layer digest differs); `test_assets_that_cannot_be_read_count_as_unsigned`. Run them. Expected: FAIL.
- [x] Implement. Run these tests and all existing `registry_releases` tests. Expected: PASS.
- [x] Commit `feat(api): follow verifies a release's signature; warn-only by default (#661)`.

### Task 4: Every server run checks the piece's fingerprint

**Files:** Modify `services/measurers.py` (`usable_pieces`). Test `packages/mendel-api/tests/data/test_piece_fingerprints.py` (or beside the existing `usable_pieces` tests).

**Interfaces:** Consumes `trusted_manifest(root)` and `piece_folders`. Each piece from a trusted layer (today's `trusted_layers` check stays as it is) is also checked against the trusted manifest: its `folder` digest must equal `manifest.pieces[<relative folder>]`. Digests are cached for the call only.

- [x] Write the tests: `test_a_piece_matching_the_manifest_is_usable`; `test_a_changed_piece_is_left_out_in_require_mode`; `test_a_changed_piece_is_logged_and_kept_in_warn_mode` (with `caplog`); `test_an_unsigned_root_is_left_out_in_require_mode_and_kept_in_warn_mode`. Run them. Expected: FAIL.
- [x] Implement. Run these and the data/inspection tests. Expected: PASS.
- [x] Guard evidence: remove the fingerprint comparison and confirm `test_a_changed_piece_is_left_out_in_require_mode` fails. Record it in the guard ledger.
- [x] Commit `feat(api): a piece's fingerprint is checked before it runs (#661)`.

### Task 5: Docs, changelog, `make check`

- [x] Settings reference (`MENDEL_REGISTRY_SIGNATURES`), the explanation of what runs where (find it with `grep -rln "MENDEL_TRUSTED_LAYERS" docs`), the registry release procedure, and CHANGELOG `mendel-api` and `comeni-core`.
- [x] `make check` and `make guards`. Expected: pass.
- [x] Push, then open a pull request. Its base is `feat/660-mendel-agent` until #663 merges; it closes nothing yet (#661 stays open for steps 4–5).

### Task 6 (in `comeni-registry`): the signing workflow

**Files:** `.github/workflows/sign-release.yml` in a worktree of `comeni-registry` on branch `feat/sign-releases`, from `origin/main`.

- On `release: published`. Permissions: `id-token: write` and `contents: write`, nothing else.
- Steps:
  - Check out the release tag.
  - Install the engine at a pinned commit that has Task 1 (`ENGINE_REF`, as `ci.yml` does).
  - Run `uv run python -m comeni_core.registry_manifest . --tag "$TAG" --commit "$(git rev-parse HEAD)" > layer-manifest.json`.
  - Sign it with `sigstore/gh-action-sigstore-python`, pinned by SHA.
  - Upload both files with `gh release upload "$TAG" layer-manifest.json layer-manifest.json.sigstore.json`.
- [x] Write the workflow and a CHANGELOG fragment. Open a pull request in `comeni-registry` that states it depends on the Comeni pull request (`ENGINE_REF` is bumped to its merge commit before merging).
- [x] Never merge either pull request without the operator.

## Deviations (recorded while executing)

- Task 1: canonical bytes are pydantic's compact JSON (declared field order, pieces sorted):
  `comeni-core`'s purity allowlist has no `json`. The CLI is `mendel manifest` in
  `mendel-compiler`, which the registry's CI already installs, not a `comeni_core` module.
- Task 3: the verdict is `<tag>/signature.json`, with the verified manifest beside it, not a
  field in `release.yml` (which `locate` reads strictly); an `unsigned` verdict is checked again
  on every look, since the workflow signs just after the release is published. In `require`
  mode a refused release already in use stays current; its code is what the run-time check
  stops. No new diagnostic codes: `follow`'s refusals are plain reasons.
- Checked for real: the dev worker followed v0.8.0 from GitHub and recorded it `unsigned`; the
  workflow's exact install wrote a manifest equal to the local one; GitHub's tarball of v0.8.0
  and a checkout at v0.8.0 have the same layer digest.

## Later (rollout steps 4–5, a separate pull request)

- Record a real bundle from the first signed release as a test fixture.
- Flip the default to `require`.
- Remove `MENDEL_TRUSTED_LAYERS`.
- Add the dev escape (`COMENI_UNSIGNED_REGISTRY=run`, refused by the production Compose file) and the Dockerfile's build-time check.
