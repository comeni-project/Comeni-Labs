# Onboarding Part 4: `--maintainer` — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** `comeni start --maintainer` installs the same product with the forge on; Settings gains
the forge's GitHub token and registry repository; the setup card adds three maintainer lines and
the forge tour.

**Architecture:** The release builds a third image from the Dockerfile's `forge` target. The
launcher keeps the choice in `settings.env` and the bundle's compose picks the image and
`COMENI_FORGE` from it. The token and the repository become settings in a *Publishing* section that
shows only with the forge on; the publisher reads them from the installation, the environment
still winning. Facts and lines follow Parts 1–2's registries: two facts, three lines, one tour.

**Tech Stack:** POSIX shell (launcher), GitHub Actions, Python (release bundle, mendel-api,
comeni-core settings), React.

**Spec:** `docs/superpowers/specs/2027-01-01-onboarding-design.md` (§ `--maintainer`)

## Global Constraints

- Parts 1–3 are in place.
- Actions stay pinned by commit SHA. The new image follows the others: both architectures,
  push-by-digest, a manifest, the smoke test.
- A token is never shown, logged or sent to a model. It is reported as *set* / *not set*.
- The environment wins over Settings for both values (`FROM_ENV`), so a source install keeps
  working unchanged.
- Maintainer lines and the forge tour show only when `/health/forge` says on (`ForgeOnly`,
  `useForgeOn`). Their facts are `null` with the forge off and never call GitHub.
- Copy (board, final): section *Publishing* / *Used by the forge to propose tools and publish
  releases.*; rows *GitHub token for the forge* / *Needs write access to the registry repository's
  contents.* and *Registry repository* / *A fork, or the registry itself if you can write to it.*;
  card lines and tour stops as in Tasks 5–6.

## Review Focus

1. **Upgrading a maintainer install**: `comeni start` without the flag keeps the forge image and
   the forge on. Test: Task 2, `the choice is remembered`.
2. **Turning it off**: `comeni start --no-maintainer` goes back to the runtime image and the forge
   off, leaving the forge's data in place. Test: Task 2, `no-maintainer switches back`.
3. **GitHub down or rate-limited** while Home loads: the two facts answer `null` within their
   timeout, and answers are cached so Home does not call GitHub on every visit. Test: Task 4,
   `GitHub away is null, and answers are cached`.
4. **A token without write access**: the line stays not done and *Check* says *GitHub accepts this
   token, but it cannot write to owner/repository.* Test: Task 3, `a read-only token is named as such`.
5. **An env token and a Settings token both set**: the env one is used and the row says it comes
   from the environment (locked). Test: Task 3, `the environment wins`.

---

### Task 0: The operator's decision on where the token lives

Stop and ask before Task 3. The options (spec: this changes who holds the token):

- **A. A secret setting (recommended).** Stored sealed with the install's settings key, like model
  API keys; read only by the forge's publishing code; the environment still wins. The guard that
  only `forge_publish` holds a token becomes *only the publishing code reads the token setting*.
  Cost: the token sits in the database (sealed) instead of only in the worker's environment.
- **B. Environment only, set by the launcher.** `comeni start --maintainer --github-token-file F`
  writes it to `settings.env`; Settings shows *set / not set* and how to change it. Cost: no field
  in the app; changing it means restarting with the flag.
- **C. Environment only, as today.** Maintainers edit `settings.env`. Cost: contradicts the release
  rule that nothing needs editing by hand.

Record the choice as a `Ruling:` in the ledger. Tasks 3–4 are written for A; for B, Task 3 becomes
the launcher flag and a read-only row, and Task 4's token fact reads the environment.

---

### Task 1: The release builds the forge image

**Files:**
- Modify: `.github/workflows/release.yml` (build matrix:
  `{name: comeni-forge, file: Dockerfile, target: forge}`; manifest matrix and `IMAGES` gain
  `comeni-forge`; the notes name the image)
- Modify: `tools/release_bundle.py` (a `FORGE_IMAGE` beside `PYTHON_IMAGE`)
- Test: `tests/repo/test_release_workflow.py`, `tests/repo/test_release_images.py`

- [x] **Step 1: Write the failing tests**: `the release builds and publishes the forge image`
  (matrix and manifest list it); `the forge image is the Dockerfile's forge target`.
- [x] **Step 2: Run** `uv run pytest tests/repo/test_release_workflow.py tests/repo/test_release_images.py -q` — FAIL.
- [x] **Step 3: Implement.**
- [x] **Step 4: Run** — PASS. **Commit** `build(release): publish the forge image beside the runtime one`

---

### Task 2: `--maintainer` in the launcher and the bundle

**Files:**
- Modify: `ops/release/comeni.in` (`start` accepts `--maintainer` and `--no-maintainer`, kept as
  `COMENI_MAINTAINER=yes|no` with the existing `set_setting`; `help` lists them; the image check
  and `cleanup` know `comeni-forge`)
