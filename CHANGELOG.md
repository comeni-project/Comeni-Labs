# Changelog

Notable changes are recorded here for users and package consumers: features, fixes,
breaking changes, deprecations and operational changes. Routine commits do not each need
an entry. Add relevant notes under Unreleased as work lands, then group them for release.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), with
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). Comeni releases as one product
version, tagged `v0.0.1`; each version keeps one `###` heading per package, and
[the release workflow](.github/workflows/release.yml) publishes the whole section as the notes.
See [the release procedure](docs/how-to/development/release.md) before tagging.

Registry data lives in [comeni-registry](https://github.com/comeni-project/comeni-registry),
mounted here as a submodule. Its changes and releases are recorded in that repository.

## [Unreleased]

## [0.1.8] - 2027-01-02

### frontend

- **Onboarding** ([spec](docs/superpowers/specs/2027-01-01-onboarding-design.md)): a setup card on
  Home and Welcome whose lines tick from what is true on the install (data folder, a model, a
  worker to start runs, the newest registry, a tour, an analysis of your own), each with a Show me
  guide. Hide it, or bring it back in Settings › This install.
- **Guides are coach marks**: dark, pointing at their target, above windows. **Tours** walk a stop
  at a time, with their place in the address: *How Comeni works* on the example analysis, and
  *The forge* on a maintainer install.
- **Run the example** at the tour's stop 7: downloads a small public test dataset, ticks it, adds
  its genome and annotation, and runs it here.

### mendel-api

- `GET /onboarding` answers each fact the setup card reads; `POST /onboarding/example` opens the
  example analysis once; `GET`/`POST /onboarding/example/data` read and download the example's
  test data (pinned by size and checksum) into `<references>/comeni-example`, by the worker.
- The forge's GitHub token and registry repository are set in **Settings → Registry →
  Publishing**: the token kept encrypted with the install's settings key, the worker's
  `COMENI_FORGE_GITHUB_TOKEN` and `MENDEL_REGISTRY_REPO` still winning; its Check asks GitHub
  whether the token can write to the repository. The read-only *GitHub token* row is gone.
- The Data folders report and the data-files check leave out the references folder.

### comeni-core

- Settings `system.setup_card`, `system.tours_finished`, `system.example_analysis`,
  `system.data_folders` (reported), and the Publishing section (`publishing.github_token`,
  `publishing.repository`).

### Deployment

- `comeni start --maintainer` runs the new `comeni-forge` image (the runtime with git) with the
  forge on, and remembers it; `--no-maintainer` switches back. The release builds and signs
  `ghcr.io/comeni-project/comeni-forge` beside the others.

## [0.1.7] - 2027-01-01

### wiener-api

- **Places answer at once.** The place list is read from the database alone: whether a worker is
  here moves to its own route, `GET /api/wiener/workers`, which Home asks only while runs wait,
  and a place's cloud client is built when it is first used, not each time the places are listed.
- **A check table per kind.** Cloud data sources' checks have their own table. A place's check
  is held to its place by key, where before it shared a column with `source:<name>`.
- **A run graph names each step's tool** (`contract_id` on `/runs/{id}/graph` nodes), so Home
  says *samtools faidx* where it said *SAMTOOLS_FAIDX*.

### mendel-agent

- **An AI choice names the model call that made it.** A fact the builder sets and an item the
  forge agent proposes keep the id of the model call that asked for them.

### frontend

- **The run page says this computer**, as Settings and Home do, and never a place's raw name.
- **New analysis** sits in the header of Home's list, and as a + beside the analysis switcher.
  Both open one window with the three ways to start: describe it, start from a folder, or open a
  pipeline file.
- **Home draws a kept pipeline again**, and *Just pipeline.yml* saves the file, not the JSON
  around it.
- **Drop a folder or files to start.** In the New analysis window, *Start from your data* takes a
  dropped folder or files and finds them in the data folders by name and size, so nothing is
  uploaded; *Open a pipeline file* takes one dropped `.yml`. Each says plainly what it was handed
  when it cannot use it, and a drag over the window shows where to let go.
- **Model providers show their own logos** on their cards in Settings, from LobeHub's MIT-licensed
  icon set; a server the lab runs keeps its letters.
- **Download opens where it fits**, upward near the foot of the screen, and says in one sentence
  why samples or references cannot be included yet.
- **Home's rows read as two lines**, and a queued run opens plainly instead of offering to watch.
- **The usability redesign** (audit of 2027-01-01, [spec](docs/superpowers/specs/2027-01-01-usability-redesign-design.md)):
  - **The forge off means no forge on screen**: no *Forge this*, no re-forge, no Releases tab;
    `/forge` leads to the Registry. Each tool names its source, and the two *fastqc* rows are told apart.
  - **A run tells the truth**: one headline from its steps, the pipeline at full width with each
    step's figures on hover, and *What it used* on one time axis (a bar per step and sample, cores
    and memory against this computer, a card for any moment). Steps picks on the canvas, with a
    trace-style table; Outputs says which absence it is; the console's shell opens when asked, and
    its two page errors are gone. The Run entry and Home open the live run; Cancel is a button and
    Delete waits in the run's menu. A run with no record of its data names the samples its steps ran.
  - **New run lists its problems once**, each with its fix; checks with nothing to check wait.
  - **Data**: a tick box on folders that hold folders, the data folder's path, a drop area that
    ticks a dropped folder where it lies, and data types as a search.
  - **Without a model, AI controls rest** and lead to Settings with a **guide** ringing where to add
    one. Guides are one registry and one layer, for more later.
  - **Versions**, a Registry page for everyone: the version new pipelines use and each release's notes.
  - **Home** counts running and queued apart, says *Next to start* and *3 ahead*, and shows the
    queue and the progress on hover; on a phone the places stack and the model notice wraps.
  - **Ctrl K finds tools and data types** as well as analyses and runs.
  - Build counts the samples chosen in Data, and says a described count as described.

### mendel-api

- **`POST /api/data/locate`** finds dropped folders or files under the data roots by name and
  size, for the drop-to-start window.
- **The Registry refreshes on use, not on a clock.** Starting Comeni and opening the Registry
  look for a newer registry release and sync a module catalogue more than a day old. The 3 am
  sync and the hourly release check are gone.
- **`GET /registry/versions`**, for everyone: each published registry release with its date,
  notes, signature once checked and a compare link, read from what the last release check kept
  (never GitHub on a page load).

## [0.1.6] - 2026-12-31

Every link between records has a key the database holds, and each fact has one source.

### Release

- **A backup never fails on a registry release still downloading** (#708). It archived the
  registry folder whole while a new release arrived in it, and tar stopped.

### wiener-api

- **A run says what sent it**: an analysis (with its id), the Forge, a registry test (with its
  fingerprint) or a hand upload, held by check constraints. An analysis's runs, a test's runs and
  each analysis's latest run are asked of the server by that key, all of them; nothing is joined
  by a pipeline digest any more. Uploads from before this with no analysis become hand uploads.
- **Places to run are rows.** A place's name is fixed once made and its label is the rename;
  removing one keeps its row, so its runs keep their place and label, and it is never offered
  again. Every run is held to its place by a foreign key; sending a run holds its place, so a
  removal racing it waits and then refuses while the place has runs waiting or going.

### mendel-api

- **Dead and copied columns are gone**: the decision revisions' turn and proposal ids (never
  written), a proposal's copied pull request number and its JSON list of dependencies (now rows
  held to the proposals they name), and the kept drawing fingerprint. Model calls are held by key
  where they are named. A draft with no build reads as changed and is no longer kept.
- **A dependency on a proposal that does not exist** is refused as itself (MF0544), not as a race.

### comeni-core

- **A model connection a task uses cannot be removed**; the refusal names the tasks.

### frontend

- **One key everywhere**: the run page, Home, the registry's tests and `/runs/:id` ask Wiener by
  the key a run carries. A saved place's name is read-only; runs on a removed place keep its label.

## [0.1.5] - 2026-12-31

### Brand

- **Comeni Labs has its own wordmark**: *co* drawn with a lens for the *o*, in the Graphite and
  Paper palettes. The start page asks the question over a quiet drawing of a pipeline.

### wiener-api

- **The run table is the queue.** A worker claims the oldest queued run on a place with room,
  with `SKIP LOCKED`, and owns it from the claim. Submitting a run no longer touches Redis, so a
  run can no longer be left waiting by a refused or lost job. A launch whose worker is gone is
  ended once the lost-after time passes, and a place with runs waiting or going cannot be removed.
- **Runs at once, per place.** A place can say how many runs it takes at a time, and this computer
  has a setting for it. Unset means no limit.
- **The runner list says whether a worker is there** to start queued runs.

### frontend

- **Home is redesigned**: one strip of places with live cards, one row per analysis with a bar of
  its steps, a menu on every row (open, build, run, rename, pin, download, delete), and an
  overview or the selected analysis's pipeline beside the list.
- **Settings is redesigned**: pages for models, running, data, building, appearance, the registry
  and this install, each setting in one plain sentence with what changing it does, controls
  chosen per setting, a search, and places to run added only when asked for.
- **The Comeni Labs logo heads the rail**, and the lens alone when it is collapsed.

### mendel-api

- **This computer is read live**: the cores busy now, the memory fitted and the disk's size.
- **An analysis holding a newer kind of decision can be deleted.** Deletion kept its own list of
  decision tables and missed the five the one builder added (a tool kept whole, a source chosen,
  a role switched off, a tool excluded, an optional input set), so deleting such an analysis
  failed. It now reads the decision registry.

## [0.1.4] - 2026-12-30

### Release

- **The run side works in a release install.** The web proxy presented no token to Wiener, so
  runs, their pages and Settings, Running answered 401 and the browser asked for a token only
  `settings.env` held. While Comeni listens on this machine only, the proxy now presents it
  itself; shared (`--share`), each browser is asked once and `comeni token` shows the token. The
  release smoke test asks Wiener through the proxy as the browser does.

## [0.1.3] - 2026-12-30

### Release

- **Install with Docker only.** `ghcr.io/comeni-project/comeni-labs` is a small launcher image
  (the Docker client and the bundle): one `docker run` installs and starts Comeni exactly as
  `install.sh` does, and leaves `~/comeni/comeni` to run it again (`stop`, `start`, `uninstall`…).
  It works as the folder's owner, never as root. Built, signed and smoke-tested with the other two
  images.
- **Saved model keys work in a release install.** The key they are sealed with is generated at
  install, like the passwords; before, the app asked for a `.env` edit.
- **A backup brings an install back.** `comeni backup` saves one archive: each database
  (`pg_dump`, with a manifest of digests and migrations), `settings.env`, kept pipelines, the
  pipelines runs used, approved rules, registries and the ChatGPT sign-in; `--with-results` adds
  results and `--to` writes elsewhere. `comeni restore FILE` brings it back, here or on another
  machine, after backing up what it replaces. A failed backup says so and keeps the last good one;
  backups are private; the ones taken before an upgrade or restore are kept apart from yours. The
  release smoke test backs up and restores on a real database.
- **Installs never share a database.** Each install has its own Compose project; existing installs
  keep `comeni`. A second folder used to take over, and could delete, the first one's database.
- **`uninstall --delete-data` deletes only what Comeni made.** Your `data/` and `references/`
  stay, and anything else in the folder stops it.
- **A moved folder is followed**, rather than the next start using the old path; `stop` stops
  instead of removing the containers (which left the database for `docker volume prune`) and takes
  no options; a database from another PostgreSQL major version is refused with the way through.
- The release uses the registry its image carries; the named volume that held the first release's
  copy forever is gone.
- **`comeni` runs on macOS.** An apostrophe inside `${…:-…}` stopped macOS's bash 3.2 from
  parsing the script at all (0.1.1 and 0.1.2 too); a test parses every release script that way.
- **Restore leaves what a backup does not hold alone** (results it did not save, local models),
  keeps this install's project and this machine's user, takes `--data` and `--references`, and
  says how to restore a broken install (`--replace`). `uninstall` backs up first and says the
  database is exposed to `docker volume prune`; a backup leaves a stopped install stopped.
- **Nothing is edited by hand.** `start --references`, `--local-models` (with `comeni add-model`)
  and `--model-jobs`; model-calling services reach a model server on the machine on Linux too;
  through the launcher, folders it cannot see are refused with the `-v` to add, the release
  folder is refreshed when its image changes, the command follows a moved folder, and rootless
  Docker works; the command on the PATH follows a moved folder too.

### wiener-api, comeni-core and frontend

- **When a run is called lost is a Settings choice** (30 minutes to 24 hours, read at each check).
  It was a fixed half hour no release could change.
- The app no longer tells anyone to edit `.env`: locked values say they were fixed at setup, the
  forge says it needs a source install, and the no-model diagnostic points to Settings, Models.

## [0.1.2] - 2026-12-30

### Release

- **`comeni uninstall --delete-data` removes everything.** It stopped at `Permission denied` on
  the registry layers, which Comeni keeps read-only; it unlocks them first now. `uninstall` prints
  a line or two instead of Compose's output, like `start` and `stop`.
- When Comeni is ready it also says how to stop it, start it again and remove it.
- The installer's first line says "Verified the download" (it matched the release's checksum).

## [0.1.1] - 2026-12-30

### Release

- **A calm install.** The installer and `comeni start` print one line per step (a spinner and a
  clock in a terminal, a tick when done) instead of Compose's progress, which goes to a log in
  `~/comeni/logs`. The images are downloaded only when they are missing, so a start needs no
  internet. A failure says what went wrong, which parts are not up, the fix, and where the log is.

## [0.1.0] - 2026-12-29

**Install from a release, with nothing to build:**
`curl -fsSL https://github.com/comeni-project/Comeni-Labs/releases/latest/download/install.sh | sh`.
Each release publishes two signed images for `linux/amd64` and `linux/arm64`
(`ghcr.io/comeni-project/comeni` for every Python service, `comeni-web` for the browser app), an
install bundle and the installer; then `comeni start`, `stop`, `backup`, `doctor` and the rest.

### Release

- Images built per architecture on native runners, with provenance and an SBOM, signed keylessly
  with cosign; published only after the bundle installs and comes up healthy on exactly those
  images. The Release carries the wheels, the bundle and `SHA256SUMS`.
- The bundle (`compose.yml`, `settings.example`, the `comeni` script, `README.md`) is generated
  from the Compose files by `tools/release_bundle.py`. `./comeni start | stop | status | logs`:
  every file Comeni keeps, its generated settings and passwords included, is in one folder
  (`~/comeni` by default, remembered), so an upgrade is the new release's `./comeni start`, which
  backs the database up first; an older release is refused on a newer database. It checks the
  machine (Docker, Compose, memory, disk, architecture, Windows) and explains each problem it
  finds; `--data` points it at a lab's data; it listens on this machine only unless `--share`;
  `backup`, `doctor` (a report without passwords), `cleanup` and `uninstall` (keeps the data
  unless DELETE is typed). Logs are rotated; rootless Docker's socket is found.
- `install.sh`, attached to each release: downloads the bundle, checks it against `SHA256SUMS`,
  unpacks it into `~/comeni/releases`, puts `comeni` in `~/.local/bin`, adds that folder to the
  PATH in the shell's startup file when missing (one marked line, never twice; opt out with
  `COMENI_NO_MODIFY_PATH=1`; `uninstall --delete-data` takes it out again) and starts it. One function called
  on its last line, so a download cut short runs nothing.
- The Python image runs under any user id (Nextflow's cache is no longer owned by a build-time
  uid; `RUNTIME_UID`/`RUNTIME_GID` are gone), and both images carry OCI labels.
- **The image is about a third smaller** (1.94 GB → 1.21 GB unpacked; about 0.3 GB to download,
  layers compressed with zstd): a Java runtime with only the modules Nextflow uses, the Docker
  client instead of the whole engine, no docs tooling, no manual pages, and no git. The release
  image is the Dockerfile's `runtime` target; the development Compose builds `forge`, which adds
  git.
- **A release install has no forge.** The forge fetches modules and commits to registries with
  git; switched on without git it stays off and the log says it needs a source install. Saying
  where a registry layer came from records nothing without git instead of stopping a build.

### comeni-core

