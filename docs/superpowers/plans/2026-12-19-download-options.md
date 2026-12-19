# Download Options Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A person chooses what a pipeline download holds, including a wrapper that needs only
Docker, their data, the report, and a finished run's results.

**Architecture:** Each choice is one `DownloadOption` class in an ordered `OPTIONS` tuple, the shape
Wiener's runners and the report's sections have. The route, the README, the zip and the menu loop
over it and name no option. A small streaming zip writer is shared by both services. Mendel gains a
download route beside the unchanged run bundle; Wiener gains a results zip. The browser starts one or both
from a checklist. `run.sh` starts the official Nextflow image, which starts each tool's own image.

**Tech Stack:** Python stdlib `zipfile`, FastAPI `StreamingResponse`, Bash, React, TanStack Query.

**Spec:** `docs/superpowers/specs/2026-12-19-download-options-design.md`

## Global Constraints

- `bundle.of()` and `GET /drafts/{id}/bundle` keep their exact bytes: Wiener identifies a pipeline
  by its content.
- Nextflow image: `nextflow/nextflow:26.10.2@sha256:8faf5c1ca30ed1f50d3802d365f07cf328765eccabcb288c575b87adaf50915d`
  (amd64). Its version equals `NXF_VER` in `Dockerfile`.
- Never set `NXF_USRMAP`: it changes the owner of the host's Docker socket.
- Mendel's API gets no Wiener token.
- **A new option is one class and one `OPTIONS` entry.** Nothing outside `download/options/`
  compares an option's key; the menu draws what the server lists.
- Samples, references and results are unticked by default.
- No absolute path from this machine enters a zip. No file name enters a log or a URL.
- Every local data file passes `inside_roots` (`MI0221`) before the first byte is sent.
- The README keeps "reference material for a laboratory to validate; not a validated clinical test".
- Linux, macOS, and Windows through WSL.

## Review Focus

1. Two samples or references whose files share a name: both are kept, under different names (Task 3).
2. The pipeline unzipped into a folder with a space in its name: `run.sh` still works (Task 2).
3. A data file that shrinks or vanishes during the download: the download breaks, and never
   completes as a valid zip (Task 1).
4. Rootless Docker, or a `DOCKER_HOST` that is not a local socket: `run.sh` stops with a plain
   sentence (Task 2).
5. A downloaded zip unpacked by a tool that drops the executable bit: every printed command uses
   `bash run.sh` (Task 2).

---

### Task 1: The streaming zip writer

**Files:**
- Create: `packages/comeni-core/src/comeni_core/zipstream.py`
- Test: `packages/comeni-core/tests/test_zipstream.py`

**Interfaces:**
- Produces: `Entry(name: str, source: bytes | Path, executable: bool = False)` (frozen dataclass);
  `stream(entries: Iterable[Entry], chunk: int = 1 << 20) -> Iterator[bytes]`;
  `CHECKSUMS = "SHA256SUMS"`.

- [x] **Step 1: Write the failing tests**
  - `test_entries_round_trip`: bytes and a file come back equal; `ZipFile.testzip() is None`.
  - `test_same_entries_same_bytes`: two streams are equal, and every `date_time` is
    `(1980, 1, 1, 0, 0, 0)`.
  - `test_files_are_stored_and_text_is_deflated`: `compress_type` by source type.
  - `test_executable_mode`: `external_attr >> 16` is `0o755` when executable, else `0o644`.
  - `test_checksums_are_last_and_match`: the last name is `SHA256SUMS`; each line is
    `<sha256>  <name>` and matches the entry read back.
  - `test_a_file_that_shrinks_breaks_the_stream`: truncate the file after the first chunk;
    `pytest.raises(OSError)`, and the bytes received so far are not a zip (`is_zipfile` is false).
  - `test_a_repeated_or_climbing_name_is_refused`: a duplicate, `../x` and `/x` raise `ValueError`.
  - `test_memory_does_not_grow_with_the_file`: a 5 GiB sparse file; `tracemalloc` peak below
    32 MiB while draining. Mark it `slow`.
