# SSH runner: a cluster or server reached over SSH (#618)

Status: decided with the operator (2026-12-07):

- **Read in place, copy only what the cluster cannot see.** Sequencing data is large, so files on
  a filesystem the cluster shares are never copied.
- **Schedulers**: `slurm` (default), `pbspro`, `lsf`, `sge`, and `local` (the remote host
  itself). All are Nextflow's own executors.

This follows the safety audit (#640): D2 (a reverse tunnel for events), D3 (a pinned host key and
a key that never touches disk), D5 (results home, copies cleaned) and D6 (no shell).

## Why it is not a `BatchRunner`

Nextflow has no SSH executor, so **the head process runs on the remote host**. From there it
submits each step to the cluster's scheduler, or runs it there. Three things therefore differ from
the batch runners:

- the head's events come back through a tunnel;
- the run's folder is mirrored to the remote host;
- the process Wiener spawns is an SSH session, not Nextflow.

`SshRunner` subclasses `Runner` directly. The base class gains two hooks; every existing runner
keeps their defaults:

- `wrap(argv, run, workdir) -> argv`: what to spawn in place of `argv`. By default, `argv`.
- `ingest_url(run, base) -> str`: where the head posts events. By default, `base`.

## Config (`SshConfig`)

| Field | Meaning |
|---|---|
| `host`, `port` (22), `user` | where to connect; each is pattern-checked |
| `host_key` | one `known_hosts` line for the host, **required**: `StrictHostKeyChecking=yes`, and no host is trusted on first use |
| `private_key` | sealed; loaded into a per-run `ssh-agent` from stdin, never written to disk |
| `remote_root` | an absolute path on the host; each run is `<remote_root>/runs/<run>/` |
| `scheduler` | `slurm`, `pbspro`, `lsf`, `sge` or `local` |
| `queue` | optional: the partition or queue (`process.queue`) |
| `data_on_cluster` | optional: where this machine's data folder is visible on the cluster, e.g. `/shared/lab` for a local `/mnt/lab` |

## Staging: read in place, copy the rest

- A file under the data folder, when `data_on_cluster` is set, is **read in place**: its path is
  rewritten from the local root to the remote one, and nothing is copied.
- Any other file is listed in the run's `ssh-inputs.json`, `rsync`ed (incremental and
  compressed) to `<run>/inputs/`, and referenced there. That covers a standard reference, or
  everything when no mapping is set.
- A sample's file is staged as a symlink in the run's folder that points at its **remote** path.
  `rsync -a` carries links as links, so the remote run reads the original.
- Paths in `params.json` and the samplesheet name remote paths. The local copies are only what is
  sent.

## The session (`wiener_api.runners.ssh_session`)

The launcher spawns `python -m wiener_api.runners.ssh_session <workdir>` under the run's
terminal, so Run → Console shows every stage:

1. Start an `ssh-agent` and add the key from the environment (`COMENI_SSH_KEY`), then drop the
   variable.
2. `rsync -a` the run's folder to `<remote_root>/runs/<run>/`, and the listed inputs to
   `inputs/`.
3. `ssh -tt -o ExitOnForwardFailure=yes -R <port>:<ingest host>:<ingest port>` runs Nextflow
   there. `<port>` is chosen per run; the head posts to `http://127.0.0.1:<port>/events/<run>/<secret>`.
4. `rsync` `results/` home into the run's local `results/`.
5. Stop the agent. A SIGTERM (Cancel) stops the remote head first: `-tt` gives it a hang-up.

`ssh-session.json` in the run's folder holds the host, port, user, remote folder and tunnel
port, which are not secret, and `known_hosts` holds the pinned line. The key exists only in the
agent's memory.

## Executor facts (`site_config`)

`process.executor = '<scheduler>'`, and `process.queue = '<queue>'` when set. No resource limits:
the scheduler decides. The weblog URL is the tunnel's.

## Cleaning and checking

- `clean(run)` runs `rm -rf <remote_root>/runs/<run>` over SSH, with its own short-lived agent.
- `check()` connects with the pinned key and checks that `remote_root` is writable, that
  `nextflow` is on the path and that the scheduler's submit command is (`sbatch`, `qsub` or
  `bsub`).

## Testing

- Pure: config patterns; staging (in-place rewrites, links to remote paths, the copy list, the
  samplesheet); `site_config`; `wrap`; the tunnel URL.
- The session against stand-in `ssh`, `ssh-agent`, `ssh-add` and `rsync` scripts on `PATH`.
  They record their arguments and stdin, so the order, the flags, a key that never reaches a file
  or an argument, and cancelling are all checked without an SSH server.
- A real cluster is the operator's walk, with a first-run checklist in the how-to.

## Remote prerequisites (how-to)

The remote host needs Nextflow, the `nf-weblog` plugin Comeni's runs use (installed ahead of
time where the login node has no internet), `rsync`, and the scheduler's commands. The user's
`~/.ssh/authorized_keys` must hold the public half of the key.
