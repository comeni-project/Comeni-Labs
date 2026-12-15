# Trusting code the server runs: signed registry releases (#661)

Status: design, for the operator's approval. Grounded in `main` at f0a26cee (after #662).

## Intent

Registry pieces (format readers, codecs, code measurers) are Python that runs on the lab's
own server against people's files. A Comeni installation should run such code **only if the
registry signed it and it is unchanged since**. The operator chose the safest option
(2026-12-15): signed releases *and* a fingerprint check at every run.

## How it works today

- `MENDEL_TRUSTED_LAYERS` (`settings.trusted_layers`, default `[0]`) names the layer
  **positions** whose pieces may run (`services/measurers.py::_trusted`). Whatever files sit
  in layer 0 are trusted.
- Releases are followed by the worker (`services/registry_releases.py::follow`): GitHub's tarball
  of a tag is downloaded (`services/github_releases.py`), its `digest_of_directory` is recorded
  in the release's `meta`, and `current` switches to it only if it loads. Nothing checks that
  the tarball is what the registry published.
- Releases are *tagged* by Mendel's worker through the GitHub API (`services/forge_releases.py`),
  not by the registry's own CI.
- With no release followed, the configured root runs: the image's copied `registry/`
  (`Dockerfile`) or the dev submodule.
- Every server run of a piece goes through the inspection subprocess
  (`services/inspect.py::launch`); the forge's proof also runs in it.
- Safeguards that stay: the piece import allowlist (`mendel lint` MD0027, guard
  `tests/guards/test_inspector_pieces.py`), the short-lived sandboxed child process, and the
  forge rule that drafted code runs only after a person approves it (`work.py::unreviewed`).

**The gap:** trust is by position, not by content. Swapped files in layer 0, or a tampered
download, would run.

## Goals

1. **Signed at the source.** The registry repo's own CI signs each release; the signing key
   never exists in Comeni or on an installation.
2. **Verified on arrival.** `follow` switches to a release only if its signature verifies against
   a public key Comeni ships, and its downloaded files match the signed fingerprints.
3. **Verified at every run.** Before a piece runs on the server, its folder's digest is checked
   against the verified manifest; a mismatch refuses the run with a diagnostic.