- [x] **Step 2:** `uv run pytest packages/comeni-core/tests/test_zipstream.py -v`. Expected: import error.
- [x] **Step 3: Implement `stream`.** `ZipFile` writes to an unseekable buffer drained after each
  chunk; a `Path` uses `ZIP_STORED` and `force_zip64=True`. Record the size at open and raise
  `OSError` if the bytes read differ. Never yield after an exception.
- [x] **Step 4:** Run again, then with `-m slow`. Expected: PASS.
- [x] **Step 5:** `make guards` (the package stays pure), then commit `feat(core): a zip written as it is sent`.

### Task 2: `run.sh`, the blank samplesheet and the README

**Files:**
- Create: `packages/mendel-compiler/src/mendel_compiler/docker_run.py`
- Modify: `packages/mendel-compiler/src/mendel_compiler/readme.py`, `inputs.py`
- Test: `packages/mendel-compiler/tests/test_docker_run.py`, `test_readme_contents.py`

**Interfaces:**
- Produces: `docker_run.IMAGE: str`; `docker_run.FILENAME = "run.sh"`;
  `docker_run.render(pipeline: Pipeline, *, needs: list[str], bundled: bool) -> str`, where `needs`
  are the entry params the zip does not answer and `bundled` means `params.json` is present;
  `SampleInput.template_files(pipeline) -> dict[str, str]` (`{}` for a direct pipeline,
  `{"samplesheet-template.csv": <header row>}` for a samplesheet);
  `readme.render(pipeline, *, files: Collection[str] = (REPORT,), sections: Sequence[str] = ()) -> str`.
  It mentions `report.html` only when `files` holds it, and puts `sections` (Markdown) before
  "Run its test". It knows no option. `docker_run.readme(pipeline, *, needs, bundled) -> str` is
  the wrapper's section.

- [x] **Step 1: Write the failing tests.** Run the script with a fake `docker` first on `PATH` that
  records its arguments, one per line.
  - `test_the_image_is_the_nextflow_comeni_runs`: `NXF_VER` read from `Dockerfile` is in `IMAGE`,
    and `IMAGE` has `@sha256:`.
  - `test_bash_accepts_it`: `bash -n` exits 0.
  - `test_test_runs_the_public_example`: `run.sh test` passes `-profile test,docker`; for a pipeline
    with no example it exits 1 and says there is no public test.
  - `test_bundled_data_needs_no_arguments`: `-params-file params.json` and `-profile docker` are passed.
  - `test_missing_inputs_are_named`: no arguments and `needs=["fasta", "gtf"]` exits 1, printing
    `--fasta` and `--gtf`.
  - `test_arguments_pass_through_unsplit`: `--title "a b"` arrives as one argument.
  - `test_data_folder_is_mounted_read_only`: `--data DIR` becomes `-v <absolute>:<absolute>:ro` and
    is not passed to Nextflow; a missing folder exits 1.
  - `test_a_folder_with_a_space_works`.
  - `test_no_docker_says_so`: absent command, and a `docker info` that fails, each give their own sentence.
  - `test_a_remote_docker_is_refused`: `DOCKER_HOST=tcp://x` exits 1; rootless Docker (from
    `docker info`) exits 1.
  - `test_the_socket_owner_is_left_alone`: `NXF_USRMAP` is not in the script.
  - `test_the_bundle_readme_is_unchanged`: `render(pipeline)` equals the text before this task
    (`tests/golden/example/README.md`).
  - `test_the_readme_describes_only_what_is_there`: without `report.html` in `files` it is not
    mentioned; a given section appears once, before the test.
  - `test_the_docker_section`: prints `bash run.sh`, says Nextflow and Java are not needed this way,
    and says the script gives admin-level control of Docker.
  - `test_template_is_the_sheet_the_pipeline_reads`: its header equals the test samplesheet's.
