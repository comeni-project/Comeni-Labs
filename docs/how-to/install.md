---
title: Install and open the app
description: Bring up the alpha stack and open Comeni Labs in the browser.
---

# Install and open the app

## From a release (nothing to build)

One command, on Linux or macOS (Windows: inside WSL) with Docker Engine 24+ and Docker Compose
v2.24.4+:

```bash
curl -fsSL https://github.com/comeni-project/Comeni-Labs/releases/latest/download/install.sh | sh
```

To read the installer first: download it, read it, then run `sh install.sh`. Options go after
`sh -s --`, for example `… | sh -s -- --data /path/to/sequencing`. The installer downloads the
release's bundle, checks it against the release's `SHA256SUMS`, unpacks it into `~/comeni`, puts a
`comeni` command in `~/.local/bin` (adding that folder to the PATH with one marked line in the
shell's startup file when it is missing; `COMENI_NO_MODIFY_PATH=1` leaves the file alone), and
runs `comeni start`: that checks the machine, downloads the
images (about 0.5 GB the first time), starts everything, waits until it is ready and gives the
address to open. `comeni start` also takes `--references`, `--local-models` (a local model server; then
`comeni add-model qwen3:8b`) and `--model-jobs`; everything else is under Settings in the app, so
nothing is edited by hand. Afterwards `comeni start`, `stop`, `status`, `logs`, `backup`,
`restore`, `doctor`,
`cleanup` and `uninstall` are all a person needs; the bundle's README lists them. Without the
installer, download `comeni-<version>.tar.gz` from the release and run `./comeni start` inside it.

### With Docker only

For anyone who would rather type one `docker run` than run an install script:

```bash
mkdir -p ~/comeni && docker run --rm -it \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$HOME/comeni:$HOME/comeni" -e COMENI_HOME="$HOME/comeni" \
  ghcr.io/comeni-project/comeni-labs
```

The image (`ghcr.io/comeni-project/comeni-labs`, about 45 MB to download) holds the same bundle and
the Docker client. It puts the bundle in `~/comeni` exactly as the installer does, runs `comeni
start`, and leaves `~/comeni/comeni`, which runs the same line again: `~/comeni/comeni stop`,
`start`, `uninstall` and the rest. Any command or option goes after the image name. A folder of data
elsewhere is mounted into the launcher too, read-only, so it can check the folder exists: `… -v
/path/to/sequencing:/path/to/sequencing:ro ghcr.io/comeni-project/comeni-labs start --data
/path/to/sequencing`. The same goes for `backup --to` and for restoring a backup kept outside
`~/comeni`: mount that folder too. A newer release is a newer image: run the line with
`comeni-labs:latest` or a version. With rootless Docker, give its socket: `-v
"$XDG_RUNTIME_DIR/docker.sock:/var/run/docker.sock" -e
DOCKER_SOCKET="$XDG_RUNTIME_DIR/docker.sock"`.

Why the line has these parts: the Docker socket lets the launcher start Comeni's containers;
`~/comeni` is mounted at its own path because Docker reads mounted paths on the host; and
`mkdir -p ~/comeni` comes first because Docker would otherwise create the folder owned by root.
The launcher does everything as the folder's owner, never as root, and refuses a root-owned
folder on Linux (Docker Desktop shows mounted folders as root's, so it is allowed there).

### Either way

Comeni's files are in that one folder (`~/comeni`, or `COMENI_HOME` chosen the first time), its
generated settings, passwords and secrets key included; nothing needs editing by hand. Its
database is in a Docker volume beside the folder, and each install on a machine has its own.
`comeni backup` saves both in one file (`--with-results` adds results; `--to` writes it to
another disk), and `comeni restore FILE` brings an install back, here or on a new machine. An
upgrade is the next release's `comeni start`, which makes a full backup first. Comeni listens on this machine only unless
started with `--share`: it has no accounts yet, and its analyses run Docker on the machine. The
release runs the production configuration: registry code must be signed. It has **no forge**
unless you start it with `comeni start --maintainer` (or `sh -s -- --maintainer` after the install
line): that runs the image with git and switches the forge on, and the install remembers it;
`--no-maintainer` switches back. The forge's GitHub token and registry repository are set in
**Settings → Registry → Publishing**; the token is kept encrypted. Not supported: Podman, and
Windows outside WSL.

## From source (development)

You need Git, `uv`, Docker with Compose, and Node.js with npm. Clone with submodules,
install the Python environment, and start the local stack:

```bash
git clone --recurse-submodules https://github.com/comeni-project/Comeni-Labs
cd Comeni-Labs
uv sync
make dev
```

Open [http://localhost:5173](http://localhost:5173). That is the Vite development frontend, so
frontend changes appear without rebuilding the production bundle.

## Point it at your data

Comeni reads your files where they are, and only inside one folder you name. It does not copy
them into itself. Set that folder before you start the stack:

```bash
COMENI_DATA_ROOT=/path/to/your/data make dev
```

The folder is mounted read-only, at the same path, into the services that measure your files and
run pipelines. Unset, it is `.run/data` in the checkout. Data shows this folder's tree for you to
tick. A path outside it is refused with `MI0221`.

Standard references, such as human GRCh38 from Ensembl, are downloaded into a second folder,
`COMENI_REFERENCE_ROOT` (`.run/references` unless set), once for every analysis on the machine.
Only Mendel's worker writes it; the rest read it like the data folder. Downloads are off until you
switch on **Settings → Registry → Download standard references** (or set
`COMENI_REFERENCE_DOWNLOADS=true`). Off, Comeni makes no such request.

The tour's **Run the example** downloads a small public test dataset (about 9 MB, from
nf-core/test-datasets) into `comeni-example` inside that same folder, only when you press
*Download and run*; it does not need the switch above. While that folder exists you can tick it
like your own data. Delete the folder to remove it.

## Keep or forget your work between starts

By default the app keeps everything between one start and the next: your analyses, drafts,
runs and settings. To start empty each time instead, and have nothing kept when you stop, put
this line in `.env` before you start:

```bash
COMENI_MEMORY=forget
```

The work you kept before is not deleted. Remove the line, or set `COMENI_MEMORY=kept`, and it
comes back at the next start. Some things stay in both modes, because they are part of the
installation rather than your work: the tool registry, downloaded models, and the ChatGPT
sign-in. Your data folder is only ever read.

## Upgrade to a new version

Each start brings the databases up to the version you are starting, and many of those steps
cannot be undone. When a start would migrate a database that holds your work, `make dev` and
`make prod` stop the app and back up first; a start that migrates nothing leaves running
pipelines alone. To back up yourself, do it after pulling and before starting, which works from
any earlier version because the backup tool arrives with the pull and nothing migrates until the
app starts:

```bash
git pull
make backup          # writes .run/backups/<time>/, keeps the newest three
make dev
```

A backup holds your analyses, runs and the facts measured about your data, so keep the folder
private; `COMENI_BACKUP_DIR` puts it somewhere else. To go back to one, stop the app, empty the
two databases with the same access rules a new installation gets, restore, and only then return
to the version you backed up from:

```bash
make dev-down
docker compose up -d postgres
docker exec -i comeni-db psql -v ON_ERROR_STOP=1 -U comeni_admin -d postgres <<'SQL'
DROP DATABASE mendel;
DROP DATABASE wiener;
CREATE DATABASE mendel OWNER mendel;
CREATE DATABASE wiener OWNER wiener;
REVOKE ALL ON DATABASE mendel, wiener FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE mendel TO mendel;
GRANT CONNECT, TEMPORARY ON DATABASE wiener TO wiener;
\connect mendel
REVOKE ALL ON SCHEMA public FROM PUBLIC;
\connect wiener
REVOKE ALL ON SCHEMA public FROM PUBLIC;
SQL
make restore FROM=.run/backups/<time>
git checkout <the version you came from>
make dev
```

Restore refuses a database that still has tables, restores each in one transaction, and checks
every table against the backup. If you set `DB_CONTAINER_NAME` in `.env`, use that name for
`comeni-db` above.

## Check it worked

You should see the Comeni home screen. On a fresh checkout, it may show the first-run prompt
with a link to build by hand. Existing local state may show recent pipeline drafts and runs
instead.

If startup fails early, check these first:

| Symptom | Likely cause | Fix |
|---|---|---|
| `registry/ holds no registry data` | the submodule was not checked out | run `git submodule update --init` |
| Docker container name conflict | another checkout owns the local names | stop the other stack or set compose name overrides |
| Browser cannot reach `:5173` | Vite did not start | inspect `.run/vite.log` or run `make dev-logs` |

## What starts

The local alpha stack brings up the app, the Mendel API that builds pipeline drafts, the Wiener
services that launch and observe runs, Postgres, Redis, and the documentation server.
Telemetry services are optional and start with `make telemetry`. For day-to-day use,
the important addresses are:

| Address | Use |
|---|---|
| `http://localhost:5173/` | the app |
| `http://localhost:5173/build` | the pipeline builder |
| `http://localhost:5173/runs` | run history and live runs |

## Alpha expectations

Comeni Labs is Alpha, pre-MVP. The broad loop is the thing to learn now: build, review, run,
watch. Some exact screens will change, especially the way inputs and samplesheets are supplied
before launch.

This page is intentionally operational: it tells you how to run the local alpha today. It is
not a deployment guide for a shared lab service.

When you are done:

```bash
make dev-down
```

For the container-by-container development view, see
[Local development stack](development/local-stack.md).