- Modify: `tools/release_bundle.py` (the Python services' image is
  `${COMENI_SERVER_IMAGE:-ghcr.io/comeni-project/comeni}:${COMENI_VERSION}`; `COMENI_FORGE` passed
  through), and `comeni.in`'s `compose()` exports `COMENI_SERVER_IMAGE` and `COMENI_FORGE=on|off`
  from the kept choice
- Modify: `ops/release/install.sh.in` help text (options after `sh -s --` already reach `start`)
- Test: `tests/repo/test_release_bundle.py`

- [x] **Step 1: Write the failing tests** (the bundle tests already run the launcher against a
  fake `docker`): `--maintainer runs the forge image with the forge on`; `the choice is
  remembered` (a second `start` without the flag keeps it); `no-maintainer switches back`.
- [x] **Step 2: Run** `uv run pytest tests/repo/test_release_bundle.py -q` — FAIL.
- [x] **Step 3: Implement.**
- [x] **Step 4: Run** — PASS; `tools/release_smoke.sh` still passes where it ran before (it needs
  Docker: run it if the earlier releases ran it locally, else say it was not run).
- [x] **Step 5: Commit** `feat(launcher): --maintainer installs Comeni with the forge on`

---

### Task 3: Publishing settings (option A)

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/settings/catalogue.py`: new Section
  `PUBLISHING` (page `registry`, key `publishing`, title *Publishing*, lede above, requires the
  forge as `FORGE` does), holding `FORGE_TOKEN = Setting.secret(key="publishing.github_token",
  env="COMENI_FORGE_GITHUB_TOKEN", …)` and `REGISTRY_REPO = Setting.text(key="publishing.repository",
  env="MENDEL_REGISTRY_REPO", default="comeni-project/comeni-registry", …)`. Delete
  `GITHUB_TOKEN` (`registry.github`) and its reporter: the replacement deletes what it replaces.
- Modify: `packages/mendel-api/src/mendel_api/services/github_publisher.py` (token and repo from
  `installation().get(...)`), `services/forge/publishing.py`, `services/reports.py`,
  `services/settings_actions.py` (a *Check* action for `publishing.github_token` and
  `publishing.repository`: `GET https://api.github.com/repos/{repo}` with the token; answers one
  of *GitHub accepts this token and it can write to {repo}.*, *GitHub accepts this token, but it
  cannot write to {repo}.*, *GitHub does not accept this token.*, *{repo} was not found.*,
  *GitHub could not be reached.*)
- Modify: the guard that only `forge_publish` holds a token (find it with
  `grep -rn "forge_publish" tests/guards`) to its new wording; guard ledger entry.
- Test: `packages/comeni-core/tests/test_settings_catalogue.py`,
  `packages/mendel-api/tests/forge/test_github_publisher.py`,
  `packages/mendel-api/tests/settings/test_settings_actions.py`

- [x] **Step 1: Write the failing tests**: `publishing shows only with the forge`; `the token is
  a secret and never shown`; `the publisher reads the token and repository from the install`;
  `the environment wins`; `a read-only token is named as such` (recorded GitHub answer with
  `permissions.push: false`); `the check says when GitHub is away`.
- [x] **Step 2: Run** the three files — FAIL.
- [x] **Step 3: Implement**; update every test that referred to `registry.github`.
- [x] **Step 4: Run** — PASS; prove the reworded guard red once; record it.
- [x] **Step 5: Commit** `feat(settings): the forge's GitHub token and registry repository in Settings`

---

### Task 4: Two facts

**Files:**
- Modify: `packages/mendel-api/src/mendel_api/services/onboarding.py`
- Test: `packages/mendel-api/tests/test_onboarding.py`

**Interfaces:**
- Produces: `FactKey.FORGE_TOKEN = "forge_token"` (the token can write to the repository),
  `FactKey.REGISTRY_REPO = "registry_repository"` (the repository can be reached),
  `FactKey.FORGE_TOURED = "toured_the_forge"`; each `null` with the forge off; the GitHub answer
  cached for 10 minutes per (token digest, repo) in the process.

- [x] **Step 1: Write the failing tests**: `forge facts are null with the forge off`; `a token that
  can write ticks both`; `GitHub away is null, and answers are cached` (a transport counting calls:
  two `onboarding()` calls, one request).