- [x] **Step 2:** Run both files. Expected: FAIL.
- [x] **Step 3: Implement.** The script changes to its own folder first. The launch, tried on 2026-12-19:

```bash
docker run --rm --init $TTY -v "$SOCKET:/var/run/docker.sock" -v "$HERE:$HERE" "${MOUNTS[@]}" -w "$HERE" \
  -e RUN_UID="$(id -u)" -e RUN_GID="$(id -g)" -e HOME="$HERE/.comeni" "$IMAGE" \
  bash -c 'chown -R "$RUN_UID:$RUN_GID" /.nextflow && exec setpriv --reuid "$RUN_UID" --regid "$RUN_GID" \
    --groups "$RUN_GID,$(stat -c %g /var/run/docker.sock)" nextflow "$@"' run run . "${ARGS[@]}" --outdir results
```

  `TTY` is `-t` only when stdout is a terminal. `SOCKET` comes from a `unix://` `DOCKER_HOST`, else
  `/var/run/docker.sock`. Keep the script compatible with Bash 3.2 (macOS): no empty-array expansion
  under `set -u`. A person's own `--outdir` replaces the default.
- [x] **Step 4:** Run the tests again. Expected: PASS.
- [x] **Step 5:** Commit `feat(compiler): run a downloaded pipeline with only Docker`.

### Task 3: The analysis's data, made portable

**Files:**
- Create: `packages/mendel-api/src/mendel_api/services/data/portable.py`
- Modify: `services/data/bindings.py` (add `for_draft`), `routes/data.py` (`read_bindings` calls it)
- Test: `packages/mendel-api/tests/data/test_portable.py`

**Interfaces:**
- Consumes: `Entry` (Task 1); `Bindings`; `inside_roots(path, roots) -> Path`.
- Produces: `bindings.for_draft(draft_id: str) -> tuple[Pipeline | None, Bindings]`;
  `portable.Placed(entries: list[Entry], answers: dict[str, str], count: int, refused: str | None)`,
  where `answers` maps a param to its relative path;
  `portable.samples(pipeline: Pipeline | None, bound: Bindings, roots: list[Path]) -> Placed`, whose
  entries include `data/samplesheet.csv`; `portable.references(...) -> Placed`, the same arguments.

- [x] **Step 1: Write the failing tests**
  - `test_sheet_and_answers_name_files_relatively`: cells are `data/samples/<name>`,
    `answers["input"] == "data/samplesheet.csv"`, references are `data/references/<name>`; the root's
    path appears in no text entry.
  - `test_same_named_files_are_both_kept`: two `reads_R1.fastq.gz` from different folders become
    `reads_R1.fastq.gz` and `<sample>_reads_R1.fastq.gz`, each with its own content. Two references
    use the param's name as the prefix.
  - `test_one_file_used_twice_is_stored_once`.
  - `test_references_alone`: no samplesheet, and `answers` omits `input`.
  - `test_refusals`: each gives a `refused` sentence: something `missing` (its `why`), an `s3://`
    or `az://` cell, a direct pipeline ("rebuild the pipeline to include its data"), a link that
    leaves the roots, and nothing kept.
  - `test_optional_inputs_left_empty_stay_empty`.
- [x] **Step 2:** Run. Expected: FAIL.
- [x] **Step 3: Implement**, moving the body of `read_bindings` into `for_draft` unchanged.
- [x] **Step 4:** Run it with `packages/mendel-api/tests/data` against the test databases. Expected: PASS.
- [x] **Step 5:** Commit `feat(mendel): an analysis's data by relative path`.

### Task 4: Download options, and the routes over them

**Files:**
- Create: `packages/mendel-api/src/mendel_api/services/download/` with `base.py` (the class and
  its types), `assemble.py` (listing and building), and `options/`: `__init__.py` (`OPTIONS`),
  `pipeline.py`, `docker.py`, `data.py`, `report.py`