- **A rule that cannot settle a setting leaves it open.** When a rule's rows tie, or none can apply
  because a fact is unknown, the setting is an open question on any route ("Needs you"), with the
  rule's values as its choices, instead of quietly falling to the tool's default; like any open
  setting it locks Run until it is answered. A tie in how a step is wired is an open question too
  (`wiring`); the drafts tally and the canvas do not count it yet.

### mendel-api and frontend

- **Run stays locked while anything needs you**, not only open settings: a tool nobody chose, a
  tie in how a step is wired, or a fact nobody knows (strandedness, say) now locks it too, since
  running anyway would turn each into a guess. The canvas frame carries the count of open
  questions and the header reads it; the chip says "questions need you".

### mendel-resolver

- Setting decisions record `tied` and `unknown`. A rule that cannot apply asks, naming the facts,
  after the run-time lookup and before the contract's default; a build with no model writes the
  contract's default (or leaves it to the tool) rather than a value nobody chose, and an answer
  outside the rule's values is kept, since a rule's rows are suggestions, not the setting's domain.

### mendel-compiler

- **`mendel questions <pipeline.yml> [--json]`** says what a built pipeline left open: exit 0 when
  nothing is, 3 when something is (MD0234), 2 for anything that is not a fresh built pipeline.

## [0.0.7] - 2026-12-28

**A run's steps stop with it.** When the run service restarts, the runs it was running are ended
and their steps' containers stopped, rather than reading *running* with their steps still using
the machine. Resume repeats the command a run was launched with.

### wiener-api

- **A run's steps stop with it.** When the run service restarts, it ends the runs it was running,
  whose head process died with it, and stops their steps' containers (MW0116); a cancel whose
  worker is gone asks another to stop them. Only this worker's runs are ended at start: with two
  workers, one no longer ends the other's starting runs.
- **Resume repeats the command the run was launched with**, so a place's runtime changed since
  does not change the resumed run's.
- An upload's `pipeline.yml` is parsed once; one that does not parse says on which line.

### Deployment

- Before a pre-upgrade backup, every service but the database is stopped, read from Compose.

## [0.0.6] - 2026-12-28

**Back up before you start it.** This release migrates the databases, and some of those steps
cannot be undone. `make dev` and `make prod` stop the app and back up first when a migration is
pending; to be sure, run `make backup` after pulling and before starting (Upgrade, in the install
guide).

**Cancel works on a started run**, and an AI turn that fails stays failed. On a cluster, choose the
place's **Container runtime** (most clusters have Apptainer or Singularity): it ran with Docker
before, whatever the cluster had. Pipelines saved with 0.0.5 or earlier are refused on a Podman or
Apptainer place until they are saved again.

### comeni-core

- **Container runtimes are a closed list** (`comeni_core.runtime`): docker, podman, singularity
  and apptainer.
