# Run on a cluster over SSH

Run a pipeline on a cluster you reach over SSH (Slurm, PBS Pro, LSF or Grid Engine), or on one
large server. Nextflow runs there, on the login node or the server, and submits each step to the
scheduler. Run on this machine shows the run's progress as usual, and the results come back here.

What happens to your data, in full:

- **Read in place where the cluster can see it.** Set a *shared folder*: a folder on this machine
  that the cluster also sees, such as a lab share mounted on both. Files under it are read by the
  cluster where they are, and nothing is copied. This is the usual case for sequencing data, which
  is too large to copy for each run.
- **Copied only where it cannot.** Any other file the run reads (a downloaded standard reference,
  or everything when no shared folder is set) is copied with `rsync` to the run's folder on the
  cluster, `<folder on the host>/runs/<run>/inputs/`. The run sheet lists how many files and how
  much data before you start.
- **Cloud data reaches the cluster as signed links** ([Use data in cloud storage](cloud-data.md)):
  Nextflow downloads each file into the run's work folder on the cluster. No cloud key is sent to
  the cluster, and nothing is copied from here for it.
- **Results come back here,** into the run's own folder, when the run ends.
- **Deleted with the run.** When the run's working files are cleared (Settings → Data
  retention: runs), or the run is deleted, Comeni deletes `runs/<run>/` on the cluster.
- **Your key never touches the disk.** The private key is stored sealed with `COMENI_SETTINGS_KEY`.
  For a run it goes into an `ssh-agent` for that run alone, by stdin, and the agent is stopped
  when the run ends. The host key is pinned: Comeni connects only to the host whose key you gave.
- **Progress comes home through the SSH connection.** Nextflow's events reach Comeni through a
  tunnel the run's connection opens to Comeni's event receiver alone. Nothing on this machine is
  opened to the network.

## Before you start

On the cluster or server, for your account:

1. **Nextflow**, the version this Comeni ships or newer, on the `PATH` of a non-interactive
   shell (`ssh host 'command -v nextflow'` prints it).
2. **The `nf-weblog` plugin** Comeni's runs report through (`nf-weblog@1.2.0`). If the login node
   has no internet, install it ahead of time (`nextflow plugin install nf-weblog@1.2.0`).
3. **`rsync` 3.2.3 or newer**, on both ends.
4. **The scheduler's commands** (`sbatch`, `qsub` or `bsub`), unless the steps run on the host
   itself.
5. **A key pair for Comeni.** Put the public half in `~/.ssh/authorized_keys` there. Use a key
   made for this, without a passphrase, so you can remove it without touching your own.
6. **A folder for runs**, on storage the compute nodes see (often scratch), for example
   `/scratch/you/comeni`.
7. **A container runtime** the compute nodes can use: Apptainer or Singularity on most clusters,
   Docker or Podman elsewhere.

Then get the host's key line from somewhere you trust (your cluster's documentation, or
`ssh-keyscan -t ed25519 login.hpc.example.org` from a network you trust) and check its fingerprint.

`COMENI_SETTINGS_KEY` must be set in `.env` for Wiener as well as Mendel. `make dev` passes it to
both.

## Add the runner

1. Open **Settings → Running → Places to run** and add one, with **Kind** *A cluster or
   server over SSH*.
2. Give it a **Name** (such as `lab-hpc`) and a **Label**.
3. Fill in the fields marked *SSH*: **Host**, **Port**, **User**, **Host key** (the whole
   `known_hosts` line), **Private key**, **Folder on the host**, and the **Scheduler**:
   Slurm, PBS Pro / OpenPBS, IBM LSF, Grid Engine, or *None* (the host runs the steps itself).
   Add a **Job queue** to name a partition or queue.
   Choose the **Container runtime** the cluster has; *Same as this machine* uses the one this
   installation runs (`WIENER_CONTAINER_PROFILE`, Docker by default), which a cluster rarely has.
4. If the cluster sees your data folder, set **Shared folder here** (such as `/mnt/lab`) and
   **Same folder on the cluster** (such as `/shared/lab`).

To check it before the first run, `POST /api/wiener/runners/<name>/check`. It connects with the
pinned key and checks that the folder is writable and that `nextflow`, `rsync` and the scheduler's
submit command are there.

## Run

On an analysis's **Run** page, open the menu on the run button (**Run on … ▾**) and choose the runner, then **Run on <label>**.
Run → Console shows each stage as it happens: preparing the folder, sending it, copying inputs,
Nextflow's own output from the cluster, and bringing the results home. It does not open a shell
(`MW0105`).

Cancel hangs up the connection, which stops Nextflow on the cluster, and Nextflow cancels the
jobs it submitted.

## Check a first run

- `<folder on the host>/runs/<run>/` appears on the cluster, and the scheduler lists the jobs;
- files under the shared folder are not in `runs/<run>/inputs/` (they were read in place);
- Run shows each step's progress (the tunnel works) and the results arrive here;
- after the run's working files are cleared, or the run is deleted, `runs/<run>/` is gone;
- nothing in the run's folder here contains the private key.

## Limits

- One shared folder per runner.
- A pipeline saved before 0.0.3 that reads cloud samples by file pattern is refused (`MW0106`):
  a pattern needs keys, which a cluster never gets. Rebuild it to read a sample sheet.
- If the connection drops, the run stops with it: Nextflow is cancelled on the cluster. Resuming
  a run is not offered yet.
- A pipeline saved before 0.0.6 has no `podman` or `apptainer` profile and is refused on a place
  set to either (`MW0115`); save it again.
- Podman is run with its defaults. On a host that enforces SELinux, its bind mounts may need
  relabelling, which Comeni does not add; that has not been tried.