- Modify: `services/bundle.py` (extract the entries `archive` writes), `routes/build.py`
- Test: `packages/mendel-api/tests/pipelines/test_download.py`, `test_download_options.py`

**Interfaces:**
- Consumes: Tasks 1 to 3.
- Produces, in `base.py`:

```python
@dataclass(frozen=True)
class Offer:
    """What an option would add to this download, or why it cannot."""
    detail: str = ""            # "12 samples, 24 files"
    bytes: int = 0              # 0: too small to show
    refused: str | None = None

class Subject:
    """One kept pipeline: draft_id, pipeline, text, modules, and its data (read once, when asked)."""

@dataclass(frozen=True)
class Context:
    """What every chosen option together settles, before any builds."""
    answers: dict[str, str]     # param -> relative path
    needs: list[str]            # entry params nothing answers

class DownloadOption(ABC):
    key: ClassVar[str]
    label: ClassVar[str]
    about: ClassVar[str]
    default: ClassVar[bool] = False
    requires: ClassVar[str | None] = None    # another option's key
    notice: ClassVar[str] = ""               # shown while ticked

    def offer(self, subject: Subject) -> Offer: ...            # default: Offer()
    def answers(self, subject: Subject) -> dict[str, str]: ... # default: {}
    @abstractmethod
    def entries(self, subject: Subject, context: Context) -> list[Entry]: ...
    def readme(self, subject: Subject, context: Context) -> str: ...   # default: ""
```

  `OPTIONS: tuple[DownloadOption, ...]`, in menu order:

| Class | key | default | requires | adds |
|---|---|---|---|---|
| `PipelineOption` | `pipeline` | yes | | the bundle's files but the report and README; the blank samplesheet |
| `DockerOption` | `docker` | yes | `pipeline` | `run.sh` |
| `SamplesOption` | `samples` | no | `pipeline` | sample files, samplesheet, the `input` answer |
| `ReferencesOption` | `references` | no | `pipeline` | reference files and their answers |
| `ReportOption` | `report` | yes | | `report.html` |
| `MarkdownReportOption(ReportOption)` | `report_md` | no | | `report.md` |

  In `assemble.py`: `listing(subject) -> list[DownloadOptionView]` and
  `build(subject, keys: list[str] | None) -> list[Entry]` (`None` means the defaults). `build` checks
  the keys, gathers `answers`, makes the `Context`, gathers `entries`, then adds what belongs to no
  single option: `params.json` when there are answers, and, when the zip holds `main.nf`,
  `README.md` from the file names and each option's `readme`.

  Routes: `GET /pipeline/drafts/{draft_id}/download?include=<key>&include=<key>`
  (`downloadPipeline`) and `GET /pipeline/drafts/{draft_id}/download/options`
  (`readDownloadOptions`), a list of `DownloadOptionView`: the class's fields plus its offer.

- [x] **Step 1: Write the failing tests.** In `test_download_options.py`:
  - `test_a_new_option_needs_only_its_class`: a class defined in the test and added to `OPTIONS`
    shows in the options route, its file is in the zip, and its section is in the README.
  - `test_options_are_well_formed`: keys are unique; `requires` names an earlier option; a default
    option requires only default options.
  - `test_only_options_know_their_keys`: no option's key is compared or listed as a string in
    `assemble.py`, `readme.py` or the route.

  In `test_download.py`:
  - `test_the_run_bundle_is_unchanged`: the sha256 of `bundle.of(kept)`, recorded **before** any
    edit in this task, is equal after it.
  - `test_defaults`: the bundle's names plus `run.sh`, `samplesheet-template.csv` and `SHA256SUMS`;
    nothing under `data/`, no `params.json`.
  - `test_report_only`: exactly `report.html` and `SHA256SUMS`.
  - `test_data_travels_whole`: each data entry's sha256 equals its source's; `params.json` merges
    the samples' and the references' answers.
  - `test_docker_names_what_is_left`: samples without references, and `run.sh` asks for the rest.
  - `test_422_before_any_byte`: an unknown key, an option without the one it requires, and refused
    data (with its sentence).
  - `test_nothing_kept_is_404` for both routes.