4. **Nothing unsigned runs by default.** A layer with no verified manifest lists its pieces as
   untrusted (as today's untrusted layers are) and never runs them.

## Non-goals

- Pipeline-time pieces (a measuring step inside a Nextflow run on Wiener): they are pinned by
  digest in `pipeline.yml` already and run in the pipeline's container, not on the server.
- Contracts, rules and vocabulary (data, not code): they are not signed by this work.
- Lab overlays that bring code: dropped as a direction; nothing here enables them.
- Any claim of a security sandbox; the docs keep saying the allowlist is a tripwire.

## Anti-goals

- A switch that is on in production by accident. The dev escape (below) is refused by the
  production Compose file and logged loudly whenever it is used.
- Verifying only at download. The run-time check is the point of the operator's choice.

## Approaches (decided)

1. *Fingerprint pin only* — rejected: a tampered release would get pinned.
2. *Signature only* — rejected: files changed after install would run.
3. **Signature on arrival + fingerprint at every run** — chosen by the operator (2026-12-15).

## Design

### The manifest

A release carries two assets, made by the registry's release workflow:

- `layer-manifest.json`: `{"tag", "commit", "layer": <digest_of_directory>, "pieces":
  {"measurers/formats/fastq": <digest>, ...}}`, canonical JSON (sorted keys, no spaces), one
  digest per piece folder that holds code, using `comeni_core.artifact.digest`.
- `layer-manifest.json.sig`: an Ed25519 signature of those exact bytes.

*My call:* Ed25519 through `cryptography` (already a dependency of `comeni-core` and
`mendel-api`), not Sigstore: verification is offline and pure, and adds no dependency. The cost
is a key to rotate by hand (below).

### Signing (in `comeni-registry`)

A workflow on tag push computes the manifest with the same digest code (installed from the
pinned Comeni version), signs it with `REGISTRY_SIGNING_KEY` (a repository secret, usable only
by that workflow on tags of `main`), and attaches both assets to the release. Mendel's worker
keeps cutting the tag; it never sees the key. A release without assets is not followed (below),
so the order of tag-then-sign is safe.

### Public keys (in `comeni-core`)

`comeni_core/registry_keys.py`: a tuple of `(key_id, public_key_bytes)`. Pure data, no I/O.
Rotation = add the new key in a Comeni release, sign with it, then remove the old one in a later
release. A manifest names its `key_id`.

### Verifying on arrival (`registry_releases.follow`)

After download: fetch both assets; verify the signature with the named key; check `layer` and
each `pieces` digest against the downloaded folder; store the manifest beside the release (read
only, like the layer). Any failure leaves `current` where it was and writes the reason to
`status.json`, as a load failure does today (new diagnostic code).

### The configured root (image and dev)

- **Image:** `Dockerfile` fetches the two assets for the submodule's release tag at build time
  and verifies them the same way; if the submodule is not at a signed tag the build fails.
  (*My call:* fail the build, not ship an image whose pieces silently never run.)
- **Dev:** the submodule is a working checkout, so it has no valid manifest. `COMENI_UNSIGNED_
  REGISTRY=run` lets an unsigned configured root run pieces, logs a warning at every start, and
  is set only in `docker-compose.yml`; `docker-compose.prod.yml` refuses to start with it set.
  Tests use a throwaway key pair generated in a fixture, not the escape.

### Verifying at every run (`services/inspect.py`)

Before `launch` spawns the child, every piece it will load is checked: the piece folder's digest
must equal the verified manifest's entry for that folder. A piece with no entry, or a different
digest, is refused with a new diagnostic and becomes an undetermined result, as a failing piece
does today. Cost: hashing a few small folders per inspection; the digest of a folder is cached
for the life of the request only, never across requests (a cache across requests would
reopen the gap).

### `MENDEL_TRUSTED_LAYERS`

*My call:* **removed.** A layer runs code if and only if it is verified; a position list adds a
second answer to the same question. The own layer holds learned rules only and has no manifest,
so it never runs code — the same as today's default. The setting's removal is a breaking change
noted in `CHANGELOG.md`; a set value logs that it is ignored.

### The forge's drafts

Unchanged: a drafted piece runs in the forge's proof only after a person approves its code
(`unreviewed`), in the same sandboxed child, against public golden examples and the person's own
sample's first bytes. That is a person vouching for code they read, not the registry; the proof
path does not consult the manifest. The spec records this so it is a decision, not an oversight.

### Rollout order

Enforcement before a signed release exists would stop every piece from running. So:
(1) the registry's signing workflow and its key; (2) a signed registry release; (3) Comeni
verifies and records manifests but only *warns* on failure, in one commit; (4) the submodule
bumped to the signed tag; (5) enforcement on, the setting removed, the Dockerfile check added.
Steps 3 and 5 can land in the same pull request if step 2 is already out.

## Tests and guards

- Unit: manifest canonical bytes, sign/verify round trip with a fixture key, tampered manifest,
  wrong key id, a piece folder changed after verification.
- `follow`: a release with no assets, a bad signature, and a digest mismatch each leave `current`
  unchanged with the reason in `status.json`.
- Guard (ledger entry): a server inspection whose piece file is edited after verification is
  refused — shown to fail with the run-time check removed.
- `make verify` and `make guards` pass; the inspector guard and allowlist stay as they are.

## Done when

- The registry repo's release workflow signs; a real release (the next registry tag) carries
  both assets and an installation follows it.
- The goals hold, with the tests above; the Compose and Dockerfile rules are in place.
- Docs: the explanation page on what runs where, the settings reference (escape added,
  `MENDEL_TRUSTED_LAYERS` removed), and the release procedure for the registry.

## Left to the builder

- Diagnostic codes and their wording.
- Where in `comeni_core` the manifest model lives (beside `artifact.digest` suggested).
- Which folders count as "holding code" (suggested: every folder under `measurers/` with a
  `piece/` directory, matching `piece_code` in `mendel_compiler.registry_lint`).

## Open for the operator

- **Who creates the signing key** and adds it to the registry repo's secrets. Claude can
  write the workflow and a one-line `openssl` command; the secret should be added by a person
  with admin rights on `comeni-registry`.