- [x] **Step 2: Run** — FAIL. **Step 3: Implement** (reuse Task 3's check function; one owner).
  **Step 4: Run** — PASS.
- [x] **Step 5: Commit** `feat(onboarding): maintainer facts, cached`

---

### Task 5: Maintainer lines and guides

**Files:**
- Modify: `frontend/src/onboarding/steps.ts` (a `for: "forge"` field on `Step`; `SetupCard`
  groups those under *For maintainers* and shows them only with the forge on),
  `frontend/src/ui/guides.ts` (`forge-token` → `/settings`, `publishing.github_token`;
  `registry-repository` → `/settings`, `publishing.repository`)
- Test: `frontend/src/onboarding/SetupCard.test.tsx`

| id | title | body | done | fact | show |
|---|---|---|---|---|---|
| token | Add the forge's GitHub token | The forge uses it to open pull requests and publish registry releases. It needs write access to the registry repository. | Done when GitHub accepts the token with write access. | forge_token | guide forge-token |
| repo | Set the registry repository | The repository where the forge opens pull requests and publishes releases. | Done when Comeni can reach the repository. | registry_repository | guide registry-repository |
| forgetour | Take the forge tour | A short walk through the forge, from importing a tool to publishing a release. | Done when you finish it. | toured_the_forge | tour the-forge, stop 1 |

Guide copy: *Add the forge's GitHub token* / *The forge uses this token to open pull requests and
publish releases. Press Check to see if GitHub accepts it.*; *Set the registry repository* /
*The forge sends new tools to this repository as pull requests. Releases are published from here
too.*

- [x] **Step 1: Write the failing tests**: `maintainer lines show only with the forge on, under For
  maintainers`; `the count covers them` (*3 of 9 done*).
- [x] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** — PASS.
- [x] **Step 5: Commit** `feat(onboarding): maintainer lines on the setup card`

---

### Task 6: Tour `the-forge`

**Files:**
- Modify: `frontend/src/ui/tours.ts`; targets `data-guide="registry.forge-this"` on *Forge this*
  (registry tool detail), `data-guide="forge.proposals"` on the forge's tabs and list,
  `data-guide="registry.cut-release"` on Releases' *Cut a release* card
- Test: `frontend/src/ui/Tours.test.tsx`

| n | page | target | title | body |
|---|---|---|---|---|
| 1 | `/registry?q=dragen` | registry.forge-this | Import a tool | Forge this brings in a tool that isn't in your registry yet. The forge reads the tool's source and drafts a registry entry for it, tests included. |
| 2 | `/forge` | forge.proposals | Review what the forge drafted | Proposals move from Needs you to Merged. Open one to see each field the forge filled in and why. Fix anything wrong and run the tests before you approve it. |
| 3 | `/registry/releases` | registry.cut-release | Publish a release | Merged tools wait here until you publish a release. Releases are signed, and other installs pick them up the next time they check. |

Stop 1's page must select a tool that is not in the registry: pick the search by the catalogue's
own state at implementation (the board used `dragen/germline`); if no such tool is found, the stop
is skipped by the engine's unfilled-page rule. Stop 3 adds *The red message is there because no
GitHub token is set yet.* only when the token fact is not true.

- [x] **Step 1: Write the failing tests**: `the forge tour has three stops`; `stop 3 mentions the
  token only while it is missing`.
- [x] **Step 2: Run** — FAIL. **Step 3: Implement**; extend the target guard run.
  **Step 4: Run** — PASS; walk the tour in the browser with the forge on (restart the dev Mendel
  server with `COMENI_FORGE=on`, then back off) and compare with the board.
- [x] **Step 5: Commit** `feat(onboarding): the forge tour`

---

### Task 7: Check and document

- [x] `code-health` on the branch diff; `make check` on the fresh databases;
  `npx vitest run && npx tsc -b`.
- [x] `docs/how-to/install.md`: replace *It has no forge … use a source install for the forge*
  with the `--maintainer` way; `CHANGELOG` (`Release`, `Deployment`, `comeni-core`, `mendel-api`,
  `frontend`).
- [x] Tick steps, *Done* section; `docs/notes/now.md`; the operator decides the release version.

## Done (2027-01-02)

Task 0: the operator chose option A (an encrypted secret setting; the environment wins).

Rulings:
- The launcher was tested against the bundle tests' fake `docker`; `release_smoke.sh` was not run
  (it needs the published images).
- The token setting's environment name is `COMENI_FORGE_GITHUB_TOKEN`, so on the worker the
  environment wins through the resolver; the guard that only `mendel-worker` holds that variable
  stands, and a new guard keeps `github_publisher._token` the one reader of the stored token.
- `settings.registry_repo` is gone: `github_publisher.repository()` owns the repository.
- The check is the menu's Check line (`reports.CHECKS`), not a collection action.
- GitHub's answer is kept ten minutes per token digest and repository.
- The forge tour's last stop leaves the missing-token sentence to the Releases page.
- Maintainer lines are marked `forMaintainers` and shown with the forge on; their caption is in
  sentence case (the app's label rule).
- The forge tour was not walked in the browser with the forge on: no proposal exists on the dev
  stack, and the registry tool stop depends on the catalogue holding a tool not in the registry.