- [x] **Step 2:** Run. Expected: FAIL.
- [x] **Step 3: Implement.** Build the whole entry list, then return
  `StreamingResponse(stream(entries), media_type="application/zip")` with
  `Content-Disposition: attachment; filename="pipeline-<first 8 of id>.zip"` and
  `X-Accel-Buffering: no`.
- [x] **Step 4:** Run `packages/mendel-api/tests/pipelines` and `make guards`. Expected: PASS.
- [x] **Step 5:** `make client`; commit `feat(mendel): download options, one class each`.

### Task 5: Wiener's results zip

**Files:**
- Create: `packages/wiener-api/src/wiener_api/services/results_zip.py`
- Modify: `packages/wiener-api/src/wiener_api/routes/runs.py`
- Test: `packages/wiener-api/tests/test_results_zip.py`

**Interfaces:**
- Consumes: `stream`, `Entry` (Task 1); `launcher.results_dir`; the body of `run_report`.
- Produces: `GET /api/runs/{run_id}/results.zip` (`downloadResults`); `ResultsOut.bytes: int = 0`,
  the size of every published file, not of the page.

- [x] **Step 1: Write the failing tests**
  - `test_it_holds_every_published_file_and_the_report`: `results/<process>/<name>`, `report.html`
    and `SHA256SUMS`; more than 200 files are all there.
  - `test_a_link_out_of_the_results_is_left_out`.
  - `test_a_live_run_is_409`; `test_nothing_published_is_404`; `test_another_labs_run_is_404`.
  - `test_an_unreadable_pipeline_still_gives_results`: no `report.html`, still 200.
  - `test_results_say_their_total_size`.
- [x] **Step 2:** Run. Expected: FAIL.
- [x] **Step 3: Implement**, with the filename `results-<first 8 of run id>.zip` and the headers of Task 4.
- [x] **Step 4:** Run the file, `test_results_route.py`, `test_run_report.py` and `test_tenancy.py`. Expected: PASS.
- [x] **Step 5:** `make client`; commit `feat(wiener): a finished run's results as a zip`.

### Task 6: The Download menu

**Files:**
- Create: `frontend/src/build/living/DownloadMenu.tsx`, `DownloadMenu.test.tsx`
- Modify: `frontend/src/build/living/PipelineFile.tsx`, `PipelineFile.test.tsx`

**Interfaces:**
- Consumes: `readDownloadOptions`; `useAnalysisRuns(draftId)`; `TERMINAL`.
- Produces: `DownloadMenu({ draftId, onFile }: { draftId: string; onFile: () => void })`, where
  `onFile` is today's `pipeline.yml` download.

- [x] **Step 1: Write the failing tests**
  - The rows are the server's, in its order: an option the menu has never heard of is drawn with
    its label, detail, size, notice and default, and is sent when ticked.
  - Defaults: Pipeline, Run with only Docker and Report are ticked; the other four are not.
  - Unticking an option disables and unticks those that require it; ticking it again restores the
    ones that are on by default.
  - A refused data choice is disabled and shows its sentence.
  - A notice shows only while its option is ticked; Samples' is "Includes your sample names and files.
    Share it only with people who may have them."
  - The total adds the ticked sizes. Nothing ticked disables Download.
  - Results lists finished runs only, newest succeeded first, and marks a run whose
    `pipeline_digest` differs "earlier version"; with none it is disabled: "No finished run yet".
  - Download clicks the Mendel link with the chosen queries, and the results link only when ticked;
    with only Results ticked, the Mendel link is not clicked.
  - Escape closes the menu and returns focus. Before the pipeline is kept, the plain
    `pipeline.yml` Download stays as it is.
