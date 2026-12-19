# Download options: design

**Status:** built (deviations are in the plan); approved with three additions (run results, a blank samplesheet, checksums), 2026-12-19. Stacked on the pipeline report (PR #669). Follows #619.

## Intent

A PI or colleague receives a pipeline they can run with Docker and nothing else installed. The
person downloading chooses what goes in: the pipeline, the Docker wrapper, the report, the data.

## Goals

- One **Download** menu on the pipeline file page, replacing Zip and Report, once the pipeline
  is kept.
- With the wrapper and the data ticked, the recipient unzips and types `bash run.sh`.
- The README describes only what the zip holds.

## Non-goals

- One image holding every tool; images saved for offline use; a Singularity `run.sh`; RO-Crate.
- Bundling samples held in cloud storage.

## What a person sees

```
Download
[x] Pipeline             Nextflow, tool modules, pipeline.yml, README
  [x] Run with only Docker   adds run.sh; no Nextflow or Java needed
  Data
  [ ] Samples            12 samples, 24 files · 38.2 GB
  [ ] References         2 files · 4.1 GB
[x] Report               web page, prints to PDF
[ ] Report as Markdown
[ ] Results from a run  [ Run 3 · succeeded · 12 Dec v ]   214 files · 1.8 GB
Includes your sample names and files. Share it only with people who may have them.
About 42.3 GB                                   [ Download ]
Open the report · Just pipeline.yml
```

(Drawn with the data warning, which appears only when Samples is ticked.)

- Data starts unticked: it can be very large, and it can be patient data.
- Unticking Pipeline disables the wrapper and the data. Nothing ticked disables Download.
- A data row that cannot be included is disabled and says why: nothing chosen, files in cloud
  storage, a file missing, or a saved pipeline that does not read a samplesheet.

## Approaches

**Choosing the contents.** A checklist (chosen by the operator), ready-made packages (people guess
what each holds), or a download per piece (the recipient reassembles them).

**Needing only Docker.** Nextflow in a container that starts each tool's own image (chosen), or one
image per pipeline (large, a build each, and no longer the recorded images).

**Carrying the data.** Stream it into the same zip (proposed: one file to hand over, nothing copied
on the server), or have a script fetch it (the recipient cannot reach this machine's files).

## How it works

- **The run bundle is untouched.** `GET /drafts/{id}/bundle` feeds Wiener, which identifies a
  pipeline by its content. Choices live on a new download route that reuses the same pieces, and a
  second route reports what is available, with counts and sizes.
- **Each choice is one class.** A `DownloadOption` says its label, default, the option it requires,
  its warning, what it would add here (or why it cannot), its files, the inputs they answer and its
  README section. The route, zip, README and menu loop over an ordered list and name none of them,
  so a new choice is one class and one entry (the shape of Wiener's runners). Results is the
  exception: another service owns it and the person picks a run, so the menu draws it by hand. A
  second such source would be the time to generalise.
- **Data** comes from the bindings a run uses. Files go under `data/samples/` and
  `data/references/`; `data/samplesheet.csv` and `params.json` name them by relative path, so no
  path from this machine is included. Two files with one name are kept apart.
- **Data is offered when it answers the pipeline**: the same test a run passes before it is sent.
  Samples and references can then be ticked separately; `run.sh` and the README name any input
  left to give.
- **Results are a second zip**, `results-<run>.zip`, started by the same click. They belong to
  Wiener, and Mendel's API holds no Wiener token because that token permits running code (a guard
  enforces it). It holds the published files and that run's report. Only a finished run is offered,
  and a run of an earlier version of the pipeline says so.
- **Always included**: `samplesheet-template.csv` (the header row, for a samplesheet pipeline) and,
  in both zips, `SHA256SUMS`, checked with `sha256sum -c SHA256SUMS`.
- **Streaming.** The zip is written as it is sent, with zip64, and data files uncompressed (most
  are already gzipped). Every file is resolved under the data roots (`MI0221`) and checked before
  the first byte. A file that fails midway breaks the download; it never yields a valid short zip.
- **`run.sh`** starts the official `nextflow/nextflow` image at the version Wiener pins (26.10.2),
  by digest, with `-profile docker`. It mounts the pipeline folder at the same absolute path, plus
  any `--data DIR`, and the Docker socket. It starts as root
  only to drop to the calling user, so results are theirs; the image's own `NXF_USRMAP` is not used,
  because it changes the owner of the machine's Docker socket (tried 2026-12-19). It
  runs from the pipeline folder. Other arguments pass to Nextflow. With `params.json` present and
  no arguments, it runs the bundled data. `run.sh test` runs the public test.
- It checks first that Docker is installed and running, and says so plainly if not.

## Constraints

- **A rule is narrowed** (operator, 2026-12-19). "A person's files are read where they are, never
  copied" exists so Comeni does not waste time and disk copying data into itself. That stands. A
  download the person asked for, with the data ticked, is outside it: nothing is copied on the
  server, and no data reaches a model. `invariants.md`, `add-your-data.md` and `CLAUDE.md` say so.
- The Docker socket gives the Nextflow container admin-level control of the machine. The README
  says this. Where it is forbidden, the pipeline still runs with Nextflow and Singularity.
- The Nextflow image is published for amd64 only; on Apple silicon it runs emulated.
- Linux, macOS, and Windows through WSL.
- The README keeps saying the tools are for a laboratory to validate.

## Done when

- The run bundle's bytes are unchanged, by test.
- Each choice, and each disabled reason, is tested; an included data file matches its source by
  sha256, and no path from this machine appears in the zip.
- A large sparse file streams without the API's memory growing with it.
- A real download runs its public test, and another runs its bundled data, through `run.sh` with
  Nextflow and Java unavailable.
- The menu is checked in a browser at desktop and phone widths.

## Left to the builder

Wording, and layout within the menu.