- New codes: MW0114 (an upload's `pipeline.yml` cannot be read) and MW0115 (a pipeline with no
  profile for the place's container runtime).
- **Saved pipelines from earlier releases open.** A `pipeline.yml` written by Comeni 0.0.1 to 0.0.3
  (version 10) was refused with "rebuild it"; it is now upgraded as it is read, one step per schema
  version (`comeni_core.artifact.upgrade`). Nothing emitted changes. Versions older than any
  release, and files from a newer Mendel, are still refused (MD0207).
- **A decision says who answered it, once** (`answer`, `source`, `by_person`). A pipeline holding
  a fact decision crashed `mendel emit`, `publish` and `upgrade`; and a value the AI chose is now
  replayed as the AI's, as the report already said, not as the resolver's.
- **A misspelled setting is named.** `WIENER_API_TOKN=x` left the token empty with nothing said;
  a `WIENER_` or `MENDEL_` variable close to a setting and not one is now logged with the setting
  it is close to (`comeni_core.env_names`).
- **New codes:** MI0237 (an agent's turn reached its time limit) and MW0003 (an event whose fields
  are not what Nextflow sends).

### mendel-agent

- **An AI turn ends when it says it did.** The AI jobs are tried once, so a restart no longer runs a
  turn again from the person's words on top of its first changes. A turn stops itself a minute
  before the AI job's limit (MI0237) instead of running on in its thread, and a finished turn's
  state is never written over. A turn is not failed because Redis could not say whether it ran.

### mendel-api

- **Undo keeps a wanted output's order.** Taking back an AI change to a want cleared its order.
- A non-integer `COMENI_AI_MAX_CONCURRENT_JOBS` names the variable at start.
- Removed `tools/migrate_authoring_decisions.py`, the read-only inventory for the October decision
  cutover; every release is past it.

### mendel-compiler

- **Every pipeline declares a profile for each container runtime**, `podman` and `apptainer`
  added beside `docker` and `singularity`. This changes `nextflow.config`, and so the recorded
  digests, of pipelines built from now on.

### wiener-api

- **Each place to run says which container runtime it has.** A cluster over SSH has a
  **Container runtime** choice (Apptainer or Singularity on most clusters); it ran with
  `-profile docker` before, whatever it had. AWS and Azure Batch run Docker. This machine uses
  `WIENER_CONTAINER_PROFILE`, which now refuses a value that is not a runtime. A pipeline with no
  profile for the place's runtime is refused when it is sent (MW0115). **Upgrading:** pipelines
  saved before this release have no `podman` or `apptainer` profile, so they are refused on such a
  place until saved again; saving again changes `nextflow.config`, so the saved pipeline's
  checksum changes too.
- **An upload whose `pipeline.yml` cannot be read is refused** (MW0114) instead of running with
  an empty run sheet and no check that its files are the saved ones. Files from earlier
  releases are upgraded first.
- **Cancel works on a started run.** The API refused every started run, because the run's process
  lives in the worker's container. Each worker now serves a queue of its own and says every minute
  that it is present; a cancel goes to the worker that started the run, and a run whose worker is
  gone is recorded cancelled. This also works with several workers.
- **A refused Nextflow event is answered** with 422 and its code, and logged with its run, instead
  of an unhandled server error.
- A run whose Nextflow exited 0 without reporting how it ended says so (MW0112), rather than
  "stopped before it finished (exit 0)".

### Deployment

- **Back up before upgrading.** `make backup` and `make restore FROM=<dir>`; `make dev` and
  `make prod` back up first when the database is running, keeping the newest three in
  `.run/backups` (or `COMENI_BACKUP_DIR`). See Upgrade in the install guide.
- `make fixtures` rewrites the golden files a registry release moves.
- The Nextflow behaviour tests run on every pull request and release: CI installs Nextflow before
  `make check`, and `COMENI_REQUIRE_NEXTFLOW=1` turns a skip for want of it into a failure.

### Registry

- **Registry v0.9.3**: each type declares its file endings, so a `.gff3` annotation and index files
  are offered as references.


## [0.0.5] - 2026-12-26

**Runs to repeat.** Until this release the app saved and ran its drawing of a pipeline, not the
pipeline it had built. Repeat a run made in the app with 0.0.4 or earlier if a person or the AI had
set a value, if its samples differ in read length, or if a question about the pipeline was open. Also
repeat a run on AWS, Azure or a cluster where two samples had files of the same name.

**Paired-end counts were doubled.** featureCounts counted each read of a pair on its own, so every
count from paired reads was about twice the number of fragments. Registry v0.9.2, which this release
uses, counts one per read pair. Repeat any counting run on paired reads; single-end counts are
unchanged.

### comeni-core

- **One identity for each thing**: a digest over every field, saying what it is of. Data files,
  samples, datasets, builds and what runs each have one class, and a field left out of its identity
  says why.
- **One plan for where files go** (`comeni_core.data.placement`), used by every runner and the
  download. A place belongs to one file.
- **A saved `pipeline.yml` names what runs** (`emitted.runs`): the workflow, its config and all the
  tool code.
- **One rule says which value is a file** (`placement.file_at`): a `file:///…` value is placed as
  the path it names, and `~`, `gs://` or a path that climbs out is refused before the run starts
  (`MW0113`). Run parameters, the run outputs' layout and a type's file endings each have one
  typed owner (`data.params`, `artifact.outputs`, `TypeDeclaration.extensions`).
- **A rule or contract condition is read once, when it loads** (`logic.condition.When`), and
  every reader asks it. A condition the validator accepted no longer crashes a build, and one
  written two ways is refused with the file and decision named: both `not` and `in` (`MD0305`), or
  a comparison with something that is not a number, such as `< beta` (`MD0350`). A contract's
  `select` keeps its grammar: a presence test or one value.
- Each kind of measured fact (whole number, number, yes/no, list of values, key, sample) is one
  class, and a value is checked and worded one way wherever it is read.

### mendel-api

- **A draft is never made or changed from a drawing.** `POST /api/pipeline/drafts` takes a name,
  `PUT /api/pipeline/drafts/{id}` renames, and a draft's pipeline is only ever what the engine built
  from its decisions. The `/api/pipeline/draw` and `/api/pipeline/compare` routes are gone. A pipeline
  someone already has is opened as its file.
- **What was built is what is saved, downloaded and run.** Values a person or the AI set, the rule
  sending each sample to one tool, and open questions are no longer lost when a pipeline is saved.
- **Samples are known by their files.** Labels, columns and left-out samples stay with them when
  folders change or a repeated name is renumbered.
- **A file that changed after it was read is not sent**, and is named.
- Each sample that measures otherwise than a person said is listed, even when the samples also differ
  from each other.
- A linked file is read under its own name, not its target's.
- A scan that fails keeps what was last read, and says when that was.
- A choice that has no effect on the pipeline is named, with why (`MD0349`).
- In a download, each sample's files are in a folder of its own.

- On the canvas, a measured fact that decides several settings of one step is one line with one
  label naming them all; two labels used to be drawn on one spot.
- **A `.gff3` annotation is offered as a reference** once the registry declares each type's
  endings (registry v0.9.3); until then the old matching stays. A step card lists each value
  once, where the totals count it: the server says how each value stands.
- **The forge counts a crashed or killed inspection as unreadable**, never as a file it read.

### mendel-compiler

- **The workflow refuses a sample name that is not safe in a script.** A name such as `S1$(id -u)`
  ran as a command. Comeni now gives tools a safe key; a name that is already safe is unchanged.
- Opening a file names every difference that would change the run.
- A module call is built as a structure, not re-split from its text, so a bracket inside a string
  no longer moves an argument. One function writes a pipeline's files.

### mendel-resolver

- **One coverage check for a rule table, over one fact or several.** Tables that passed before
  and left a gap are now refused (`MD0311`), naming the uncovered value: `> 70` with `< 70` (no row
  at 70), a yes/no table naming only one answer, an equality table over a number, and a table
  naming every value of a fact an overlay may extend (it needs a catch-all row).
- Whether an output fills an input is one rule (`fills`), asked everywhere it was written out.

### wiener-api

- **Samples no longer read each other's files** on AWS, Azure and clusters when the files share a
  name.
- **Altered files are refused** when a pipeline arrives and again before it runs (`MW0109`).
- **A run that cannot start ends with its reason** (`MW0110` to `MW0112`). A failed upload used to leave
  it *queued* and start it again later; a run whose Nextflow died first read *launching* for good.
- **Results that did not all come home from a cluster are reported**, and can be copied again. What
  such a run measured is now recorded.
- A run keeps what it read: each sample, file and stamp, and where it was placed.
- A run can be cancelled while its files are being sent, and sending them no longer has a time limit.
- Runs are matched to a pipeline by what runs, so reviewing a choice no longer makes an earlier run
  look like another version's.
- **Submit, the copies preview and launch check a run the same way** (`services.admission`); the
  preview says what would be refused and counts what staging really sends.
- **A lost run reads lost** in its report and telemetry, as on the board, and its outcome is
  exported once, when it truly ends. A launching run is recorded the same way.
- **Demo runs are replayed through Wiener's own fold** instead of written in SQL.

### comeni-ai

- A ChatGPT model is always called at temperature 1, which its reasoning models need; the settings
  page no longer adds it. Claude reached through another provider's ids is marked for the prompt
  cache on every path.

### mendel-agent

- **The chat says what each tool did, from the tool.** A run of reads is never summed up as changes,
  and five tools that had no words now say what they did.

### frontend

- **Run phases, places to run, cloud data kinds, model providers and output kinds come from the
  servers.** A queued run is drawn the same colour everywhere, a starting run reads *Starting*, and
  the command palette shows a run's words, not its id.
- **Outputs in a folder are filed by what they are.** A sample's BAM under `sample1/` is an
  alignment, not an index.
- Every model call in the call panel says what it was for; an agent's calls read *working on your
  pipeline*, not *agent*.
- The Step tab and the step cards read what a tool's input rules mean from the server.

### comeni-report

- The Markdown report names the saved pipeline file, which it used to drop.

### Upgrading

- Databases are migrated when the app starts, and cannot be moved back to 0.0.4. Back them up first.
- `make ai-up` names the local model from `COMENI_AI_MODEL`, when it is an Ollama one; an `AI_MODEL`
  line in `.env` is no longer read (pass `AI_MODEL=` on the command line instead). `make ai-pull`
  still takes `MODEL=`, and suggests the app's model.
- Every pipeline saved with 0.0.4 reads *changed since saved* until it is saved or downloaded again:
  its saved file is written anew from its build.
- Runs made with 0.0.4 are listed under their analysis, but are no longer matched to a pipeline
  version, since that match now uses what runs.
- Pull requests now run `make check` itself, so documentation and architecture checks that only ran
  at release run on every pull request.

## [0.0.4] - 2026-12-19

### comeni-ai

- **An agent core** (`comeni_ai.agent`): a closed set of typed events (what was said, text,
  tool calls and results, cards, compaction, usage, the turn's end), tools that carry what their
  result does to the turn, history rebuilt from the record, and `ComeniLoop`. Replies stream
  through LiteLLM, falling back to one whole call. *Ask first* holds a reply's changes for the
  person; reads run at once.

### mendel-agent

- **A new package for Mendel's agents** (#660): the engine's tools, the builder and the forge's
  agent, their conversations and the MCP server moved out of `mendel_api.agent`. `comeni-ai`
  carries calls out to a model; `mendel-agent` holds what a model may do back in the engine.
  It depends on `mendel-api`, which never imports it.
- **Entry points moved** (breaking for anyone running the processes by hand):
  `mendel_agent.main:app`, `arq mendel_agent.worker.WorkerSettings` and
  `arq mendel_agent.ai_worker.AIWorkerSettings`. Compose and the image use them. URLs, operations
  and stored data are unchanged.

### comeni-report

- **The pipeline report** (new, pure): one page per pipeline for a reader who is not in
  informatics — heads-ups, the data, a diagram of the steps, every choice grouped by who made
  it, tools and versions, a methods paragraph, references and the saved pipeline attached. HTML
  that prints to PDF, or Markdown. It replaces the decisions page (#619) and keeps its
  guarantees.

### comeni-core

- **A streaming zip** (`comeni_core.zipstream`): an archive written as it is sent, the same bytes for
  the same files, with a `SHA256SUMS`. A file that changes on the way breaks the download.

- **`pipeline.yml` is version 11**: a descriptive `about` block records each tool as the
  registry describes it, the registry release and its signature, and the goal and data in
  words, so the file alone explains itself. Nothing emitted changes. Files at version 10 are
  refused: build them again.

- **The registry layer manifest** (`comeni_core.registry_manifest`, #661): the layer's digest and
  one per piece of code, as the canonical bytes a registry release signs; `mendel manifest
  --registry <layer> --tag <tag> --commit <sha>` writes it.

### mendel-api

- **Choose what a download holds**: `GET /api/pipeline/drafts/{id}/download?include=…`, and its
  choices at `POST …/download/options`. Each choice is one `DownloadOption` class. Samples and
  references can travel with the pipeline, named by relative path. The zip a run is sent is unchanged.

- **`/pipeline/drafts/{id}/report`** (`pipelineReport`, `?format=md`) serves the kept
  pipeline's report, and the bundle carries it as `report.html`. `/drafts/{id}/decisions` and
  `decisions.html` are gone. A kept pipeline records `about`, with the release followed and its
  signature.

- **The builder runs on the agent core**, prompt `builder.agent.v8`: the answer is plain text,
  so it streams, and the `reply` tool is gone. A conversation is recorded as `agent_event` rows,
  followed live over server-sent events (`/events/stream`), and can be stopped, withdrawn,
  retried, compacted (`/compact`, or on its own at 75% of the model's window), and switched to
  *Ask first*. A turn that changed the pipeline ends with what it changed, each change revocable.
- **A conversation is its own record** (`agent_conversation`, owning `agent_turn`, which was
  `pipeline_authoring_turn`, and `agent_event`), run by one service for every agent kind
  (`agent/conversation.py`, `agent/kinds.py`). The builder's draft is its first subject; the
  forge is next. One AI job, `run_agent_turn`, replaces `run_builder_turn`. Existing
  conversations keep their session's id. The migrations refuse to downgrade: restore a backup.
- A tool result whose view can carry sample names is recorded without its view; the live turn
  still sees it whole.
- `mendel-api` reaches the agent only through `mendel_api.agent_hook`; the app and the worker
  refuse to start if no agent was composed in (`mendel_api.main.create_app` now takes the
  agent's routers, mounts and lifespans from its caller).
- **Registry code runs only if the registry signed it** (#661): Sigstore, keyless, made by
  `comeni-registry`'s release workflow for that tag (v0.9.1 is the first). Following a release
  checks its signature and its files, and every piece is checked against the signed manifest
  before it runs on the server. Settings says whether the release in use is signed.
- **Breaking:** `MENDEL_REGISTRY_SIGNATURES=require` is the default, and production's Compose file
  pins it. `warn` runs a developer's unsigned checkout and says so. `MENDEL_TRUSTED_LAYERS` is
  removed (a set value is ignored with a warning): only the release in use brings code.

### mendel-forge

- **The forge as proposals**: one `Proposal` per change to the registry, grouped by tool, owning
  a draft contract per module, its assembly, its tests and its pull request; only its own methods
  move it, each checked against one table. The fixed piece order is gone (dependent items still
  re-open). A pure update policy (`decide`) opens updates for any upstream change after a cooldown,
  at most a limit at a time, skipping ignored and pinned tools, and moves an open update forward
  instead of opening a second. Module history (`ModuleHistory`) reads a module's files and diff
  from the nf-core clone. The forging step protocol is removed.
- **Every kind of registry piece behind one interface** (#524): `PieceKind`, with tool, codec,
  format and code measurer registered, each naming what it consumes and produces. A proposal holds
  pieces by ref (`tool:star/align`) rather than nf-core module paths; the API's `modules`, `tool`
  and a decision's `module` became `pieces`, `subject` and `ref`, and a migration rewrites stored
  proposals. Opening a proposal of a kind the forge does not draft as a proposal yet is refused
  (`MF0538`).
- **`comeni-forge`**: `new` scaffolds a codec, format or code measurer from its declaration and
  real samples, with numbered slots for its code, never over files already there (`--diff`);
  `verify` holds it to the registry's rules (`MF0539`) and proves it on its golden examples in the
  inspection's sandboxed process (`MF0540`), a format against other formats' files too;
  `--record` writes a missing golden report to be read; `chains` lists the pieces it connects to.
- **Proposals for codecs, formats and code measurers**: a piece's files are its items (its
  declaration, code, tests, golden values and expected reports, each the file's text). One work
  per kind assembles, tests and publishes: a measuring piece is checked like the registry's lint,
  proven on its golden examples without Wiener, and published as its folder, its patch version
  bumped when its files changed. Opened from its spec (the scaffold, its slots proposed), from the
  registry (`recreate`), or from a folder (`comeni-forge propose`).
- **Samples for a measuring piece** (#524): a public file is fetched from its `https://` address
  (nothing is uploaded), kept by its fingerprint, and becomes a fixture; **a file of your own is read where it lies, never copied**, recorded by its fingerprint,
  and proven on in place but never published. Recording gives a public case its expected report
  from a run, for a person to read. Code no person approved is never run on the server.

### mendel-api (forge)

- **The forge's agent drafts every kind**: its tools take a tool's nf-core path or a measuring
  piece's registry path (`measurers/formats/fasta`), code reaches it as text, and its prompt
  (`forge.agent.v2`) says how a codec, format and code measurer are written and proven. MCP gains
  `piece_kinds`, and `open_proposal` opens any kind. The page shows code as text.
- **The `forge_sample` door**: the start of a sample (the first 8 KB or 200 lines), by its
  fingerprint and never its name, reaches the forge's model only through it, once its agent reads
  one (`read_sample`); `forge_agent` refuses it. The proposal page lists, adds and records samples.
- **Publishing asks first when the assistant read your file**: once a proposal's conversation read
  a file of your own, publishing waits for you to confirm none of its data is in the change
  (`MF0543`), and the pull request names who confirmed.

- **Proposals replace adaptations**: a migration converts each adaptation (its items and revisions
  kept; the forge chat, step log and AI review comments dropped). `/forge/proposals` lists, opens,
  decides, assembles, tests, publishes, merges and closes; tests and pull requests are keyed on
  proposals, and the assembly digest leaves out who approved, so what is published is what was
  tested.
- **The forge's agent** on the conversation service: it drafts a proposal when it opens (reading
  the module, the upstream diff and the engine's checks; proposing items in batches; assembling and
  queuing tests) and answers in the chat beside it. Door `forge_agent` (public module files and
  diffs, the proposal's own items, the engine's checks: no lab data) replaces `forge_drafting`. A
  person's verbs are never its tools, and MCP serves `open_proposal` and `forge_*` tools.
- **Off unless switched on**: `COMENI_FORGE=on` (`make dev FORGE=on`). Off, its routes and tools
  refuse (`MF0537`) and none of its background work runs. On, a daily update check (and one at
  startup) opens updates. Settings → Forge: wait before proposing (3 days), proposals at once (3),
  tools never proposed, tools held.

### mendel-compiler

- **`run.sh`**: a downloaded pipeline runs with only Docker, Nextflow included, at the version
  Comeni runs and pinned by digest.

### wiener-api

- **A finished run's results as a zip**: `GET /api/runs/{id}/results.zip`, with the run's report.

### frontend

- **Download** replaces Zip and Report beside the pipeline file: tick the pipeline, a Docker-only
  script, samples, references, the report, or a run's results. It is there whenever the pipeline
  builds; before, a kept pipeline lost it when the page was reloaded.

- **Report** beside a kept pipeline's file and in a run's header open the pipeline report in a
  new tab; it replaces **Decisions**.

- **The forge's screen**: a dashboard of proposals by state, and a proposal page with what changed
  upstream, the contract (each AI or registry choice marked with its reason; Accept, Change,
  Reject; unchanged items folded), tests and the pull request, its history, and the forge's chat
  beside it. The old forging pages are removed; the rail shows the Forge only when it is on.
- **A new chat** for the builder: replies stream; a run of steps folds into one line; question,
  permission, failure and *changed the pipeline* cards (with the file's diff and Revoke); an input
  with `@` for steps and settings, `/` commands, the model, the mode and a ring for how full the
  context is; messages waiting to be sent, with Withdraw and Send now.
- **Run → Outputs shows a file's whole path again**: the map fits the chosen file's step and every
  step before it, in a taller panel. It opened at full size on one step, so a ten-step pipeline
  showed two cards and the lit path ran off screen.

### Documentation and repository

- **A smaller repository root**: the Compose variants are `ops/compose/prod.yml`, `forget.yml` and
  `ollama-rocm.yml`, the design boards are in `docs/boards/` (not published), and Ruff's settings are
  in `pyproject.toml`. Make targets are unchanged; anyone passing `-f docker-compose.prod.yml` by
  hand must use the new path.

## [0.0.3] - 2026-12-08

### comeni-core

- **Every new pipeline with a per-sample input reads a sample sheet** (#650), so each sample's
  files are cells, which can hold a signed link to a cloud object. New builds of one-input
  analyses therefore emit different Nextflow and get new digests. A saved `direct` file still
  loads and emits byte for byte as before (`tests/golden/spine-direct/`). `MD0229` now refuses
  only a sheet with no sample-scoped channel.

### mendel-compiler

- The input form is a strategy (#648): `inputs.SampleInput` with `DirectInput` and
  `SheetInput`, chosen from `FORMS`. The emitter, gates, README and bundle ask it instead of
  comparing `input_form`, which a guard refuses. The sample-sheet Groovy moved to `sheet.py` and
  shared Groovy helpers to `groovy.py`. A sheet's `test` profile is judged by its sample
  channels' examples, whatever their parameters are called.

### wiener-api

- **Cloud files reach Nextflow as signed links** (#651): `DataSource.signed_link` (an S3
  presigned GET or a read-only blob SAS, for `LINK_TTL`, seven days) and
  `Runner.cloud_input`, which a place whose steps read the bucket itself overrides (AWS Batch
  for S3, Azure Batch for its own account). Staging signs each cloud cell and file at launch,
  so no key reaches Nextflow or the run's folder, and one run may read sources with different
  keys. Keys go to Nextflow's environment only for a saved direct pipeline's cloud pattern
  (`Runner.reads_pattern`, renamed from `reads_source`). A launch first reads one byte of each
  source, because a link signed with wrong keys would fail only inside Nextflow (`MW0106`).
  S3 signs with signature v4.
- **A cluster over SSH reads cloud data** (#652) through the same links: no cloud key is sent to
  the cluster and nothing is `rsync`ed for a cloud file. A saved direct pipeline's cloud pattern
  is refused there (`MW0106`, "rebuild it").

### frontend

- *What happens on …* and **Run on … ▾** say how each place reads cloud data (#654): cloud files
  are downloaded into the run's work folder through links that last 7 days, or read from the
  bucket by AWS or Azure Batch steps. The copies preview counts them (`Copies.downloads`), and a
  runner says which it reads itself (`Runner.reads_bucket`).

### Documentation

- [Use data in cloud storage](docs/how-to/pipelines/cloud-data.md) and the three runner how-tos
  drop 0.0.2's limits (no cloud data on a cluster, references from this machine only, one set of
  keys per cloud) and say how each place reads cloud data, references from a cloud `refs/`
  folder, and what a pipeline saved before 0.0.3 still needs.

### mendel-forge

- A forge test asks the input form which channels are sheet columns (`SampleInput.is_column`)
  instead of its own copy of the rule, so a one-input test sends a one-row sheet (#650).

### Deployment

- mendel-api and mendel-forge need `mendel-compiler>=0.0.3` (`mendel_compiler.inputs`).

### mendel-api

- **References from cloud storage** (#653): a reference may be a file in a ticked cloud folder.
  The agent's choice reads it through Wiener as a sample is read (`files.file_of`). One added by
  hand is recorded unmeasured (`Reference.measured`), because Mendel's API never calls Wiener,
  and the scan the route starts measures it in the worker. Standard references stay local.
- Sample binding is a strategy (#649): `StagedBinding` and `RowBinding`, from `BINDINGS`. A
  sheet's pair channel refuses a one-file sample when the run is sent, as a direct one did.

## [0.0.2] - 2026-12-07

### mendel-api

- **Open a pipeline file** (#521): `POST /api/pipeline/drafts/import` starts an analysis from a
  saved `pipeline.yml`'s text. Its decisions are imported with their authors, so the model's
  choices stay the model's (`import_goal(keep_authors=True)`). If today's build matches the file,
  the file is kept verbatim and runs as saved; otherwise nothing is kept and the differences are
  returned.
- **A sample sheet joins as columns** (#515): `POST /api/data/{id}/sheet` reads a CSV or TSV
  sheet's text, matches its rows to the samples by name, ignoring case, and joins the other
  columns in one change and one rebuild. It reports unmatched rows, samples with no row,
  ambiguous names and skipped columns. A sheet that matches nothing is refused (`MI0229`).
- **Standard references** (#514): `GET /api/data/standards`, `POST /api/data/standards/{set}/download`
  and `POST /api/data/{id}/standards/{set}`. A worker job streams each file, stops one larger than
  declared, deletes one whose sha256 does not match the registry's, unpacks it and writes a
  manifest. A set's folder is its state. Downloads are off until the
  `registry.reference_downloads` setting is switched on (`MI0230`), and a set is used only once
  verified (`MI0231`). The reference folder (`MENDEL_REFERENCE_ROOT`) is a data root for path
  checks, never a folder to tick.
- **Data reads a cloud folder** (#516) through Wiener, which holds the keys: the scan, re-pairing
  fixes and bindings now see a `DataFile` (`LocalFile` unchanged, so nothing is measured again;
  `CloudFile` keyed on the object's ETag). A cloud folder is ticked by its URI.

### wiener-api

- **Runs on AWS Batch** (#618, #519). Each run is launched by a `Runner`: `LocalRunner` (this
  machine, unchanged) or `AwsBatchRunner`, configured under Settings → Running → *Other places to
  run* (`running.runners`, with the secret sealed). Nextflow's head stays here and only the steps
  run in AWS. The inputs a run names are uploaded under `runs/<run>/inputs/` (`ObjectStore`,
  `S3Store`), results come home, and the run's copies are deleted with its working files or the
  run. Secrets reach Nextflow only through its environment. A run records its runner (migration
  `c3d9e1f7a604`); an unknown one is refused (`MW0104`), and no shell opens beside a remote run
  (`MW0105`). Routes: `GET /api/wiener/runners`, `…/{name}/check`, `…/{name}/copies`.
- The launcher's place-specific parts moved behind `Runner`, with no change for local runs.
- **Cloud data sources** (#516): `running.sources`, S3 or Azure Blob, with keys sealed in Wiener
  (`DataSource`, `SOURCE_KINDS`). Read-only routes list sources, browse a folder and read an
  object's head, capped at 4 MB. A run may name a cloud object only inside a source, and each
  runner says whether it can read it in place and with what keys (`MW0106`). Staged samples are
  read in place by a pattern over their folder when already named as they pair; otherwise the
  run is refused (`MW0108`). `ObjectStore` gains `list` and `head`.
- **Runs on Azure Batch** (#618): `AzureBatchRunner` with `AzureBlobStore`, through the same
  registry and template. Its auto pools and jobs are deleted when the run ends, both account keys
  reach Nextflow through its environment, and `azurebatch` is named in `site.config`, so the
  emitted pipeline and its recorded digests are unchanged. `Runner.profile` may be `None`.
- **Runs on a cluster over SSH** (#618): `SshRunner` (Slurm, PBS Pro, LSF, Grid Engine, or the
  host itself). Nextflow's head runs there; events come home through a per-run reverse tunnel to
  the ingest app alone. Files under a shared folder are read in place and the rest `rsync`ed.
  The key goes into a per-run `ssh-agent` by stdin and never touches disk, and the host key is
  pinned. `Runner` gains `wrap` and `ingest_url` hooks, which default to what they were.

### comeni-core

- The secret codec (`FernetCodec`, `codec_from_env`) moved to `comeni_core.settings.codec`, so
  Wiener seals with the same key as Mendel.
- The vocabulary type gains `standard:`: public downloads pinned by sha256 and size, grouped into
  sets such as one release's genome and annotation (`Vocabulary.standards`, #514).

### mendel-compiler

- `pipeline_file.differences(saved, rebuilt)`: what a rebuild does differently from a saved
  pipeline, in plain words. It compares tools, contract digests, setting values and inputs.

### Deployment

- The registry is pinned to v0.8.0, which declares the standard references (#514).
- `COMENI_REFERENCE_ROOT` (default `.run/references`) is mounted read-write in Mendel's worker
  and read-only in the API, the AI worker and Wiener's worker and terminal, and is added to
  both services' data roots.
- Wiener's API and worker get `COMENI_SETTINGS_KEY`, which opens a runner's sealed credentials.
- CI runs Azurite (pinned by digest) for the Azure Blob store's contract tests; an unreachable
  emulator fails there (`COMENI_REQUIRE_AZURITE`).
- Production mounts the data folder in the API and Mendel's worker. Their volume overrides had
  left it out, so Data could not read a person's files there.

### frontend

- *Open a pipeline file* on Welcome and Home. Build shows, once, what moved when a file was
  rebuilt.
- *Add a sample sheet* on Data, or drop a sheet onto the samples. A report says what joined and
  what could not be placed.
- **Cloud storage** on Data: sources browsed and folders ticked beside local ones; **Cloud data**
  in Settings, the same editor as Places to run; a place that can't read the analysis's cloud
  data is greyed out on Run on … ▾ with the reason.
- **Run on … ▾** on a new run: the run button names where the run goes, and its menu lists this
  machine and each place to run with what it does with the data and its last check; one that
  cannot be used stays listed with why. The choice is remembered per analysis. **What happens on
  …** says what is read in place and what is copied where, before the run is sent.
- Settings → Running → **Places to run**: its own editor, with only the chosen kind's fields, a
  hidden multi-line private key, a check before saving, each runner's last check, and runners
  that cannot be used listed with why. The obsolete *Where runs execute* setting is removed.
- A run says where it ran (header and rail), and the Console offers no shell beside a remote run.
- *Standard references* on References: Download, progress, Retry with the reason, Use in this
  analysis, and *In use · checksums matched*.
- The Data pages no longer overflow on a phone. Below the wide layout, their grid had no column
  template, so the samples table widened the page.

## [0.0.1] - 2026-12-06

The first tagged release, and the first as one product version: every package and the web app
are 0.0.1. The `0.1.0` entry below records the packages' first versions from August 2026; it was
never tagged or released.

### Documentation

- **Known limitations** (`docs/explanation/limitations/`): limits shipped on purpose, one page
  each in an ADR-like shape (status, context, limitation, consequences, revisit when). L-0001:
  the Console's shell is host-level control (#525, #609).
- Architecture diagrams following the C4 model's four levels, in one LikeC4 model
  (`architecture/`), published in the wiki. Context and containers are hand-written, and every
  arrow out of a container cites its call site. Components are generated: each package
  describes its components in `architecture.yml`, what each container runs is read from the
  routes and jobs it registers, and which component uses which comes from direct imports. Code
  (level 4) and the Compose deployments are generated at build time. Story views for anyone.
  Checks fail when the model and the code disagree.
- The architecture diagrams are readable: a first view, *Comeni at a glance*, shows Mendel, the
  Forge and Wiener with their capabilities and what you get, with planned parts faded. Every box is
  coloured by its part and names its C4 type; the containers overview is kept to 16 boxes; level 3
  draws each container as the boundary around its parts, labels every import arrow with the names
  imported, and puts the libraries in a row below. `make architecture-serve` builds and opens them.

### Deployment

- Comeni releases as one product version: one tag (`v0.0.1`), every package and the web app at
  that version, one changelog section and one GitHub Release with every package's wheel and
  sdist. Workspace packages require `>=0.0.1` of each other (decided 2026-12-03).
- A test holds that production runs every service nginx proxies to, `wiener-term` included,
  behind the Wiener token (#609).
- `COMENI_MEMORY=forget` in `.env` runs the stack without keeping anything between starts:
  databases in memory, application and run state under `.run/forget/`, emptied by Make on start
  and stop. `kept` stays the default, and named volumes are untouched in either mode (#619).
- Mendel and Wiener share one PostgreSQL server with separate non-superuser roles, databases
  and migration histories. A new data volume preserves both legacy volumes; migration tooling
  backs up, restores and verifies data before Make permits cutover.
- Production requires separate administrator, Mendel and Wiener database passwords.
- The API and the AI worker share `.run/chatgpt` as `CHATGPT_TOKEN_DIR`, for a ChatGPT
  subscription's sign-in (#457).
- Production now mounts `.run/chatgpt` in the API and the AI worker as development does. The
  AI worker mounts the data root read-only at the same path in both, so the builder's Data tools
  open references at the paths the API saved.
- `make prepare` creates `.run/chatgpt` and stops when it is not writable. It records the host
  Docker socket's group as `DOCKER_GID_SOCK` in `.env`, keeping a value already set there or in
  the environment.

These notes consolidate the earlier unreleased entries and backfill notable changes
through the explain-inputs and retention work on this branch. They are not a new release
or a complete commit history.

### comeni-core

- `comeni_core.spell.images` splits a container reference into name, tag and digest (#308).
- A `memory` directive setting may name its unit with a template (`{value} GB`; MB, GB or TB),
  so a rule can size it. Every other directive still refuses a template (`MD0204`) (#509).
- `Registry.producers_of` reads an index by output type, built on its first call, instead of scanning every contract; the same answers in the same order (#590).
- `diagnostics.yml` is read when a diagnostic is first looked up, not at import (`REGISTRY` is a lazy `Mapping`); the type-id character set is built once; duplicate contract parameters are counted in one pass (#578).
- `Lockfile.of` reads each layer's name once (#549).
- `declared_entries` works out each file's relative path once and looks beside each `piece/` once: 25 ms → 8 ms over the shipped registry, the same list (#546).
- A type with no `entry_channel` gives each file `[ [id: <its base name>], file ]`, as the curated types do; it gave `[ [:], f ]`, so a module named every output `null`. A run guard's sentence names the params a person sets: `; set \`fasta\` as --fasta_2` (#467).
- A fact a person said that the data measures otherwise keeps both: `Measured.measured` and `PremiseRecord.measured` (only on a said value; `PremiseRecord.contradicted`), and the premise reads `read_length is 150, asserted, not measured; the data measures 99` (#510).
- `explain` (`mendel explain`, `forge explain`) prints a code's `says:` line, its explanation, then its `fix:`, which neither CLI showed (#67).
- A displacement of a tuple-keyed declaration records the key as `contract#test`: two layers declaring the same tool test no longer fail to load (#448).
- `NfInput.pad` and `CallArg.pad`: empty paths appended after an entry's ports, for a tuple that ends in optional files nothing models (#507). **SCHEMA_VERSION 10**: a version-9 `pipeline.yml` is refused (MD0207) and rebuilt from its intent and facts.
- Builder egress: `RepliedView`, the validated message of the agent's `reply`; and
  `DataView.reference_files` (`ReferenceCandidate`): the analysis's reference candidates by an
  opaque file ID, file and collection name and possible types, never a path.
- A model connection records its `provider` (`connection.provider`): Ollama, LM Studio, OpenAI,
  Anthropic, Gemini, OpenRouter, a ChatGPT subscription or a custom server.

- `Pipeline.of`, `materialise.of` and `Lockfile.of` take the layers' digests when the caller already holds them, instead of hashing every layer again (#545).
- `Shown.checks`: a setting's slower check is read on its own after the menu (#511).

- `Pipeline.content_digest()` leaves out `gate` as well as `emitted`, so a gated pipeline's runs match their analysis (#529). A contract param may carry a one-line `explain`, not serialised when empty (#511). Egress: `ConsoleView` and `CommandView` for Run → Console (#511).

- Rule proposals (#462): a door, `rule_proposal` (`RuleProposalRequest`): a target, the existing rows, the facts a row may test, the legal answers, and each person's answer with its study facts and reason. Codes MI0500 and MI0501.

- A second table (#466): `Constraints.tables` names study inputs given as several items (MD0347); their channel carries a `TableShape` (`name`, file `columns`, item `facts`). A port may select on a fact describing its own type, a table row's fact, which is a column of that table rather than of the samplesheet. MD0348 refuses a by-sample join after a cross.

- Parts (#466): a port may run on parts of a sample's item (`parts`), and a splitter's output fans out (`fans_out: part`, `Grain.PART`), MD0346. `Constraints.whole` names the tools a person keeps whole; `IRNode.parts` and `Step.parts` record each step that can run on parts, and `StepInput.parts` says where parts spread and gather. Splitting and merging tools are never routed as producers.

- Relations between samples (#466): measurement kinds `key` and `sample_ref`, read only from samplesheet rows (MD0342); a port gathers per key (`by`, MD0343) or selects samples by their facts (`select`); a shared slot joins `by_key` or `by_ref` on an `NfInput.key` (MD0344). Each relation is a samplesheet column (`StepInput.by`, `StepInput.select`, `CallArg.key`).

- Lanes and folds (#466): `Constraints.units` names inputs whose rows may repeat a sample, carried on the channel (`Channel.units`), which makes the input a samplesheet (MD0340); a port may gather at `grain: sample` (a sample's rows). A run-time fact may be folded over the study (`AtRunSource.FOLDED`, `AtRunFact.folds` and `using`).

- A tool chosen per sample (#466): `IRNode.guard` and `Step.guard` (`Guard`: the decision as a lookup giving a tool, and the tools whose samples a step takes); `StepInput.mixed` names further producers where branches rejoin; `SheetFact.from_row` is a closed vocabulary (`RowFact`). MD0339.

- Mixed single-end and paired samples (#466): a type's second column may be blank (`second_may_be_blank`); a measurement may be read off the row (`row: second_file_present`, MD0338); a samplesheet fact may come from the row (`SheetFact.from_row`).

- Per-sample facts (#466): `Grain` (study, sample) replaces channel `scope` and port `cardinality` (a gathering port says `grain: study, many: true`; MD0331); a measurement's scope is its type's grain, so `per_sample` is gone (a `describes` naming no type is MD0334); `constraints.varies` lists facts a person said differ between samples (MD0332). `AtRun` reads several facts, each from the samplesheet, a measurement or both, and may fall back to stopping the run; `Pipeline.sheet_facts` are samplesheet columns checked by the run (MD0335). A contract's rule may read `fact.<measurement>` (MD0336), settled per sample (`Step.sample_rules`), and refused when every sample breaks it (MD0337). SCHEMA_VERSION 9.

- Measurers (#465): one `declares: measurer` replaces `declares: measure`, by our code (`by: code`, a format's records) or by a tool and a parser of its output (`by: tool`), with where it runs (`runs: [server, pipeline]`); MD0326/MD0327. `Evidence.coverage` and `PremiseRecord.coverage` (`Coverage`: head or all) say how much of the data a fact was read from. Run-time decisions (#217): `plan.at_run` (`AtRun`, `MetaAtRun`, `Confirm`), carried as `Setting.at_run`, `Channel.meta_at_run` and `Pipeline.confirms`.

- Tool constraints, phase 2 (#464): an `nf_inputs` entry may mix required and optional ports and hold independent optional ones; `join` may be a map giving each later port its own (`NfInput.join_for`); conditions may test `type.<input>`, the type connected to an input with `accepts`; the constraint check tries each accepted type (MD0612). `ToolTest.types` says which accepted type a test's data is. The artifact's `CallArg.joins` carries a per-port join.
- A contract param routed to `ext` with no template is refused when it loads if its default
  is outside the substitutable class (MD0221). QUAST's `prefix: ${meta.id}` passed every check
  and then failed every build that used it (#477).
- Tool constraints (#460): contracts declare optional inputs (`required: false`, `absent`), outputs written under a condition (`produced_when`), constraint rows and groups. `comeni_core.logic.when` is the one condition evaluator for contracts and rules; `declared.constraints` evaluates a setup and checks a contract for contradictions, dead and fake-optional inputs and outputs never written (MD0601–MD0607). `pipeline.yml` records each step's optional-input states and run rules, and marks optional channels.
- A model choice may carry `temperature`, `reasoning_effort` and `timeout_seconds` for that
  purpose's calls (#457). Invariant 12 (no subscription OAuth) is retired.
- `qc.report::assembly`: a type's states are written in the type. A contract file writing them
  beside it is refused (`MD0110`), and a signature is spelled that way. `OutputPort.format` records the file formats an output
  writes, checked against the module (`MD0109`) and taking no part in matching.
- `LockedLayer.release`: a pipeline names the registry release it was built with. Omitted when
  unknown, so existing pipelines keep their digests
  ([#367](https://github.com/comeni-project/Comeni-Labs/issues/367)).
- `declares: test`: a tool's tests, beside it (`ToolTest`), naming files inside nf-core's
  `test-datasets`, never URLs ([#365](https://github.com/comeni-project/Comeni-Labs/issues/365)). An
  older engine refuses a layer holding one.
#### Added

- A goal's constraints carry a person's structural intent: `absent_roles`, `exclusions` and
  `sources`, each left out of the file when empty. `pipeline.yml` is version 8; only 8 is read
  ([#395](https://github.com/comeni-project/Comeni-Labs/issues/395), A1).
- Module declarations record source, pinned commit, licence and omitted files. Layer digests
  cover module source as well as contracts, including auxiliary files regardless of extension.
- Registry manifests declare directory layout for linting. Files still declare their own kind;
  module declarations stack by the same key as their contracts.
- Saved pipelines carry the goal, measured profile, pinned contracts and registry layers,
  displacements, decision provenance, emitted-file digests and gate verdicts in `pipeline.yml`.
  It replaces the separate IR, lockfile and publication bundle formats.
- Human and model overrides have separate attribution. Draft graphs and review verdicts
  represent hand-built pipelines and their checks. Diagnostics now declare the emitting
  package, including core and Wiener, and reject undeclared codes.
- Type families, display names and explanations support goal selection and readable
  questions. Measured facts carry their sources; AI-read facts retain evidence attribution.
- Contract declarations include parameter destinations (`ext`, `meta`, `directive`), fixed
  arguments, input-placeholder reasons and pinned test data.

- `OMITTABLE` names the routes on which an unanswered setting is optional: the emitter writes
  nothing and the tool keeps its own behaviour (`ext`, `directive`)
  ([#384](https://github.com/comeni-project/Comeni-Labs/issues/384)).

#### Changed

- The saved artifact schema is now version 7: `intent` (what is wanted) and `facts` (inputs
  and measurements, each with its source) at the top, in place of `goal`, which is now
  computed from them. A value a person stated has `source: said` (was `goal`). Only version 7
  is read: before v0.1.0 any other version is refused (`MD0207`) and an older file is rebuilt
  from its starter, not upgraded. Schema version changes are distinct from package release
  versions.
- Each locked registry layer may record where to fetch it: `source` (a network URL, never a
  path, credentials, query or fragment), `commit` (SHA-1 or SHA-256), `dirty`, and `path` (its
  folder in the repository), each left out when unknown.
- Publication payloads use the saved pipeline itself. Emission integrity includes the
  digest of the artifact used to generate the Nextflow files.

#### Fixed

- Artifact validation rejects conflicting writers, duplicate decision keys, missing goals,
  inconsistent override attribution and unsupported parameter destinations. A human or model
  attribution must correspond to an actual decision; AI-derived premises are also counted.
- Directory digests distinguish filenames, file contents and symlink targets, preventing
  ambiguous encodings and accidental hashing of files outside the directory.
- Vocabulary serialization sorts sets. Layer order and identity no longer collapse layers
  with the same display name; serialized displacement records avoid absolute host paths.
- Loading invalid declared data reports a diagnostic with the offending file and remedy.
  IR serialization round-trips computed review fields correctly.

#### Known limitations

- Legacy parameter decision records use null for both an absent override and an explicit
  null answer. Human and model attribution does not resolve that ambiguity.

### mendel-resolver

- A run-time setting may read a measured fact on another tuple input's `meta` (`meta2`, `meta3`):
  STAR_ALIGN's memory reads the genome's length on its index (`AtRun.meta`) (#601).
- A sized directive (`memory` with its unit) is decided at run time from a measured fact, as an
  `ext` setting is (#509).
- `Layers.routing` is worked out once per load instead of on every access (#549).
- MD0609 says a missing setting is not set, and a missing input not connected; it called both unconnected (#467).
- A rule's choice that read a contradicted fact is tier 4, flagged for review, with the same value and both values in its reason (`Pin.tier()`), for producers and settings alike (#510).
- A port that gathers over the study (`grain: study, many: true`) routes one producer per kind of data the analysis has, and takes one output from every step that makes what it reads: MULTIQC gathers FastQC's reports on the reads and QUAST's on the assemblies. Producers reached from the same data still compete, and a person's source pin keeps only theirs (#435).
- Rule proposals (#462): `proposals` turns a kept pipeline's decisions into cases, gathers a person's tier-4 answers per target (`MIN_CASES = 3`), judges a proposed row against them (contradicted, unsupported or never firing), narrows it to where the existing rows missed, and replays it over every past decision of its target.

- Parts (#466): a step that can run on parts of each sample is split before it and merged after it whenever the registry has a splitter and a merger and the step's only per-sample input is the split one, unless the person keeps it whole.

- Lanes and folds (#466): an input whose rows may repeat a sample gets the type's `merging` step before anything reads it (MD0341). `aggregate` folds over `study` (was `cohort`) with `agree`, `all`, `any`, `count` and `distinct` beside `max`, `min` and `mean`, at build time from known values and in the run otherwise.

- A tool chosen per sample (#466): an `implementation` decision whose rows wait only on facts said to vary is a branch point (`at_run.branch_points`); the goal is routed once per tool and the routes merged, each branch's steps guarded; its fallback is asked once (`<step>.if_no_row.implementation:<role>`); routes that differ before the choice are refused (MD0339).

- Per-sample facts (#466): a run-time setting may wait on several facts, from samplesheet cells or measurements; its fallback question is its own (`<step>.if_no_row.<setting>`) and may be answered with a stop; a fact must describe the input behind the step's first input. `mendel_resolver.cases` gives a rule's cases with undetermined, its gaps and overlaps; a `hit: unique` rule over a per-sample fact may not overlap (MD0333). MD0328 is retired.

- Settings decided at run time (#217): a param rule waiting on one fact a pipeline measurer can measure, describing an input in the step's lineage, compiles into a lookup; discovery asks nobody, the build routes again with the measurement wanted (MD0328, MD0329). Estimates a decision used are measured again over all the data (`confirms`). `measure_steps` builds the generated measuring steps; `Layers.routing` is the registry builds route with. A decision may require `coverage: all`. An omittable setting's run-time fallback is the tool's own value.

- Rules v2 (#461): a setting can take a fact's value (`then: {fact: <id>}`); `round` joins the transform chain; a decision declares `hit: first | unique`, and a tie under `unique` is asked at tier 4; load checks every case a table's rows tell apart for gaps (MD0311), dead rows (MD0323) and too many cases (MD0324), and a literal value against the tool's constraints (MD0325). A row reading a derived fact records the facts it came from. mendel-resolver needs pydantic 2.12.
- Constraints are checked with the types routing connected (#464): a step's required inputs are routed first, its optional ones decided with their types; resolution follows the router's first matching alternative; a refused alternative leaves no steps behind; a pipeline input feeding an `accepts` input gets a channel of the type it matched.
- Optional inputs are routed off unless switched on, made required when a later step needs what they add, and brought along by constraint rows; constraints are re-checked once parameters resolve (MD0608–MD0610) (#460).

#### Added

- Loading refuses a module that no contract in the stack binds (`MD0025`): such a module could
  never be chosen. The three in `comeni-registry` were removed ([#410](https://github.com/comeni-project/Comeni-Labs/issues/410)).
- The resolver honours a person's structural intent on every re-plan: a role switched off, a
  tool excluded at a site, a port's source pinned (recorded as the person's). Conflicts are
  named (`MD0319`–`MD0321`); `inert_intents` reports intents that applied nowhere
  ([#395](https://github.com/comeni-project/Comeni-Labs/issues/395), A1).
- Replays preserve recorded answers while reporting stale and orphaned decisions. Resolved
  values record the supplying layer and displaced alternatives for contracts and rules.
- Goals and profiles use declared type families and validated measurements with sources.
  Rules record the premises they lacked so the authoring flow can explain unanswered questions.

#### Fixed

- An inapplicable rule becomes a tier-4 question rather than failing resolution or guessing.
  Producer pins are honored when applicable and refused when their inputs cannot be reached.
- Parameter overrides survive replay instead of being discarded by candidate-list checks.
  Registry drift handles deleted or unused contracts and changes to layer order.
- Profile validation occurs at the resolver boundary, not only in the CLI.

### mendel-compiler

- Every `withName:` in `nextflow.config` goes through the process-name check again; it had lost
  its caller, and the A27 guard now tests the config emitter itself (#623).
- `report.render(pipeline)`: the decisions report, one printable HTML page of every choice, who
  made it and why, tier-4 choices first, from `pipeline.yml` alone (#619). A setting a rule
  sets in the run reads *Decided in the run*, naming the rule and what measures its fact, not
  *Measured*; a setting no rule covered is chosen by *nobody yet*, and is flagged once rather
  than again as its decision; a long step breaks between choices when printed (#625).
- `readme.render(pipeline)`: a downloaded pipeline's README, how to run its `test` profile or
  which inputs have no public example (`emit.test_profile_missing`) (#619).
- The emitted `nextflow.config` requires at least the Nextflow its directives were checked on
  (`manifest.nextflowVersion = '!>=25.10.4'`); an older Nextflow refuses to start (#308).
- A contract whose container is pinned by digest gets `withName: X { container = '<name>:<tag>@sha256:…' }`
  in the emitted config, so the run pulls that digest over the module's tag. Conformance compares
  the image without its digest to the module's, and warns on a container named by tag only
  (`MD0113`) (#308).
- The lookup, the measuring check (MD0330) and the `decided/` record read a run-time setting's
  `at_run.meta`; a reference's value is recorded per reference (#601).
- STAR's index build asks for memory from the genome's length (about 10 bytes a base, at least
  2 GB) instead of the 72 GB `process_high` label, decided at build when the length is stated and
  in the run when it is measured. When the length is undetermined it asks what its label asks (#509).
- A build asks git only what can change: each layer's remote, commit and uncommitted edits. Where it sits in its checkout is worked out once, in `orchestrate.prepare` (#590).
- `mendel build` and `upgrade` load and check the registry once, not three and two times (#549).
- `conformance.specs_of` parses each module's source once; `check`, its meta-key analysis and `facts_read` share it, so a build parses every module once instead of three times (#546).
- A samplesheet pipeline's `stub_data` profile points `params.input` at a stub samplesheet, two rows of empty files the stub gate writes (`STUB_SAMPLESHEET`, `stub_samplesheet`); it was a FASTQ glob the workflow would parse as a CSV. `materialise_stub_data` takes the pipeline (#542).
- MD0112: conformance compares each port's formats, from what the contracts making its type write and its test data, with the file pattern the module's meta.yml documents for the element it fills, so inputs wired in the wrong order are refused at build. An element where either names no format is not checked. `check` takes the vocabulary (#414).
- `entry_params` lists `input` for a samplesheet pipeline in place of its per-sample channels' params, which the workflow never reads: `nextflow.config` declares what the run reads, and a forge test is sent exactly those (#484).
- A port gathered over the study reaches its process as one `[meta, files]` tuple, as a gather per key does; a bare `.collect()` mixed every sample's `meta` in among the files. MULTIQC now runs after FastQC (#507). Inside a shared slot, such a port passes every sample's files rather than one (#483).
- MD0111: conformance compares a tuple's width, `val(meta)` plus one per port plus `pad`, with the module's, not only the number of channels (#507).
- `orchestrate.prepare` holds what a build needs of a registry before it sees a goal (layers, conformance diagnostics, facts read, layer digests); `orchestrate.build(prepared=...)` takes one a caller kept for the same registry state (#545).
- `orchestrate.build(..., ai=)` takes the caller's AI provenance, so a value a model settled builds (#535).

- `mendel lint` checks a measurer piece's imports and calls (MD0027), whatever the layer's
  manifest says. The inspector-pieces guard, the forge and the registry's CI use this one check
  (#487).

- A step reading a sample and a table runs on every pair (`combine`, then `multiMap` into its two inputs), the row's `meta` on the sample's under the table's name; each pair publishes under its own name; a blank or repeated row name, a missing file, or a table none of whose rows the step reads stops the run (#466). A crossed step that takes only some samples or reads a fold is refused (MD0348).

- A sample's parts run in parallel and merge per sample, gathered with a `groupKey` sized by the splitter's own count, so one sample never waits for another's; a splitter making one part still flows; each part publishes under its own name (#466).

- A group runs once with its own samples, gathered with a `groupKey` sized from the sheet; a pair joins one member per key, a patient with two normals stopping the run naming it; a sample reads the control it names, which may feed several, and a reference to no row stops the run naming both (#466).

- A sample's lanes are merged in the run, gathered with a `groupKey` sized from the samplesheet; a one-lane sample passes straight on; lanes that disagree, or a repeated sample and unit, stop the run naming the sample. A fact folded over the study joins every sample's `meta` once every sample has its value (#466).

- Each sample goes down its own branch (#466): a step the samples enter takes only those its tool's rows admit; an index waits for one of its samples; branches rejoin by mixing; each sample's tool is recorded in `decided/<role>.tool.tsv`.

- A row whose second reads file is blank is a single-end sample where pairing varies; a blank required file cell stops the run naming the sample and the column (#466).

- Per-sample facts (#466): the samplesheet carries fact columns, each cell checked before any sample is processed; only rows that leave a measured fact blank are measured, and the measured facts are rejoined after the measuring branch; per-sample tool rules stop a sample naming it; the decided record lists each fact's value and source.

- A run-time setting is emitted as a Groovy lookup over `meta`, from the closed operations only; the measuring branch runs first and its fact is joined into the input by `meta` (`failOnMismatch`); each value used is recorded under `{outdir}/decided/` (#217). The generated measuring step's module (a launcher, the stdlib runner and the pieces) is staged and recorded in `pipeline.yml` (#465). MD0330. `mendel profile` is removed.

- A shared slot passes `[]` in the position of each optional port that is off, and joins each later port its own way (#464).
- An optional channel is emitted as `params.x ? … : <empty tuple>`, and run rules as guards at the workflow's start. `ModuleSpec.optional_emits`; MD0611 reports an optional emit a contract says is always written. Builds stop only on codes `diagnostics.yml` declares refusing (#460).

#### Added

- `mendel build <starter>` builds from a starter: a version-7 `pipeline.yml` with only
  `intent` and `facts` (`examples/rnaseq.yml`). `--goal` and the separate goal format are
  removed.
- Builds record each layer's git source and commit, and warn when a layer has no network
  source (`MD0231`) or uncommitted edits (`MD0232`); keep and the builder's preview say the
  same. `mendel upgrade` names the commit and folder a changed layer was locked at. `emit` and
  `publish` refuse a starter, which has nothing resolved (`MD0233`).
- `mendel emit` regenerates Nextflow from a saved pipeline without registry access;
  `mendel upgrade` re-resolves against current layers, replays answers and reports drift,
  changes, replayed, stale and orphaned decisions. Dry runs do not write files.
- `mendel publish` verifies and gates the saved files without re-resolving. It records the
  successful gate and refuses divergent files or a failed gate.
- Whole-layer conformance checks compare contracts with module signatures and outputs.
  Missing source is reported as unverified. Layout lint checks declared directory structure
  and refuses relative paths that escape a tool's directory.
- Shared module staging copies only the sources included by a pipeline. `mendel docs`
  renders tool documentation from declared data, with a check mode for stale or missing pages.
- `mendel explain` provides the long-form diagnostic without loading a registry.

#### Fixed

- Resolved settings reach their declared destinations in tool arguments, channel metadata
  or process directives. Reference and annotation inputs reach the processes that need them;
  real-data tests check the resulting counts, beyond what stub execution can establish.
- Conformance reads module source from the contract's registry stack rather than a separate
  vendor root. Build refuses disagreements before emission.
- Emission escapes editable Groovy values and validates template grammar. Refused emission
  leaves existing files untouched; upgrade refuses another pipeline's output directory unless
  explicitly forced. Tier-4 hand edits require both an override and its explanation.
- The test gate enables Docker. Emitted test profiles pin their datasets by commit.

### comeni-flow

#### Changed

- A flow is drawn as part of the LikeC4 architecture model: `comeni_flow.likec4.to_likec4`
  replaces `comeni_flow.diagram.to_mermaid`, which is removed. `tools/generate_architecture.py`
  replaces `tools/generate_protocol_doc.py`.

#### Added

- A new pure package: the declarative flow engine the builder's conversation was written on —
  the protocol model and its construction checks, the interpreter, forks and the Mermaid
  diagram — made generic over a flow's own phases, events, commands and refusal code, so the
  forge can declare its flow on the same engine (planned) ([#364](https://github.com/comeni-project/Comeni-Labs/issues/364)).

### mendel-authoring

- `canonical.canonical_json` is the one spelling of sorted, compact JSON that drafts' fingerprints, decision site keys and review fingerprints are made from; the bytes are unchanged (#595).
- `Decisions.from_goal` keeps a pin's and a setting's `by` and `because`: a goal imported from a pipeline the AI built kept the AI's choices as the person's (#505).
- A setting a model settled names its author: the committing actor when its decision record names none (#535).

- The memory rendered for the model says how uploaded samples spread over each fact they differ on (#466).

#### Changed

- The protocol engine moved to `comeni-flow`; `PROTOCOL` is declared on it through
  `authoring_protocol(...)`, with no change to the builder's behaviour or its generated diagram
  ([#364](https://github.com/comeni-project/Comeni-Labs/issues/364)).

#### Added

- `read_edit` reads a canvas edit as the intent it means, with the sentence that asks the person
  to confirm it ([#395](https://github.com/comeni-project/Comeni-Labs/issues/395), A1).
- `read_graph` reads a pipeline drawn by hand whole: every tool pinned where its output is, and
  every output nothing reads wanted. `read_edit` reads from a blueprint's sites; a `Reading`
  gives the `DecisionChange` that confirming it writes ([#395](https://github.com/comeni-project/Comeni-Labs/issues/395)).

#### Removed

- The `fork_correction` command, its node and its arrows: a correction after a hand edit lands
  in the same pipeline ([#395](https://github.com/comeni-project/Comeni-Labs/issues/395)).
- Walk progress names the steps still to come (`upcoming`), each with its place in the plan;
  a step whose review still holds is not among them.

- A pure package owns the authoring protocol, typed commands and interpreter. The session's
  current node and named arrows drive transitions; protocol loading checks fork coverage.
- Build plans describe steps, required facts, choices and registry gaps in pipeline order.
  The flow walks the plan, records facts and decisions, and summarizes the resulting pipeline.
- Pacing controls the conversation; tier-4 choices still stop for review. Previously answered
  questions are not asked again. Build and Spawn are consolidated into one authoring flow.

### mendel-api

- Dead code removed (#623): the curator queue's visit stamp, the review cascade, observation
  acknowledgement and assessment, and other functions nothing called. The `queue_visit` and
  `pipeline_decision_migration` tables stay.
- `GET /api/pipeline/drafts/{id}/decisions` serves the kept pipeline's decisions report, and the
  zip carries it as `decisions.html` (#619).
- The pipeline zip carries a `README.md` and, for a samplesheet pipeline with a `test` profile,
  `test-samplesheet.csv`, so `nextflow run . -profile test,docker` runs from the download (#619).
- `GET /api/forge/unreachable`: what analyses want that nothing in the registry makes, and how many
  ask, derived from their current wants; Forge home shows it as *Your registry can't yet* (#534).
- The forge drafts with `forge.draft.v10` and item guide `items.v8`, which ask for a process's
  `does` line when its tool is a suite (#500).
- The builder agent's prompt (`builder.agent.v7`) asks it to name each setting still open, with
  its step and why, instead of only saying how many remain (#535).
- The data view counts an analysis's listed files and their total size in the database; `AnalysisData.files` is a deferred column, loaded only for a page of files (#592).
- An HTTP request walks each registry layer's files once (`registry.remembered`), and walks again after anything writes the installation's own layer: one change request spent 45 ms of 251 on 11 walks, now 8 ms of 173 (#590).
- A folder listing builds the file-kind tables once per registry state instead of once per subfolder, and a scan saves its progress at most twice a second instead of once per sample (#573).
- A scan measures two samples at once, as the inspection's own limit allows, and keeps their order: 20 samples 2.5 s → 1.3 s, the same output (#571).
- The rule proposals view reads its proposals and whether a run is going side by side, and every open proposal's model in one statement; the readers list reads each measurer's test names once per registry state (#563).
- The drafts list keeps each kept pipeline's summary by its artifact's digest instead of parsing every kept `pipeline.yml` on every request, and lists at most 200 drafts a page (#562).
- The builder agent sends a model call again, up to three times with 1 s and 2 s waits, when the provider fails in a way that passes, recording every try as its own `ai_invocation`; a turn no longer fails on one overloaded response (#557).
- A builder-agent tool call that names no step, tool or setting no longer loads the session's stored blueprint to find the step it touched (#552).
- Compiling a draft materialises its pipeline once and emits from the preview's own materialisation, instead of previewing it (a `Pipeline.of` and a throwaway `pipeline.yml` dump) and materialising it again (#547).
- A catalogue sync of a commit this worker has already read in full records a good sync with the last counts instead of parsing every module and rewriting every row; a restarted worker reads its first sync in full (#577).
- The forge's list reads every forging's items, latest tests and pull request in one statement each, not a whole load and two sessions per forging; the forge's checks parse a module's source once per state of its files (#576).
- Learned rules and forge tests read their declared files with `yaml_strict`, which refuses a repeated key, instead of `yaml.safe_load` (#575).
- The builder agent's prompt asks for independent reads in one reply and no re-reading after `resolve`, which already returns the steps and what is needed; the first reply reads the pipeline only when one was built before (#556, prompt `builder.agent.v6`).
- The builder agent sends only a conversation's last `agent_history_turns` turns (20 by default) with each call, and says so in the system prompt when earlier ones are left out; prompt `builder.agent.v6`. A call at turn 40 was 35.7k characters and grew each turn; it stays at 13.9k (#558).
- The builder agent's tools keep each pipeline they build for the goal, AI provenance and registry it was built from, for the rest of the turn: `resolve` builds once instead of twice, and `read_step` and `read_pipeline` after it build nothing; one direct change 2 builds → 1 (#551).
- The data routes that queue a scan (tick, rule, rescan, add or remove a reference) do their database work, file reads and inspection in the thread pool instead of on the event loop: a request made during a 2 s inspection waited 2,080 ms, now 3 ms (#560).
- The drafts list keeps an analysis whose kept `pipeline.yml` this Mendel cannot read (MD0207 after SCHEMA_VERSION 10), marked changed since it was kept; one such file made the whole list 422 and Home never loaded.
- A change in Data while the agent's turn is pending is said to it next, queued behind that turn, rather than dropped; the readers view names every role a rule decides, not the first (#535).
- Data's files say what each is used as now: a reference shows its kind, and a left-out sample's file carries `left_out` (`ScannedFile.left_out`). Release refusals name each release and why, and say what to do; they said only "4 release(s) could not be used" (#535).
- A session's agent turns run one at a time, under an advisory lock; with two AI jobs, two turns wrote to one draft at once. Sample names are cut to 200 characters, as `SampleName` allows, where a rule cut them to 256 and the agent's data reads then refused. A tool's `KeyError` is a refusal to the model only when the model named the missing key; any other fails the turn as the engine's error. `read_pipeline` tells the agent a step is unreviewed only while the person has not reviewed it (#505).
- A fact a person said and the data measured otherwise carries the data's value beside it (`FactDecision.measured`, derived at every read). The AI may not set a measured fact to another value: MI0228, nothing written (#510).
- Builder agent, protocol `builder.agent.v4`: a `reply` tool ends the turn with a validated
  message, and a reply without tools is still the answer. The announce-and-nudge heuristic is
  gone. Each model call records a digest of the tool definitions and the tool choice it was
  sent. `add_reference` picks a reference from `read_data`'s candidates by ID, recorded as the
  AI's with its reason. The prompt tells the agent to match the collection to the analysis.
- Data: a sample choice and its undo apply to the saved measurements, reading only files whose
  pairing changes, then rebuild an existing pipeline in the background. They no longer rescan
  every folder. `/data/tree` lists a folder's files, 200 at a time (`file_offset`), each with its
  size and kind. Run bindings count only the samples a pipeline's inputs take.
- Guided model setup under `/settings/models/`: detect local Ollama and LM Studio servers, list
  a draft connection's models before saving it, and sign in to a ChatGPT subscription with a
  device code. Model listing sends Anthropic's own headers and explains 401, 403 and 404 answers.
  The subscription catalogue is requested with the Codex client's current version, read from
  public npm metadata every six hours; no credentials are sent there.
- Registry tool tests (`/tool-tests`): list a held tool's registered tests, prepare one as a
  bundle for the run service, and check a run's published outputs against the test's expected
  files.
- Forge: answering, approving, writing or changing an item queues the AI's draft of the next
  empty piece. It approves nothing the AI proposed.

- The builder agent sends one cache key per session, a digest of the session id (#555).
- Each HTTP request decides a draft's decisions once per decision revision (`decisions.remembered`, opened per request in `main`): one change request made 8 full decision reads and 162 statements, now 1 and 85 (#561).
- Builds take the loaded and checked registry from the cache `registry.stack()` already keeps by content digest, and the API and worker load it at startup: a warm blueprint resolve 240 ms → 26 ms (#545).
- Reading a draft's decisions takes no row lock, so the page's 1.5 s poll no longer queues behind the agent's writes, and a read fetches every fact's observation in one statement instead of one per fact (#561).
- A rescan, tick, fix or reference change reuses what each sample measured when its files are unchanged (same files, sizes, modification times and inodes, same registry and measurer versions) instead of measuring every sample again: 20 unchanged samples 2.56 s → 0.01 s (#570).
- Registry, Forge and Settings for the redesign (#511): `GET /data/readers` gives each reader's facts with their units, the rules and settings that decide by them and their tests, and lists tool measurers; a forging's summary says its failed tests and pull request state; `GET /settings/{key}/check` tries a slower check after the menu (the default model's server), so Settings never waits on it. The builder agent sets a setting it is asked about as its tier-4 choice, hears a change in Data until it has built, and builds and compiles with the draft's AI provenance (a value it set was refused with MD0225).

- Data for the redesign (#511): `GET /data/readers`; `/data/tree` says what each folder looks like; files in a folder named for references are offered as references, files nothing reads are not samples, and a number ten times off the median is checked. The builder agent sees references (`DataView.references`), suggests commands on Run → Console (`suggest_command`, paths shortened in what the page carries), and a reached subscription limit says when it resets (MA0010). `POST /pipeline/authoring/{id}/tidy` lays the canvas out again; steps carry their input rules (`StepView.rules`) and settings their `explain`.

- Learned rules (#462): `/api/rules/...` proposes rules from people's answers in kept pipelines, one model call per target whose evidence moved (`rule_proposal` table, job `propose_rules`), checks each against the registry, and on approval writes it to the installation's own layer (`MENDEL_OWN_LAYER`, default `<workspace>/layer`), which every build now stacks above the release.

- A study input may be a table of several items (#466): a `tables` change from a checkbox on the input in *What was understood*, offered only on inputs the study shares, while the lanes checkbox is now offered only on per-sample ones; inputs store it (`pipeline_input_revision.table`), and suggestions and turns move to shapes 6 and 10.

- A step that runs on parts of each sample says so on its card, with the tools and why, and *Run each sample whole* keeps it whole: a `whole` change, stored as its own decision family (`pipeline_whole`). Previews, suggestions, turns and drafts move to shapes 9, 5, 9 and 4 (#466).

- A step only some samples take says which, with its rule, on its card and its canvas node (#466); previews migrate to shape 8.

- An input may span several rows per sample (#466): a `units` change, from a checkbox on the input in *What was understood*; inputs store it (`pipeline_input_revision.units`), and suggestions and turns move to shapes 4 and 8.

- Several uploads (#466, #218): an upload takes any number of files, mates paired by name; each sample is measured and kept with the session, with its name and measurements (session shape 3). Facts every sample agrees on are recorded; where they differ, the question says how they spread and proposes an answer to confirm. The model's memory carries each spread, never a sample's name.

- Per-sample facts (#466): the conversation offers *it differs between samples* where everything reading a fact can take a value per sample (a fact's origin `varies`); the step card lists tool rules checked per sample and where each run-time fact comes from. Stored previews, drafts, blueprints, turns and forge items migrate to the new shapes.

- The measurer index lists each measurer with where it runs; the browser sends each file's real size, so a whole small file is measured on all of it (#465). A fact only settings read and the pipeline can measure is not asked (#217).

- Forge drafts read item guide v4 (`forge.draft.v9`): settings from facts, hit policies and derived facts (#461); drafted rules show table findings. The builder asks for a measurement a setting's fact is derived from.
- Forge drafts read item guide v3 (`forge.draft.v8`): shared slots, joins per port, `accepts` inputs and rows on the connected type (#464); the forge shows MD0612. A step card shows the type connected to an `accepts` input and words a condition on a type.
- The builder still asks for an input only optional ports read, such as QUAST's reference,
  but *I don't have one* leaves it out and the conversation goes on (#481).
- The builder asks only for the inputs of producers that can make a wanted type in its
  required states: QUAST's assembly report no longer asks for FastQC's reads (#479).
- The forge's item guide (`items.v2`) says a setting the module falls back on itself, such as
  `task.ext.prefix ?: "${meta.id}"`, has no default (#477).
- A person's choice for a tool's optional input is a decision family (`optional_input`), switched from the step sheet or proposed by the chat (`builder.chat.v8`) under the quote rule. The forge drafts constraints (`forge.draft.v6`) and flags main.nf evidence (MF0530–MF0532). Turn blocks, suggestions and proposals move to shapes 5, 3 and 3 (identity upgrades).
- The forge publishes a draft that extends a shared type once the registry has the added states, and names the missing states otherwise (#473).
- A forge test's expected pattern may match a folder output by the folder's name (#472).
- A forge test may leave an optional input out: the tool runs without it, and validation
  asks only required inputs to be fed (#470).
- The forge chat (`forge.chat.v3`) is shown every item kind and its shape, from one shared
  guide (`forge/prompts/parts/items.v2.md`), so it can add the first constraint, group or
  other item of a kind the draft has none of (#468). Pieces are drafted with `forge.draft.v7`,
  which reads the same guide; it spells out a parameter's `domain` by its `kind`.
- The forge's reviewer (`forge.review.v2`) comments only where it has a concern, and only with a
  verbatim quote. A revision it reads with no concern is recorded as reviewed. Drafted
  questions use `forge.questions.v5`. Both prompts see each type's name, scope and meaning, and
  the engine's findings (#453).
- Questions are drafted with `forge.questions.v7`. A redraft sees only what the person
  settled (answers and removals), so each open question is drafted fresh rather than kept
  from an earlier model's guess. Outputs on nf-core's `versions` topic get no type question.
  Every question carries a suggestion, an output prefers a state of a listed type to a new
  type, and competition is answered `no_rule` or `rule_needed` (#453).
- Pieces after Questions are drafted with `forge.draft.v5`. It names each port's exact
  fields, writes `nf_include` without `.nf`, and gives a directory output `folder`. Every
  piece's redraft, not only Questions, sees only what the person settled (#459).
- Each question option's `new` flag comes from the registry, not the model (#451).
- Type questions carry advisory engine findings (MF0520–MF0522) for scope, duplicate types and
  format, on each item and in the question context (#452).
- Questions have explicit removal with a recorded reason; rejection remains unresolved. Approved
  new question answers permit draft references, while vocabulary declarations remain required
  at Assembly. Contract completion requires a process and a port. Draft prompts distinguish
  approved answers and removed history, and refusals name each invalid field (#428, #431).

- Forge piece pages retain answered questions and show declared details, ordered decisions and
  refusal history. Rule previews run hypothetical facts through the server's resolver with a
  revision check; Forging progress excludes removed items. Assembly, testing and publication show
  their recorded status; Tool pages draw their ports
  ([#429](https://github.com/comeni-project/Comeni-Labs/issues/429)).

- Forge item constructors replace raw JSON for writing and changing questions, contracts,
  settings, vocabulary, rules and tests. Registry pickers, source channel suggestions,
  typed setting defaults and a live preview help build each entry; refused saves retain it
  ([#427](https://github.com/comeni-project/Comeni-Labs/issues/427)).

- Forge questions show module source, upstream descriptions and registry explanations. An optional
  reviewer adds advice for the current item revision, with source-checked quotes; it stays off
  unless explicitly configured in Settings → Models. Registry data is pinned to v0.7.0 (#426).

- `GET /registry/choices` serves every type, job and tool a person can pick from, with what makes
  and reads each, for the forge's searchable pickers.
#### Added

- Forge calls record their tokens, and `forge_step` keeps each step, attempt, refusal and call
  total. `GET /forge/adaptations/{id}/events` reads it and `.../events/stream` follows it.
- A role in the registry is an `id` and a required `explain`. Bare names no longer load, and the job
  picker's data carries the words.
- The forge's chat shows what the AI is doing as it works, says what each reply changed, including
  nothing, keeps a refused draft to a sentence with its details a click away, and resizes. At phone
  width it is a sheet.
- The catalogue filters by what a module reads and makes, by tool suite and by having no topic,
  folds a format's spellings together, and keeps a format only mentioned in a description apart.
  `GET /forge/catalogue/flow` joins the formats on show. The `format` filter is gone.
- Registry releases ([#367](https://github.com/comeni-project/Comeni-Labs/issues/367)): `GET` and
  `POST /forge/releases`, with `forge_release`; an hourly worker cron fetches releases into read-only
  folders under `MENDEL_REGISTRIES_ROOT` and switches only to one that loads. New setting
  `registry.release` (`MENDEL_REGISTRY_RELEASE`).
- Forge pull requests ([#366](https://github.com/comeni-project/Comeni-Labs/issues/366)):
  `POST /forge/adaptations/{id}/publish` and `/approve`, with `forge_pull_request`, at most one
  open. `COMENI_FORGE_GITHUB_TOKEN` now reaches only `mendel-worker`; other services read
  `COMENI_FORGE_GITHUB_TOKEN_SET`. New `MENDEL_REGISTRY_REPO`.
- Forge tests ([#365](https://github.com/comeni-project/Comeni-Labs/issues/365)):
  `POST /forge/adaptations/{id}/tests` runs an assembled draft's tests as Wiener runs from a worker
  job, read by a 30-second cron and stored in `forge_test_run`. Green counts only for the draft it
  ran on. New `MENDEL_WIENER_URL` and, on the worker only, `MENDEL_WIENER_TOKEN`; `httpx` becomes a
  runtime dependency.
- Forging ([#364](https://github.com/comeni-project/Comeni-Labs/issues/364)): `/forge/adaptations` — start (or re-forge), read, a person's
  commands (each against the revision it acts on), the chat, asking the AI to draft, assembling,
  abandoning. Tables `forge_adaptation`, `forge_item`, `forge_revision`, `forge_message`. Model
  calls cross a new declared boundary, `forge_drafting`, carrying public module files and
  registry ids only. Pending vocabulary lets later adaptations use assembled ones'. Codes
  `MF0510`, `MF0513`.
- The forge's catalogue ([#362](https://github.com/comeni-project/Comeni-Labs/issues/362)): `GET /forge/catalogue` lists every nf-core module
  with its state against the loaded registry (imported, update available, unknown version,
  gone upstream, not imported), filtered by state, topic, format and source, searched and
  paged; `GET /forge/catalogue/{source}/{path}` gives one module; `POST
  /forge/catalogue/sync` queues a sync, which the worker also runs daily. A failed sync keeps
  the last good catalogue. `GET /registry/tools/{contract_id}` serves an imported tool's page.
  New tables `catalogue_sync` and `catalogue_module`; codes `MF0502`–`MF0504`.
- A session's chat replies run in the order its messages were sent, at any AI concurrency
  ([#392](https://github.com/comeni-project/Comeni-Labs/issues/392)). A pending proposal says
  when it was asked (`asked_at`); a receipt says what it changed (`about`), and turn blocks move
  to shape 4. What a sample measured is announced in the conversation.
- `GET /pipeline/drafts/{id}/emitted`: the Nextflow a draft compiles to, from its preview, written
  nowhere (`MI0219` while there is no pipeline yet).

- Structural intents are decision families (`role`, `exclusion`, `source`) with history;
  pinning a tool withdraws its exclusion at that site and the reverse. Turn blocks move to
  shape 3 ([#395](https://github.com/comeni-project/Comeni-Labs/issues/395), A1).
- **One builder** ([#395](https://github.com/comeni-project/Comeni-Labs/issues/395)): a hand edit is read, not saved. At any phase, the walk
  included, `POST /authoring/{id}/edits` offers each reading as a suggestion grouped by edit
  (`edit`) and worded by the engine (`says`); a typed value is applied at once. Applying one
  reading applies its edit's group as the person's changes, re-planned as a correction is; an
  intent the engine cannot honour is refused with its code and nothing is kept.
  `DecisionChange` gains `role`, `exclude` and `source`; suggestion changes move to shape 2.
- `POST /drafts/{id}/session` opens a pipeline's conversation, or a new one with nothing said
  that reads a drawn graph back; a drawn pipeline gathers its inputs at its first confirmed
  reading ([#399](https://github.com/comeni-project/Comeni-Labs/issues/399)).
- Persistent authoring sessions support goal extraction, fact gathering, sample uploads,
  read-back, typed answers, build review and resumption. Questions explain their subject,
  affected steps, reason and available answers; uploads can answer missing facts.
- Model-call records retain replies, response format and token usage. Installation settings
  support environment locks, sealed credentials, provider connections and a model per purpose.
- Sample inspection and AI characterisation run as background jobs under protection-level
  checks. Characterisation validates offered identifiers and quoted evidence before using facts.
- Saved whole-pipeline alternatives can be previewed without re-resolving. Corrected goals
  invalidate reviews when their meaning changes.
- Draft deletion removes working content while retaining the specified audit record.
  Cleanup applies retention settings and records deletion counts.

#### Fixed

- A refused forge draft or chat reply now tells the retry why: `forge.questions.v2` and
  `forge.chat.v2` carry the problems, and the questions prompt teaches its item keys
  ([#421](https://github.com/comeni-project/Comeni-Labs/issues/421)).
- Forge assembly names the licence the module's code arrives under, not its tool's, so a tool with
  any licence can be assembled ([#432](https://github.com/comeni-project/Comeni-Labs/issues/432)).
- Authoring actions use one transaction, with jobs queued after commit. Serialized draft
  writes and version checks prevent autosave and background work from overwriting each other.
- Late or duplicated replies cannot silently advance or lock a newer question. Failed jobs
  remain visible; expired sample text cannot be reused by a late characterisation reply.
- Measured-fact conflicts require an explicit choice. Unbuildable corrections persist
  truthfully, while accepted decisions and current answers remain visible in session history.
- Database constraints and migrations align stored enums, JSON shapes and ownership keys.
  Invalid phase filters return a validation response rather than a server error.

- An unanswered setting on a route that leaves the tool its own behaviour is optional:
  `SettingView.optional`, counted apart in `Provenance.optional`, and not named in a pipeline's
  `open_values` ([#384](https://github.com/comeni-project/Comeni-Labs/issues/384)). Saved
  proposal previews move to shape 2. A step card says a setting stays unset only when it may.
- `DraftRow.session` names the conversation a pipeline was built in
  ([#390](https://github.com/comeni-project/Comeni-Labs/issues/390)).
- `SettingView.evidence` says how good the facts a rule read were: *measured* only when every
  one was measured ([#397](https://github.com/comeni-project/Comeni-Labs/issues/397)).

#### Removed

- The separate module source-root setting and mount; registry layers carry module source.
- The fork ([#395](https://github.com/comeni-project/Comeni-Labs/issues/395)): `ownership`, `forked_from` and the fork columns are dropped
  (old forks stay separate pipelines, unlinked), as are the session view's `ownership`,
  `forked_from`, `forked_from_session` and `hand_edits`. A hand edit no longer saves a graph
  or writes a receipt; the walk no longer refuses it (`MI0217` remains for a plain draft `PUT`).
- The old forge's API, worker jobs and tables
  ([#361](https://github.com/comeni-project/Comeni-Labs/issues/361)). The forge, contracts,
  questions, sources and tools routes and their services are gone, as are the nightly source
  sync and drift check, the forge's AI jobs and the `forge_*`, `source_check` and `queue_visit`
  tables (dropped by migration; there is no downgrade). `GET /api/attention` returns only
  `mendel`. The Docker Hub and nightly source-check settings are gone; the GitHub token remains
  for the new forge's publishing. Model-call records keep their `forge` rows.

### comeni-ai

- Importing `comeni_ai` sets `LITELLM_MODE=PRODUCTION` unless the deployment chose a mode, so
  litellm no longer loads the working directory's `.env` into the process at import (#602).
- `ModelUnavailableError.transient` says whether a provider failure may pass if the call is sent again (a server error, an overloaded provider, a plain rate limit; not a usage limit or refused credentials) (#557).
- Claude calls mark the last user or tool message for the prompt cache as well as the system prompt, so each round of a turn reads the history and earlier tool results from the cache; Claude through OpenRouter is marked too (#554).
- **Breaking:** the `MENDEL_MODEL`, `MENDEL_API_KEY`, `MENDEL_BASE_URL`, `MENDEL_TIMEOUT_SECONDS` and `MENDEL_TEMPERATURE` fallbacks are no longer read; set `COMENI_AI_*`. `access.NAMES` lists what `from_env` reads (#298).
- `reply_of` reads every choice of a `chatgpt/` reply. LiteLLM's Responses bridge returns
  narration and tool calls as separate choices, so the builder lost its tool calls whenever it
  narrated first. Other providers' choices are alternative generations; the first is kept.
- `AgentTransport.converse` takes an optional `tool_choice="required"` (`comeni_ai.tool_policy`):
  sent only to hosted providers that support it, retried without it after an unsupported-parameter
  refusal, never sent to local endpoints. `AgentReply.tool_choice` records what was sent. The
  builder does not request it.

- `AgentTransport.converse` takes a `cache_key`: sent as `litellm_session_id` on the ChatGPT subscription route and as `prompt_cache_key` to OpenAI, so a conversation's rounds share the provider's prompt cache instead of each looking new (#555).
- A provider's usage limit is MA0010, with the reset time it gives (#528).

#### Added

- Shared provider transport supports purpose-specific models, system/user message splits,
  cache markers, raw replies and cached-token accounting.
- Provider-specific structured response formats constrain declared answers and preserve null
  where allowed. Server validation remains required; an empty allowed list allows no values.
- `ModelAccess.reasoning_effort`, sent only when set. A `chatgpt/` model signs in through
  LiteLLM with no key (#457).

### mendel-ai

#### Removed

- **The package is gone** (#298). It only re-exported `comeni-ai`, which every caller imports
  directly. It was never tagged for release.

### comeni-inspect

- The inspection child reads its request and writes its report through `comeni_inspect.child`, the standard library only, byte for byte as `wire` does; it no longer imports pydantic, so it starts in about 30 ms instead of 170 to 190 (#572).
#### Changed

- The inspection core runs on the standard library alone, and `measure_cli` runs it over whole files in a pipeline step (#465). Every fact carries `coverage`; codecs open a stream; `--as` keys a report by measurement.

#### Added

- A separate inspection package processes bounded uploaded samples in subprocesses, producing
  measured facts. Compressed samples support truncated stream inspection with expansion limits.

#### Fixed

- Preserve available decompressed bytes from truncated gzip samples, including on Python 3.14.
  The truncated FASTQ fixture now reports all 998 complete records; the previous report lost
  its final 20 records to buffered reads.

### mendel-forge

- pegi3s is a real catalogue source (#65), replacing the fixed sample shown as a preview: each
  sync reads the project's `metadata/` from a blobless clone. A tool lists its version, its image
  (`pegi3s/<name>:<version>`), the formats it reads where pegi3s names one, topics from its DIO
  categories, and its source and manual links. What pegi3s does not state (what a tool writes) stays
  empty, and an image pegi3s marks unusable carries `MF0534`. pegi3s ships images, not Nextflow
  modules, so forging one of its tools is refused with `MF0533` until a module can be generated.
- A catalogue sync reads nf-core's history with `git log --no-renames`: in the blobless clone,
  rename detection downloaded blobs, and a first sync took about 90 s instead of about 10 (#450).
- A process draft carries the contract's `does` line, so re-forging a contract keeps it (#500).
- Declared files are read with `yaml_strict`, and nf-core's own `meta.yml` and `environment.yml` with the C safe loader: `parse_module` 19.7 ms → 0.9 ms a module, the same output (#575).
- The forge drafts measurers (#487). A new last step, **Measurers**, proposes a `by: tool`
  parser of one of the tool's outputs, with its tests, and any new measurement. The parser is
  checked with MD0027 and is never run on Mendel's server. A forge test runs it on the tool's real
  output in Wiener, and is green only when it reports a value. Publishing may drop
  `assertion_only` from a measurement the tool now measures.
- An approved new measurement from the vocabulary step is written to the draft layer; it was
  dropped (#490).

- A tool test leaves out a setting the tool can do without (#217).

- Derived facts are drafted as `rules:derive:<fact>` items and assembled into the layer's `rules/derived/<fact>.yml` (#461).
- Forge tests may leave out a port in a shared slot and name the type of their data for an `accepts` input (#464); an `accepts` input round-trips through forging's items.
- `forging.checks` finds a type question's scope, duplicate-type and format mismatches. They are
  advice only; nothing is refused (#452).
- Explicit Family items in Vocabulary let a reviewed new type such as `assembly.fasta` load
  with its new family at Assembly. Constructors and AI drafting use the registry Family schema;
  pending family dependencies reopen affected items when their supplying draft changes (#441).

- Output questions distinguish content states from file formats. New states require a reviewed
  vocabulary extension before assembly; the forge accepts `add_states` proposals (#426).

- `publishing`: places a proven draft in the registry's layout, runs the registry's checks and
  writes the pull request's record, behind `RegistryPublisher`
  ([#366](https://github.com/comeni-project/Comeni-Labs/issues/366)). The catalogue's *in review* and
  *merged, not released* are real.
- A sixth forging piece, Tests, with `build_test_pipeline`, which builds a test directly so routing
  cannot choose another tool, and the narrow `TestRunner` interface
  ([#365](https://github.com/comeni-project/Comeni-Labs/issues/365)).
#### Added

- Forging ([#364](https://github.com/comeni-project/Comeni-Labs/issues/364)): an adaptation's pieces (questions, contract, parameters,
  vocabulary, rules) as items with append-only revisions; the AI (or the registry, on a
  re-forge) proposes and only a person decides; pieces go in order and a change re-opens what
  depends on it. Item values are the registry's own models; replies are checked against the
  registry and `main.nf`; approved items assemble into a draft layer proven with the builder's
  loader and conformance. The flow is declared on `comeni-flow`. Codes `MF0505`–`MF0509`,
  `MF0511`–`MF0512`.
- The new forge's first part ([#362](https://github.com/comeni-project/Comeni-Labs/issues/362)): the `CatalogueSource` interface and
  `NfCoreSource`, which keeps a blobless clone of `nf-core/modules`; a parser that reads
  everything a module declares (`meta.yml`, `environment.yml`, `main.nf`, its nf-tests); topics
  and formats derived from nf-core's keywords, EDAM terms and file patterns; and each module's
  state against a registry, computed on read. The tool-version rule is shared with the
  registry's version check. Codes `MF0500`–`MF0501`.

#### Removed

- The package, its `forge` CLI and its diagnostic codes (`MF0001`–`MF0406`, and the API's
  `MI0100`–`MI0114` except `MI0106`)
  ([#361](https://github.com/comeni-project/Comeni-Labs/issues/361)). The forge is being
  rebuilt from scratch; until then, registry data is written by hand.

### comeni-vendor

- `pin-containers --registry <dir>` pins each contract's container to the digest its tag points
  at now, answering a registry's anonymous token challenge; every image is resolved before any
  file is written (#308).
- `check --upstream` makes one clone per pinned repository and commit, not one per module (#577).
#### Added

- `comeni-vendor add` fetches module source into a registry layer at a pinned commit.
  Offline `check` verifies the recorded digest; `--upstream` checks for upstream movement
  over the network. Laboratory modules with no upstream report unpinned rather than checked.

### wiener-core

- `graph.recorded(state)`: a run's processes as graph nodes, first started first, with the fold's
  counts and no edges, for a run whose artifact is gone (#613).
- `fold` keeps the task counts by the one task an event changed instead of recounting every task, so a replay is linear in events: 10k events 2.1 s → 0.45 s (#565).
- `fold_task` folds one event against a run's facts and the one task it touches, sharing its code with `fold`; `counts_of` turns per-status task counts into `Counts` (#566).
- `series` draws cores used: each task's mean CPU spread over its run (derived), beside cores reserved (#511).

#### Added

- `MEASURED` events, Wiener's own: what a run measured and the values its run-time settings took (`wiener_core.measured`), compared with what the pipeline was built on (#465).

#### Added

- A pure event fold models run state. Ingress admits declared Nextflow fields and drops
  undeclared fields; heartbeat time arrives as an internally constructed event.
- Laboratory-authored strings are identified separately from other structured fields.
  Telemetry mapping stays pure, with export handled outside the package.

### wiener-api

- `/runs/{id}/graph` answers a run whose artifact is gone with the processes its tasks recorded,
  marked `inferred` and without wires, instead of a 404 (#613).
- The `/stream` websocket reads Redis through `redis.asyncio`, not a thread-pool thread held for as long as each socket is open (#593).
- `/runs/{id}`, `/graph` and `/overview` carry an ETag (last event, phase, end, and what else each names) and answer a matching `If-None-Match` with 304, restoring and laying out nothing; the launcher reaps a finished run's process instead of leaving a zombie (#593).
- A run's `pipeline.yml` is read once per artifact, not on every `/graph` and `/overview` poll; the worker launches runs in a thread, off its event loop; the heartbeat beats each run in its own transaction, so one run's row lock or failure no longer holds the others (#568).
- `/runs/{id}/events` reads one page in SQL (`seq > after`, a limit of at most 1,000) instead of every event; the console tail seeks to the last 512 KB of `console.log`; a completed run's measurement check reads one event of that kind (#567).
- `/runs/{id}`, `/graph` and `/overview`, polled every 4 s while a run is live, answer from the projection instead of replaying the run's whole record (#565).
- Ingest reads the run's facts, its task counts (in SQL) and the one task an event describes, instead of every task of the run: per event 13 ms → 0.03 ms of fold CPU at 3.3k tasks (#566). The full state is restored once, at a run's end, when telemetry is on.

- A run's text results are served as plain text, inline, and each listed file says whether a browser can show it (`viewable`).

- Run → Console (#511, #525): Nextflow runs under a pty and its output is kept as `console.log`; a new `wiener-term` service serves it, shells in a run's folder (host-level, behind the Wiener token, refusing another page's Origin), a Commands list, and read-only commands for the assistant that read only inside the run. Run results open sandboxed (`GET /runs/{id}/results/file`).

- The run form composes each table input with a `name` per row, its files and its item facts, and sends it under its own parameter (`input_tables`, #466).

- The run reads which tool each sample went through when it was chosen per sample, and the run page says so (#466).

- The run form has a `unit` column where a sample may span several rows; a fact folded over the study is read as `folded`; key and reference columns are checked as identifiers, a reference may stay blank (#466).

- The run form lists the samplesheet's fact columns; a decided value lists each fact it read and where it came from (#466).

- When a run completes, what its measuring steps published is read into its record, closed to what its `pipeline.yml` declares; `GET /runs/{id}/measured` says whether each estimate was confirmed (#465).

- A stored artifact says which inputs a run may leave empty and the run rules between them, read from its `pipeline.yml` (#460).
- The image pins Nextflow (26.10.2) and installs `nf-weblog@1.2.0`, which the site config loads: Nextflow 26 has no built-in weblog, so no run reported its end (#471).

#### Added

- Run submission, local execution, event ingestion and live updates integrate with the build
  application. Wiener reports its execution and retention settings to the shared settings UI.
- Run deletion removes associated files, event streams and pipeline content. Working files
  expire after completion according to retention settings; launching requires available params.

#### Fixed

- Run claims and event folding are serialized. Queued run parameters are durable in the
  run directory, and lost queued jobs can be requeued.
- Database constraints enforce declared shapes and laboratory ownership of child records.

### dag-core

- Ranks come from one topological pass instead of a relaxation repeated up to once per node; the same ranks, and a cycle still terminates (#590).
#### Added

- Shared pure graph layout supports the build and run canvases.

### frontend

- Dead code removed (#623): the rule preview, the run context menu, and exports nothing used.
- Build's pipeline file offers the kept pipeline as **Zip** and its **Decisions** report (#619).
- `/runs/:id` opens a run under the analysis it records, falling back to the pipeline digest only
  for an older run (#613).
- A run whose pipeline file is gone says so, and its Overview, Steps and Outputs draw the steps its
  tasks recorded, with how far each got, rather than marking a finished run's steps *did not run*
  (#613).
- Run → Outputs lists a sample's result first, then its files in pipeline order, instead of by
  process name (#535).
- The forge's list asks again every fifteen seconds, not five, while its forgings only wait in review (#576).
- The Forge's Part panel clears a refused command's error when another part is picked (#535).
- From the walk of 2026-11-17 (#509, #532, #535): removing a step names the steps that only fed it, which go too; adding a reference guesses its kind from the file name; a left-out sample's files say they are used for nothing; a cut release reads *released* and names who cut it only when known; the machine card's memory is *Most memory one task used*.
- **Settings → Models**: guided connection setup with provider cards, local server detection,
  model discovery before saving and ChatGPT subscription sign-in. Connections are listed with
  their checks.
- **Data**: a folder row opens onto its files, with their sizes and kinds. A file name shows its
  location inside the added folders. Each kind of data has its own table, all in view, with a
  *Pipeline use* column. Folder checkboxes are larger.
- **Run** counts only the samples the pipeline takes, and a step pulses only while its tasks run.
  Outputs offers *Show in folder*, served by the local development server (`/api/local/reveal`,
  same-origin loopback only), and opens only HTML reports in a new tab. Console fits the window.
- **Registry · Tools** is three pinned columns (filters, list, selected tool) that fold at
  narrower widths. A held tool's registered tests run from its card and its page.
- **Forge**: the side panel opens on the Assistant, which shows drafting progress, waiting
  questions with their answer choices and the next piece, and stays scrolled to the latest.

- **Registry, Forge and Settings to the board** (#511, #513). **Registry**: Tools (search, a format flow, the selected tool with its fits and the rules that decide by it), Vocabulary, **Measurers** (one entry a reader: what it reads, the facts it makes, the rules and settings that decide by each, its tests) and Releases. **Forge** (`/forge`): search nf-core with how each match fits your registry, what needs you, and each forging's Tool · Tests · Publish; a forging (`/forge/:id`) draws the tool as a small pipeline with its parts, an inspector a part with the AI's waiting choices under Review, the assistant, its tests and what they cover, and the track to release. **Settings** is a page (`/settings`), its sections in the rail; the `?settings=` overlay is gone. Outputs opens text in the browser and does not offer a binary.

- **The redesigned everyday path** (#511): one frame for an analysis, Data → Build → Run, with the rail holding each page's sub-pages and controls. **Data** picks folders on the page, each saying what its files look like; read, the samples are the page (one tab a kind of data, columns from what its reader measures, a bar per number, amber where flagged), with Check these one row a sample, the references the pipeline reads, the facts across the samples and the changes made (yours and the AI's). **References** offers files from the folders by kind. **Build** draws compact step cards (inputs as circles, outputs as triangles), lays optional inputs out by the tool's rules, explains each setting behind a (?), and fits as the assistant builds. **Run** opens on New run (what it reads, pre-flight checks, what you will get), and a run has Overview (the pipeline as Build draws it, the machine's cores and memory reserved and cores used), Steps, Outputs and Console (Nextflow's terminal, a shell, Commands and the assistant). Native controls follow the theme.

- **Registry → Learned rules** (#462): each proposed rule with the model's reason, its evidence, the engine's check and what it would change; Approve, Reject, and Withdraw for a rule in use.

- The upload takes every sample at once; current answers list each sample with its measurements, filtered, sorted and grouped (#466).

- The samplesheet editor offers each per-sample fact's values, `auto` where the run measures a blank; the run page says where each decided value's facts came from (#466).

- The step card shows a setting decided at run time with every value it can take; the run page shows what the run measured and flags a disagreement (#217, #465).

#### Added

- Forge question cards (#454):
  - one question open at a time;
  - collapsed rows show the answer or the suggestion and the engine's findings;
  - one card per option merges the registry's name, scope and meaning with the AI's reason;
  - the module's evidence and the engine checks sit above the options;
  - the second opinion is labelled as a model's;
  - on a phone the options fold under "N more".

- Forging ([#364](https://github.com/comeni-project/Comeni-Labs/issues/364)): the Forging tab, an adaptation's page (pieces, items with Approve,
  Change and Reject, *Draft with the AI* or *Write it myself*), the chat with the AI's proposal
  cards, and assembling. *Forge* on the catalogue and *Re-forge* on a tool page start one.
- **The Registry tab** ([#362](https://github.com/comeni-project/Comeni-Labs/issues/362)): the module catalogue (board 1) with filters, search,
  sort and *Sync now*, and an imported tool's page (board 2). Forging, tests and releases are
  drawn and disabled until the parts that bring them.
- **What was asked for and is not offered here is said where the goal is checked**
  ([#293](https://github.com/comeni-project/Comeni-Labs/issues/293), Part I.2): a row in *What
  was understood* and on the goal card, in the person's words. The goal names types the way the
  registry does; a question's mechanical line is dropped where its explanation says why, and
  answered lines are no longer cut short ([#306](https://github.com/comeni-project/Comeni-Labs/issues/306)).

- **The build is one conversation** (one builder plan 3,
  [#392](https://github.com/comeni-project/Comeni-Labs/issues/392),
  [#391](https://github.com/comeni-project/Comeni-Labs/issues/391)): the *Step* and *Assistant*
  tabs become one stream beside the canvas, with a step strip above it. The composer never
  locks; messages sent while the engine works wait in line. Each engine question and step offer
  is a message; once you talk past a question it docks above the composer. A step opens over
  the conversation. Describe uses the same frame, *What was understood* where the canvas will be
  and *Start building* in the header. Changes made elsewhere are announced with a link.
- **A build ends with a hand-over** ([#393](https://github.com/comeni-project/Comeni-Labs/issues/393)):
  what was built, how its values were decided (each count opening the pipeline file), what still
  needs you (each opening its step; Run stays locked), and what next. Composed from the
  engine's records; the wrap-up sentence stays under it.
- **The pipeline file, file first** ([#394](https://github.com/comeni-project/Comeni-Labs/issues/394)):
  each value's line carries a mark of how it was decided, any line of a value opens its reason
  beside the file, the counts filter the file, and *Compile it* shows `main.nf` and
  `nextflow.config`. The values table gives way to the marks and the reason.

- **One builder at `/build`** ([#395](https://github.com/comeni-project/Comeni-Labs/issues/395)): every pipeline opens as a conversation and a
  canvas; `?draft=` and a bare `/build` open or start one. The canvas has the manual builder's
  hands — Delete, wiring by dragging between ports, detaching a wire, picking a step for a port,
  zoom buttons — and the name renames in place. A hand edit's reading waits under *From your
  edit* with *Yes* / *No, undo*.

- Goal and build flows show facts, sources, readable questions, step cards, review history
  and model-call usage. Upload cards expose inspection and characterisation status.
- Settings cover appearance, model connections, purpose-specific models, building, running
  and retention. Locked or unavailable settings explain why they cannot be changed.
- Whole-pipeline previews, retained pipeline views, draft/run deletion and retention controls
  expose the corresponding backend operations.

#### Fixed

- The canvas uses a consistent frame for retained and previewed pipelines. Session answers,
  progress and alternative views reflect saved state; duplicate React keys are corrected.

- From the walk of the redesign with a real model
  ([#384](https://github.com/comeni-project/Comeni-Labs/issues/384)–[#390](https://github.com/comeni-project/Comeni-Labs/issues/390)):
  Run stays locked and the build says *built*, not *complete*, while a value needs you, and the
  panel names the step that does; an optional value is asked as optional and says what happens
  if it is left; after *Add it* the panel follows the next offer; a step card leads with what
  the tool does and says nothing twice; a wire passing a column turns in the gap before its
  target; the session canvas draws the minimap; Home and ⌘K open a pipeline in its conversation.
- A rule's value or step is never called *measured* because of its tier: its premise may be one
  you typed. Counts and chips follow what the rule read
  ([#387](https://github.com/comeni-project/Comeni-Labs/issues/387),
  [#397](https://github.com/comeni-project/Comeni-Labs/issues/397); a regression of #268).

#### Changed

- The interface takes the identity shared with Comeni Code: light first with a dark palette
  that follows the system, Lexend for the interface and Geist Mono for data, one meaning per
  colour (done, the main action, measured, needs you, selected/now), rounder controls and a
  raised main button. The animated background field is removed. The rules are in
  `docs/explanation/visual-identity.md`.
- The header carries the product's mark, *Build · Runs*, a jump search over saved pipelines
  and recent runs (⌘K or Ctrl+K from any page), help linking to the documentation, and
  settings. *Registry* returns with the new forge.
- Describing and building follow the engine rather than a chat transcript
  ([#377](https://github.com/comeni-project/Comeni-Labs/issues/377)). Until there is
  something to draw, the builder is a describe page: the sentence, the card waiting for an
  answer, and what was understood. After that, the canvas sits beside a panel with two tabs.
  *Step* holds the plan as a line (decided steps and who settled them, the step on offer and how
  many are to come), the card waiting and changes proposed in conversation. *Assistant* is the
  conversation itself. The canvas brings the offered or selected step into view.
- The pipeline file is a page beside the canvas rather than a drawer
  ([#379](https://github.com/comeni-project/Comeni-Labs/issues/379)). Every value appears
  with how it was decided and why, beside the `pipeline.yml` text, whose open values are
  marked. The page can be filtered to open values only, and the file can be downloaded. The
  header counts the values that need you. The run sheet is laid out as numbered sections
  (*Checked*, *Your files*, *Values still open*), with a summary that holds the run action.
- Home leads with a describe box. Below it, cards say what needs you (each pipeline's open
  values, with *Answer*), what is running and what went wrong; each card is drawn only when it
  has something to show. Your pipelines say in words how their values were decided, and finished
  runs appear under *Results ready*. No owner or *started by* appears
  ([#378](https://github.com/comeni-project/Comeni-Labs/issues/378)).
- The runs board names each run by its pipeline, filters by outcome with tabs, and drops the
  executor and submitter columns, along with the summary tiles and the per-day chart. Each row
  still compares a finished run with its pipeline's usual time. A run opens on its failure:
  the failed task's attempts, each showing its peak against the memory it asked for, sit beside
  what Nextflow reported, as written. The run header has *Console* and *Open the pipeline*
  ([#380](https://github.com/comeni-project/Comeni-Labs/issues/380)).
- The settings overlay's own words (its subtitle, *Esc*, the `.env` note and section counts) are
  in the interface font rather than the data font
  ([#381](https://github.com/comeni-project/Comeni-Labs/issues/381)).
- The screens are redrawn to match the redesign boards
  ([#370](https://github.com/comeni-project/Comeni-Labs/issues/370)). The builder's header says
  where the build is as a chip. The canvas is a framed card with a caption, *Fit* and a legend;
  steps are outlined and count their values (*1 measured · 2 settled*). The plan line colours
  how far the walk has reached and names the steps still to come. The step card offers its tools
  as radio cards with *Add it* and *Why this one?*. Opening a step asks each value that needs you
  as a question, and the answer is saved with your reason. Describe shows the goal as *What was
  understood*, a line per input, output and fact with where each came from. When pacing is set
  to ask, *Start building* also answers how to go through the build. The pipeline file has
  section chips; the run sheet sits in the page with *Your files* first. Home links *All
  results*. A failed run says what its exit code is from the recorded signal, without
  guessing a cause.

#### Removed

- The old forge's screens: the *Registry* tab and every `/forge…` page
  ([#361](https://github.com/comeni-project/Comeni-Labs/issues/361)). Those addresses are now
  unknown pages. A refusal's code is looked up with `mendel explain`.

- The manual builder (`Builder`), its rail, status line, findings panel, wires and draft hook,
  the `/build/living` route, the example opened at a bare `/build`, and the fork's links
  ([#395](https://github.com/comeni-project/Comeni-Labs/issues/395)).

### Repository

#### Added

- `make verify` combines repository checks, real-tool tests and invariant guards;
  `make static` exercises conformance, Nextflow lint and preview. Isolated test databases
  separate destructive fixtures from development data.
- CI runs fast checks on pushes and pull requests, with slow execution checks nightly.
  Database test jobs fail when their required database is unavailable.
- Package release automation, workspace dependency lower bounds, SHA-pinned GitHub Actions
  and Dependabot updates support independent releases.

#### Changed

- Compose documentation identifies service roles and configuration sections. Mendel services
  use `mendel-worker` and `mendel-ai-worker` names alongside `wiener-worker`.
- Documentation is organized into user guidance, reference, design and working notes.
  Build-file comments and command guidance are being simplified without changing behavior.

#### Security

- Static and runtime guards cover pure-package I/O, including indirect process/network calls.
  Egress guards derive payload roots from declared doors and inspect mappings and byte fields.
- Registry loading refuses symlinks. Parameter overrides reject path-shaped values as a
  limited safeguard, not a complete closed-vocabulary solution.

#### Removed

- The separate vendored module tree and unused container configuration files. Registry layers
  now contain source beside contracts; registry-data fixes are tracked in comeni-registry.

## [0.1.0] — 2026-08-03

The deterministic core. A typed goal becomes a runnable Nextflow pipeline with no AI
involved anywhere, and every choice carries a tier.

### Added

**Pipeline construction**

- `mendel build` — goal in, pipeline directory out: `main.nf`, `nextflow.config`,
  `pipeline.yml` and the vendored module tree.
- `mendel profile` — emits a pipeline that measures the input data, plus a `profile.yml`
  recording which contract produces each value.
- Three validation gates: `lint`, `stub` and `test`. The RNA-seq spine passes `stub`
  end to end against real `nf-core` containers.
- `--registry`, repeatable: a laboratory's contracts, rules, vocabularies and measurements
  stack over the public ones, with a `SHADOW` record whenever a layer displaces another.

**The type system**

- Module contracts with semantic `state` overlays — the ~40% `nf-core`'s `meta.yml` does
  not carry, and what routing depends on.
- Closed state vocabularies: a contract naming an undeclared state fails to load.
- Declared measurements — `integer`, `number`, `boolean`, `enum`, and deliberately no
  `string`. A laboratory adds one without a release.
- Ports that accept ordered alternatives, one level of disjunctive normal form.
- `nf_inputs`, declaring the real process call signature, because a contract port is not a
  process argument — five of the ten spine processes differ.

**Resolution**

- The four-tier ladder: structural, convention, data-profiled, ambiguous. Every parameter
  *and* every module choice exits at exactly one tier and carries it forever.
- Tier-3 decision tables, validated against the registry, the vocabulary and the
  measurement declarations at load. A rule that cannot fire refuses to load and says what
  the author can write instead.
- Producer pinning: a rule may choose which module produces a type, citing why.
- Backward-chaining router with cycle exclusion, smallest-surplus ranking, and ties
  recorded as ambiguity rather than settled by a coin flip.

**Guarantees**

- Determinism: the same goal produces byte-identical output, proven across
  `PYTHONHASHSEED` values rather than assumed.
- `tests/test_purity.py` — the three pure packages import no web framework, HTTP client or
  LLM library, enforced against the standard library and dynamic import forms.
- `tests/test_egress.py` — data leaves through four declared doors, each carrying one typed
  payload, with the doors and free-text fields listed literally.
- `tests/test_construction.py` — a `DataProfile` is built in exactly one place, and that
  place validates it.
- Generated PEP 561 type stubs for declared measurements, checked fresh in CI.

### Fixed

- `.gitignore`'s bare `build/` matched `vendor/modules/nf-core/hisat2/build/`, so the
  module every short-read routing decision depends on was never committed.
- Both aligner rules had never once executed. `subject` was an unvalidated free string, no
  contract declared `aligner`, and nothing said so.
- Edges keyed on `type_id` alone handed `featureCounts` a `.bai` index file: valid
  Nextflow, no flag, and invisible to `-stub-run` because stubs never read their inputs.
- `Goal.constraints` was `dict[str, Any]`, so a filesystem path validated, reached
  `main.nf` labelled tier 1 review `none`, and suppressed the tier-4 flag it replaced.
- `needs_review()` scanned only node parameters, so the CLI reported "0 requiring review"
  while an aligner had been chosen alphabetically.
- Generated Groovy literals were unescaped: `it's fine` alone was a syntax error, and a
  crafted value could execute.

[Unreleased]: https://github.com/comeni-project/Comeni-Labs/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/comeni-project/Comeni-Labs/releases/tag/v0.1.0