- [x] **Step 2:** `cd frontend && npx vitest run src/build/living`. Expected: FAIL.
- [x] **Step 3: Implement** in place of Zip, Report and Download for a kept pipeline. Results is the one
  row written by hand: it is Wiener's, with a run to pick. Use native
  links, never `fetch`, so a large file never sits in browser memory. The menu's foot has
  **Open the report** and **Just pipeline.yml**.
- [x] **Step 4:** Run again, then `npx tsc -b`. Expected: PASS.
- [x] **Step 5:** Look at it in a browser at 1440 and 390 px wide, with data, with refused data and
  with no run. Check that the browser accepts two downloads from one click. Fix what is wrong.
- [x] **Step 6:** Commit `feat(frontend): choose what a download holds`.

### Task 7: Documentation and the real walk

**Files:**
- Modify: `docs/how-to/pipelines/build.md`, `docs/how-to/pipelines/add-your-data.md`,
  `docs/explanation/invariants.md`, `CLAUDE.md`, `CHANGELOG.md`
- Test: `packages/mendel-compiler/tests/test_docker_run_built.py` (`slow`)

- [x] **Step 1:** Narrow the "never copied" rule in the three places that state it: Comeni never
  copies data into itself; a download the person asked for may carry it.
- [x] **Step 2:** In `build.md`, describe the choices, `bash run.sh`, `bash run.sh test`, `--data`,
  `sha256sum -c SHA256SUMS`, the Docker access it needs, and emulation on Apple silicon.
- [x] **Step 3:** Write the slow test: a small pipeline's zip is unpacked into a folder with a space
  in its name and `bash run.sh` runs with a `PATH` that has no `nextflow` or `java`; the results
  belong to the calling user, and `/var/run/docker.sock` has the same owner and mode afterwards.
- [x] **Step 4: Walk it.** With `make dev`, download a real kept pipeline twice: run its public test
  from one, and its bundled samples and references from the other, both without Nextflow or Java on
  `PATH`. Then download a finished run's results and check `SHA256SUMS`. Record what happened here.
- [x] **Step 5:** `make check`, then `make verify`. Expected: PASS.
- [x] **Step 6:** Commit `docs: choosing what a download holds`.

## Deviations

- **Download is offered whenever the pipeline builds**, and the options route is a `POST` that keeps
  the pipeline when it is new or changed. The page knew only what was kept since it loaded, so a
  kept pipeline that had already run showed no menu; the old Zip had the same defect (browser walk).
  One that is as it was kept is not written again.
- **`run.sh` caps each step at the memory and processors Docker has.** Without it the first real run
  stopped: HISAT2 asks for 72 GB and the machine has 31. Wiener does the same for its own runs.
- **`run.sh` refuses a folder whose path has a space or a special character**, where the plan said
  it should work: Nextflow does not quote that path for a module's own program. It also names the
  `--data` to add for a file the container cannot see, and refuses `--outdir` outside the folder.
- `comeni-core`'s purity allowlist gained `io` and `zipfile`, with the reason beside them.
- The run bundle's bytes were compared by hand, before and after, for two pipelines. The lasting test
  checks its names: its report names the Comeni version, so a pinned hash would break each release.
- The script is a template file; the download routes have their own file; `readResults` no longer
  lists a link that leads out of the results folder, which could not be opened anyway.
- `make verify` was not run: this machine has no Nextflow. `make check`, the guards and this
  plan's own slow tests passed. Emission is unchanged.
- The final review was the author's own, not a fresh reader's.

## The walk, 2026-12-19

The yeast RAP1 analysis, with no Nextflow or Java on `PATH`. Its public test ran all 10 steps. Its
bundled data (5 samples, 2 references) ran all 34 tasks and made the same 109 files as Comeni's own
run, with identical counts. Files belonged to the caller, and the Docker socket was unchanged. One
click in Chrome gave both zips, and every checksum matched.

## Open: a production install

- Mendel has no accounts, so whoever can reach a production install's address can download the
  samples of any analysis on it.
- There, the browser holds Wiener's token and a plain link cannot send it, so the results zip is
  refused (401). Opening a run's report or one of its files has the same defect today.
