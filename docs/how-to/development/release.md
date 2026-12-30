# Cutting a release

*Serves: **all four steps**. How a change to any part of the loop reaches a user.*

Comeni releases as **one product version** (decided 2026-12-03): every package and the web app
carry the same version, one tag `v<version>` names it (`v0.0.1`), the changelog has one section
for it, and one GitHub Release holds every package. Pushing the tag is the whole request: a
workflow checks it, reads the notes out of the changelog, builds every package and cuts the
Release.

## Which number moves

| the change | bump | example |
|---|---|---|
| a fix, a message, an internal refactor | **`0.0.x`** | `MD0223`'s wording; splitting a module with no change to its surface |
| new behaviour — a new field, a new setting, a new diagnostic code | **`0.x.0`** | `MD0001`–`MD0009`; `Pipeline.ai`; a new `derives:` transform |
| the artifact format moves, or a public surface breaks | **`x.0.0`** | `pipeline.yml` version 3 → 4; a renamed CLI verb |

Three rules that follow from that table but are not obvious in it:

**A new diagnostic code is a feature, not a fix.** It only ever refuses, so it feels like a
tightening — but a laboratory runbook can cite `MD0002`, which makes its arrival new surface
somebody can depend on. That is the same reasoning that means a code is *never renumbered*.

**A `SCHEMA_VERSION` bump is always `x.0.0`.** `pipeline.yml`'s version lives in `comeni-core`,
and a file written by a newer Mendel is refused by an older one (`MD0207`). That is the
definition of a break, and naming it here means nobody has to argue it case by case. The bump
also adds its upgrade step in `comeni_core.artifact.upgrade` and a file of the old version in
`tests/fixtures/old-pipelines/`, so files from the last release still open;
`tests/artifact/test_upgrade.py` fails until both exist.

**The bump is judged, not derived.** Nothing in the release workflow can tell a fix from a
feature; its job is to refuse a tag that disagrees with a manifest's version, not to decide which
number was right. A wrong bump is a review comment, which is why the version lands
in a pull request before it lands in a tag.

**Before `1.0.0`, `0.x.0` may still break something.** The table is the discipline this project
holds itself to, not a promise semantic versioning makes on its behalf — under semver everything
below `1.0.0` is permitted to break. If you break a surface, say so in the changelog entry
whichever number you moved.

## The procedure

1. **Write the changelog entries as work lands.** In `CHANGELOG.md`, under `## [Unreleased]`, in
   the `### <package>` section the change belongs to (`### Documentation`, `### Deployment` and
   `### frontend` sit beside the packages). Add a section if there is none.
2. **Move `[Unreleased]` to a version heading** — `## [0.0.1] - 2026-12-08` — and open a fresh
   empty `## [Unreleased]` above it. The whole section, its `###` headings included, becomes the
   Release's notes.
3. **Set the version everywhere** it is written: the root `pyproject.toml`, every
   `packages/*/pyproject.toml`, and `frontend/package.json` (`npm version <v>
   --no-git-tag-version` in `frontend/`). Then `uv lock` and `make client`. The code reads its
   version from these manifests (`__version__` and each API's documented version), so nothing else
   is edited; `tests/repo/test_release_workflow.py` fails while any of them disagrees.
4. **Commit and open a pull request.** The version and the notes get reviewed like anything
   else — this is where a wrong bump gets caught.
5. **After it merges, tag and push:**

   ```bash
   git checkout main && git pull
   git tag v0.0.1
   git push origin v0.0.1
   ```

6. **Watch it.** `gh run watch` — the workflow checks the tag against every manifest, runs
   `make check`, extracts the notes, builds an sdist and a wheel of every package, and cuts the
   Release, titled *Comeni Labs 0.0.1*.

**Moving the registry submodule to a new release** changes the files the tests compare against.
Run `make fixtures`, which rewrites the saved pipeline, the example's `main.nf` and the report's
golden files from a build, and read the diff: it should show the new release and nothing you
cannot explain. Two pins are left to you on purpose, because each states a fact somebody should
notice changing: a contract's digest in `packages/comeni-core/tests/test_digest.py`, and the
registry's rules in `tests/emit/test_counts.py`.

## What the workflow refuses, and why

| it refuses when | because |
|---|---|
| the tag is not `v<major>.<minor>.<patch>` | a typo would otherwise release nothing quietly |
| a manifest's version disagrees with the tag | a tag is a claim about a version, and the two disagreeing is the release-time shape of `MD0223` |
| the changelog has no `## [<version>]`, or it is empty | a release cut with empty notes is worse than one that failed to cut — it looks finished |
| `make check` fails | nothing ships from a red tree |
| an image fails to build on either architecture | a release that runs on some machines only is not one release |
| the install bundle does not come up healthy on the images just built | the bundle is what a lab runs; it is checked before anything is published |

It gates on `make check` rather than `make verify`: `verify` needs Docker and the slow lane, and
the nightly workflow already runs those against `main`. A release blocked on a container pull is
a release people stop cutting.

## What a release publishes

Five jobs, in order. **check**: the gate, the wheels, the notes and the install bundle
(`tools/release_bundle.py`). **images**: each image (`comeni` for every Python service,
`comeni-web` for the browser app, `comeni-labs` the Docker-only launcher, built from the bundle)
built for `linux/amd64` and `linux/arm64`, each on its own native
runner, with provenance and an SBOM, pushed by digest only. **manifest**: the two architectures
joined into one index per image under a `candidate-<commit>` tag, signed keylessly with cosign.
**smoke**: the release installed on exactly those digests twice, by its own `install.sh` and by
the launcher image (`tools/release_smoke.sh`, in a temporary home), every service healthy. **publish**: only then the `<version>` and `latest` tags, and the GitHub
Release with the wheels, the bundle and `SHA256SUMS`. A failed release leaves at most a
candidate tag, never a version tag.

To check a published image:

```bash
cosign verify ghcr.io/comeni-project/comeni:<version> \
  --certificate-identity-regexp '^https://github.com/comeni-project/Comeni-Labs/' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

## What this does not do

Releases are published to GitHub Releases. Install a package from its Git tag:

```bash
uv add "comeni-core @ git+https://github.com/comeni-project/Comeni-Labs@v0.0.1#subdirectory=packages/comeni-core"
```

The wheels are not signed; the images are (above). Registry releases are signed in their own
repository.

**No automatic version bumping.** Tools that do it want to own the changelog too, and this one is
written by hand on purpose — in the same register as the working notes, carrying the reasoning
rather than a list of commit subjects.

## Dependencies between packages

Each package declares a **lower bound and no cap** on the workspace packages it imports:
`comeni-core>=0.0.1`. Every package moves together, but each can still be installed alone from
the tag, and the bound is what stops it pairing with an older sibling that predates a type it
imports. A cap says nothing the one version does not, and breaks the next release until somebody
edits a file. Both directions are enforced by `tests/repo/test_packaging.py`.

**Raise a lower bound when you start depending on something new.** Adding a field to
`comeni-core` and using it from `mendel-compiler` means `mendel-compiler` now needs that version,
and nothing infers that for you.
