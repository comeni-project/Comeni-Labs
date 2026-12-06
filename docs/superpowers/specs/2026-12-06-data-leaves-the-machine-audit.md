# Safety audit: when data and runs leave the machine (0.0.2)

Status: **decided** (operator, 2026-12-06; see [Decisions](#decisions)). Nothing here is built
yet. Milestone 0.0.2.
Covers #514 (standard references), #516 (cloud storage as a source), #519 (upload for a
remote runner) and #618 (remote runs: AWS, Azure, SSH). It also covers what each of them
changes in #525 (the console shell) and in invariant 15's second clause.

## Why these four together

Comeni is a local tool today, and its safety rests on that.

- **Every service binds to `127.0.0.1`** (`docker-compose.yml`), so nothing is reachable from
  another machine.
- **Data is read in place**, under read-only data roots, and never copied (invariant 15, §2).
- **nginx adds the Wiener token** to anything that reaches `:80`
  (`WIENER_PROXY_AUTHORIZATION`). That is safe only because `:80` is local.
- **The Wiener worker holds the host Docker socket** (`/var/run/docker.sock`), which is
  root-equivalent, and the Console's shell runs there (#525, limitation L-0001).
- **Nextflow's head process runs locally** and posts its events to a separate ingest app.
  Each run has a secret in its URL (`wiener_api/routes/ingest.py`), and that app is not public.
- **Secrets set from the menu are sealed with Fernet** under `COMENI_SETTINGS_KEY`
  (`mendel_api/services/settings_codec.py`).
- **Only `local` launches** (`routes/runs.py`: `executor: Literal["local"]`). The `k8s` and
  `awsbatch` profiles are emitted but never launched.

Each of the four issues breaks at least one of these assumptions. Designed one at a time, each
would bend the boundary in a slightly different way. This audit sets the boundary once, and each
issue's design then follows it.

## What changes, per issue

| Issue | What leaves or enters the machine | Assumption it breaks | Risk if done carelessly |
|---|---|---|---|
| #514 references | **In:** public genomes and annotations (≈1 GB) from Ensembl, GENCODE or UCSC | "Mendel makes no unprompted network calls" (adapters only) | A tampered or swapped file is used as a genome; a download that fails silently; disk fills |
| #516 cloud source | **In:** a lab's objects read from S3 or Azure Blob; **credentials** stored | "Data is under the data roots, read-only" | Credentials leaked or over-scoped; objects measured by reading more than the first 4 MB; a bucket listing logged |
| #519 upload | **Out:** sample files copied to a runner's storage | Invariant 15 §2, "never copied" | Data copied somewhere the person didn't choose; copies outliving the run; partial uploads |
| #618 remote runs | **Out:** the pipeline and its run parameters; **in:** events, results; **credentials** | Local-only Wiener; a local head process; local Docker | Wiener or ingest exposed to the internet; a cloud key with account-wide rights; results left in the cloud |

## The boundary, as decisions

Each decision gives a recommendation and the alternative.

### D1. Who leaves: only what a person chose, for one run

**Recommended:** data leaves the machine only for a run that a person launched on a runner that
person chose. It goes only to that runner's own storage, and it is listed on the run sheet before
the person launches. Nothing is synchronised in the background, and nothing goes to a place no
one named.

This replaces invariant 15 §2 ("read in place, never copied") with: **read in place; copied
only to a runner a person chose, for that run, and removed with the run's work directory unless
the person keeps it.** §1 (a pipeline holds shapes, not data) is unchanged. Remote runs depend
on §1: the pipeline ships without paths, and the runner binds its inputs.

*Alternative:* keep "never copied" and support only runners that already see the data (cloud
data read where it lives, or an SSH host with a shared filesystem). That is safer, but it rules
out the PI's most likely case: local FASTQ sent to AWS Batch.

### D2. The head process stays local wherever it can

**Recommended:** for AWS Batch and Azure Batch, **Nextflow's head runs here** and drives the
cloud executor. Events then reach the local ingest app exactly as they do today, so nothing in
Wiener becomes reachable from outside. Only the task containers run remotely, with the work
directory in the runner's bucket (`-w s3://…`, `az://…`).

For **SSH**, Nextflow has no SSH executor, so the head runs on the remote host. Events come back
through **an SSH reverse tunnel** (`ssh -R`) that Wiener opens for the length of the run. That
tunnel goes to the ingest app only, never to Wiener's API, and still uses the per-run secret.

*Alternative:* expose the ingest app publicly, with TLS, so that remote heads post directly.
That makes deployment simpler, but it puts the first Comeni port on the internet. It is not
worth it while the head can stay local.

### D3. Credentials: sealed, scoped, never sent onward

**Recommended:**
- Cloud and SSH credentials are set in Settings and sealed with the existing Fernet codec.
  They are opened only by the Wiener worker at launch and passed to Nextflow through its
  environment, never written to `nextflow.config`, the run directory or a log.
- Settings explains the **least-privilege policy** the key needs (one bucket and the Batch queue),
  with a copyable example, and a *Check* button tests exactly those rights.
- An SSH key is a key file the person chooses. Comeni keeps its sealed copy and a pinned host
  key, so an unknown host key refuses to connect.
- No credential ever reaches a model, the agent or Mendel. Running is Wiener's.

*Alternative:* read credentials from the host's own `~/.aws` and `~/.ssh`. That is familiar,
but it silently grants whatever the host user can do, and it mounts more of the host into the
worker.

### D4. Inbound files are verified before use (#514, #516)

**Recommended:**
- **References (#514):** downloaded only from URLs pinned in the registry, each with a `sha256`.
  A file that doesn't match is deleted, never used. The download is a worker job, with a
  progress bar and a disk-space check first. Files go to one machine-wide folder under a data
  root, read-only once complete. Catalogue: a `standard:` list on the vocabulary type, beside
  `test_data` (operator, 2026-12-06: no new registry kind). It is **off unless switched on** in
  Settings, so a machine with no network access behaves as it does today. A person may
  switch it on anywhere, including on an installation marked offline (decision 4).
- **Cloud source (#516):** objects are listed and their first 4 MB measured with the same limits
  as local files. Object keys are treated like paths: they never enter a pipeline, a goal or a
  log. Reading cloud data is a separate setting from running in the cloud. A lab may want one
  without the other.

### D5. Results and copies come home, then go

**Recommended:** a remote run's published results are copied back into the run's local
directory, so everything Comeni shows still comes from this machine. When the run is deleted,
or after the existing retention period, its remote work directory and any uploaded inputs are
deleted with it. The run sheet shows *Copies on the runner: 24 files, deleted after the run* and
offers *Keep them*.

*Alternative:* leave results in the bucket and link to them. That is cheaper for large outputs,
but Comeni then shows things it doesn't hold, and deletion becomes a promise about someone
else's storage.

### D6. The console shell on a remote run

**Recommended:** **no shell** for remote runs. The Console shows Nextflow's output and the run
verbs only. A shell on an SSH host, or in a Batch job, would be a remote root-equivalent behind
one token. #525 still covers the local shell.

### D7. What we claim

**Recommended:** the docs say what is copied, where it goes and when it is deleted, in those
words, and nothing more. No "secure", no "compliant", and no promises about the cloud
provider's handling (CLAUDE.md: do not promise cloud data handling that has not been decided).
A first remote run on a machine shows a one-time notice: *These files will be copied to
`s3://lab-bucket/comeni/…` for this run.*

## Order of work, if D1 to D7 are accepted

1. **#514 references** (inbound only, smallest): the vocabulary `standard:` field in the
   registry repository, a release, then a download job, a setting and the References panel.
2. **#618, AWS Batch first**: credentials (D3), a local head (D2), a work directory in S3,
   results home (D5), with no shell (D6). This needs **#519 staging** at the same time, so the
   two land together.
3. **#618 Azure Batch**: the same design, with another storage scheme.
4. **#618 SSH**: the reverse tunnel (D2), a pinned host key (D3), staging by `rsync` or a shared
   filesystem.
5. **#516 cloud source**: last, because it needs D3's credentials and adds a second kind of data
   root.

**Testing without cloud accounts** (#618 asks): every cloud call goes through one adapter.
CI runs it against **MinIO** (S3) and **Azurite** (Azure Blob) in containers, and SSH against an
`sshd` container. Batch itself is faked at the adapter boundary. A real AWS walk is a manual
step, recorded as walk evidence, never in CI.

## Decisions

The operator's answers, 2026-12-06:

1. **D1 is accepted.** Invariant 15 §2 becomes: *read in place; copied only to a runner a person
   chose, for that run, and removed with the run's work directory unless the person keeps it.*
   `docs/explanation/invariants.md` is rewritten when #519 lands, because until then the current
   text is still what the code does.
2. **AWS Batch goes first** (operator: "you can decide"). The PI asked for it first, and it can
   be tested in CI with MinIO and no account. Azure Batch and SSH follow, in that order.
3. **Results always come home** (operator: "probably not" to a size where that is unacceptable).
   There is no keep-in-the-bucket mode. If a real cohort shows otherwise, it is a later issue.
4. **Offline installations:** reference downloads stay **optional**. They are off by default
   everywhere, and a person may switch them on, including on an installation marked offline.

D2 to D7 stand as recommended.
