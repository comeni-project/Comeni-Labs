# Release images and a pull-only install: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every release publishes two signed, multi-architecture images and an install bundle, so a lab installs Comeni with one command and no build: download the bundle, run `./install.sh`.

**Architecture:** One Python image (`ghcr.io/comeni-project/comeni`) serves every Python service, as the development Compose already does, and one web image (`ghcr.io/comeni-project/comeni-web`). The install bundle's `compose.yml` is **generated** from `docker-compose.yml` + `ops/compose/prod.yml` by `tools/release_bundle.py`, never hand-kept: `build:` becomes a pinned `image:`, host state under the checkout becomes named volumes, the paths that must be identical inside and outside containers (Wiener's run folders, the data and reference roots) move under one absolute `COMENI_HOME`, and the `ops/` files those services mount are copied into the bundle. `install.sh` prepares `COMENI_HOME`, writes `.env` with generated secrets and the host's ids, pulls and starts. The release workflow builds each architecture on its own native runner, pushes by digest, merges the manifest, signs it keylessly, attaches provenance and an SBOM, smoke-tests the bundle against the just-built images, and only then publishes the release.

**Tech Stack:** Docker Buildx, Docker Compose 2.24.4+, GitHub Actions (native `ubuntu-24.04-arm` runners), GHCR, Sigstore cosign (keyless), Python 3.12 (stdlib + PyYAML) for the generator.

**Spec:** `docs/superpowers/specs/2026-12-29-packaging-research.md` (approved approach, 2026-12-29: two images, a pull-only Compose as a release asset).

**Deviation (2026-12-29, operator's request):** `install.sh` and `.env` became one `comeni` script
(`start`, `stop`, `status`, `logs`) and a generated `settings.env` kept with the data in one folder
(`~/comeni` by default, remembered), so a person never meets a `.env` and an upgrade is the new
release's `./comeni start`. The image also lost ~40% (no git, trimmed Java, Docker client only).

## Global Constraints

- Actions pinned by commit SHA with the tag in a comment (`tests/repo/test_workflow_pins.py`): `docker/build-push-action@c3c9e263c25d99ce0380d002d59b67737d91b0dc # v7.4.0`, `docker/setup-buildx-action@f87e5991a6d7451dcb8d9637bfbc97413f497069 # v4.4.1`, `docker/login-action@8aa5831fb8d48d8f76594c7ddde61ae58019f550 # v4.8.0`, `docker/metadata-action@dc802804100637a589fabce1cb79ff13a1411302 # v6.2.0`, `sigstore/cosign-installer@881c63bd87e38389154debd8331404ce7ca8a3ab # v4.1.4`, `actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2`, `actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2`.
- Least privilege per job: only the image jobs get `packages: write`, `id-token: write`, `attestations: write`.
- Production behaviour is the production Compose's: registry signatures required, the API's MCP token required, no published database or Redis ports.
- The development workflow (`make dev`, `make prod`) is unchanged.
- One owner: the list of host state paths lives in `tools/dev_services.py`; the bundle generator and `install.sh` read it from there.
- No secrets in the bundle; `install.sh` generates them on the host.

## Review Focus

1. A host whose user is not uid 1000: the prebuilt image must still run Nextflow (its cache must be writable by any runtime user).
2. Wiener's run folders and the data roots must be the same absolute path inside and outside (sibling task containers); a relative `COMENI_HOME` must be refused.
3. The bundle must not depend on any file outside it (every `./ops/...` mount copied; dev-only services dropped).
4. The smoke test must use the images this run built, by digest, not a stale `latest`.
5. Re-running `install.sh` must not overwrite an existing `.env` or regenerate its secrets.

---

### Task 1: The Python image runs under any user id, and both images carry OCI labels

**Files:** `Dockerfile`, `frontend/Dockerfile`; test `tests/repo/test_release_images.py` (slow, Docker).

- [ ] **Step 1: Failing test (slow):** build the Python image, then `docker run --rm --user 4321:4321 <image> nextflow -version` exits 0; `docker inspect` shows `org.opencontainers.image.source`, `.version`, `.revision`, `.licenses`.
- [ ] **Step 2: Run, expect FAIL** (cache owned by 1000; no labels).
- [ ] **Step 3: Implement:** make `/app/.nextflow` writable by any user (`chmod -R a+rwX`) instead of `chown` to a build-time uid (keep `RUNTIME_UID` only if Compose still needs it); `ARG`s `VERSION`, `REVISION` and `LABEL`s on both images.
- [ ] **Step 4: Run, expect PASS.** Commit.

### Task 2: The bundle is generated

**Files:** `tools/release_bundle.py` (new), `tools/dev_services.py` (expose the state-path list), `ops/release/install.sh.in`, `ops/release/README.md.in`; tests `tests/repo/test_release_bundle.py`.

**Interfaces:** `python3 tools/release_bundle.py --version X.Y.Z --out dist/` writes `dist/comeni-X.Y.Z/` (`compose.yml`, `.env.example`, `install.sh`, `README.md`, the copied `ops/...` files) and `dist/comeni-X.Y.Z.tar.gz`.

- [ ] **Step 1: Failing tests:** every service of the production config is in the bundle except the dev-only ones, which are named with a reason (`wiki`); no service has `build:` or `container_name:`; the Python services use `ghcr.io/comeni-project/comeni:${COMENI_VERSION}` and `web` uses `comeni-web`; no bind source points outside the bundle (every `./ops/...` exists in it) except `/var/run/docker.sock` and `${COMENI_HOME}/...`; Wiener and data mounts are `${COMENI_HOME}/x:${COMENI_HOME}/x`; `docker compose -f compose.yml config` succeeds with the example `.env`; `install.sh` refuses a relative `COMENI_HOME` and leaves an existing `.env` untouched.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** the generator over `docker compose ... config --no-interpolate --no-path-resolution --format json`.
- [ ] **Step 4: Run, expect PASS.** Commit.

### Task 3: A local smoke test of the bundle

**Files:** `tools/release_smoke.sh` (new); test hook in `tests/repo/test_release_images.py` (slow).

- [ ] **Step 1:** the script takes a bundle directory and two image references, installs into a temporary `COMENI_HOME` under its own Compose project name and ports, waits for the API's, Wiener's and the web front end's health, and tears down with its volumes. It never touches another project's containers.
- [ ] **Step 2:** run it here against locally built images; record the result. Commit.

### Task 4: The release workflow

**Files:** `.github/workflows/release.yml`; `tests/repo/test_release_workflow.py` (extend).

- [ ] **Step 1: Failing tests:** the workflow has an `images` job (matrix `linux/amd64` on `ubuntu-latest`, `linux/arm64` on `ubuntu-24.04-arm`) per image pushing by digest; a `manifest` job merging digests, signing with cosign, attesting; a `smoke` job running `tools/release_smoke.sh` on the merged digests; the release job `needs` the smoke job and attaches the bundle; permissions are per job; every action is pinned.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run, expect PASS.** Commit.

### Task 5: Documentation and checks

- [ ] `docs/how-to/install.md`: "Install from a release" first (download, `./install.sh`, upgrade, verify a signature); the source install stays for developers.
- [ ] `docs/how-to/development/release.md`: what the workflow publishes and how to check it.
- [ ] `CHANGELOG.md` Unreleased.
- [ ] `make check` → green.
