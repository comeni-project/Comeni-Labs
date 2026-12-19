# Pipeline report Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One self-contained HTML (and Markdown) report per pipeline, for a reader who is not in
informatics: heads-ups, what you gave us, what we did, our choices, tools, methods, references,
how to run it again; plus "how the run went" after a run.

**Architecture:** `pipeline.yml` gains a descriptive `about` block (tool notes, registry release
and signature, goal words) so it alone feeds the report. A new pure package `comeni-report`
builds typed facts → section models (one class per section) → HTML/Markdown renderers. Mendel
serves it for a kept draft and puts it in the bundle; Wiener serves it for a run.

**Tech Stack:** Python 3.12, pydantic 2, Jinja2 (autoescape), dag-core layout, FastAPI, React.

**Spec:** `docs/superpowers/specs/2026-12-18-pipeline-report-design.md`

## Global Constraints

- `comeni-report` is pure: no network, no clock, no reads outside its package data; it may import
  only `comeni_core`, `wiener_core`, `dag_core`, `pydantic`, `jinja2`, `markupsafe` and stdlib.
- Same inputs → same bytes. Every collection sorted before it is stored. Date made
  (`made_on`) and Comeni version (`comeni_version`) are inputs, never read inside the package.
- No reader-facing text may contain: `tier`, `digest`, `contract`, `layer`, `IR`, `port`, a
  diagnostic code (`[A-Z]{2}\d{4}`), `ValueSource`/enum values, or a `sha256:` string.
- No sample name, path or file content anywhere in the report.
- Every sentence is a fixed pattern filled from recorded facts; model text appears only as a
  quoted recorded reason.
- Closing text, verbatim (from `mendel_compiler.report.FOOTER`): "Curated tools are reference
  material for a laboratory to validate. This pipeline is not a validated clinical test."
- Comeni is cited as software: "Comeni, version {comeni_version} (software).
  https://github.com/comeni-project/Comeni-Labs".
- Who-words are the existing `SOURCE_WORDS`, `IN_THE_RUN`, `NOBODY` from
  `mendel_compiler/report.py`; tier words are `TIER_VOCABULARY`. Move them, do not rewrite them.
- `SCHEMA_VERSION` 10 → 11; `about` is optional (`None`, excluded when absent).

## Review Focus

1. A migrated v10 pipeline has no `about`: the report must still build, with a heads-up
   "Tool details were not recorded for this pipeline; build it again to include them", and
   omit tool descriptions, methods citations and references (Comeni's own stays). — Task 5.
2. A pipeline with no AI choices, no tier-4 decisions and no person choices: empty sections
   vanish and table numbers stay consecutive (no "Table 3" after "Table 1"). — Task 4.
3. Recorded reasons containing `<script>`, `&`, or Markdown pipes render escaped in both
   formats. — Task 5.
4. A run that failed before any task (empty overview rows) renders "How the run went" with
   "No step started" rather than a crash or a missing section. — Task 7.
5. A step whose tool has no `tool.yml` entry (no note in `about`): its step paragraph says
   "No description is recorded for this tool" and it is left out of references. — Task 4.

---

### Task 1: `about` in `pipeline.yml`

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/artifact/pipeline.py` (models, `SCHEMA_VERSION`)
- Create: `packages/comeni-core/src/comeni_core/artifact/about.py`
- Create: `packages/mendel-api/migrations/versions/<rev>_pipeline_version_11.py` (copy the
  shape of `f3a8c1d6e290_pipeline_version_10.py`: version moved 10 → 11, nothing else)
- Modify: fixtures pinned at `version: 10` (`git grep -l "version: 10"` and `"version": 10`),
  except `tests/fixtures/pipeline-v11/` which stays as the old-version fixture
- Test: `packages/comeni-core/tests/artifact/test_about.py` (create the folder if absent; follow
  where comeni-core's artifact tests already live)

**Interfaces:**
- Produces:
  - `ToolNote(id: str, name: str, description: str, homepage: str | None, cite: str | None)`
  - `RegistryNote(release: str | None, signature: str)` — `release` is the tag in use (`None` for
    a local registry checkout); `signature` is `"verified"`, `"unsigned"`, `"untrusted: …"` or
    `"not applicable"` (no release).
  - `About(tools: list[ToolNote], registry: RegistryNote, goal: list[str])`, frozen,
    `extra="forbid"`; `tools` sorted by `id`.
  - `Pipeline.about: About | None = None`, excluded when `None`.
  - `about_of(pipeline: Pipeline, tools: ToolCatalogue, vocab: Vocabulary,
    registry: RegistryNote) -> About` in `about.py`. Tool key per step is
    `"/".join(contract_id.split("@", 1)[0].split("/")[:2])` (same as `mendel_authoring.brief.tool_of`;
    put it in `about.py` as `tool_of` and make `brief.tool_of` import it). `goal`: for each
    `pipeline.intent.want` type, `TypeDeclaration.name or explain or id`, in `want` order.

- [x] **Step 1: Write the failing tests**

```python
def test_about_lists_each_used_tool_once_sorted(rnaseq_pipeline, tools, vocab):
    about = about_of(rnaseq_pipeline, tools, vocab, RegistryNote(release="v0.9.1", signature="verified"))
    ids = [t.id for t in about.tools]
    assert ids and ids == sorted(set(ids))
    assert "nf-core/samtools" in ids
    assert about.registry.signature == "verified"

def test_pipeline_without_about_round_trips_without_the_key(rnaseq_pipeline):
    assert "about" not in rnaseq_pipeline.model_dump(mode="json")

def test_pipeline_with_about_round_trips(rnaseq_pipeline, tools, vocab):
    with_about = rnaseq_pipeline.model_copy(update={"about": about_of(...)})
    assert Pipeline.model_validate(with_about.model_dump(mode="json")) == with_about

def test_version_10_is_refused_with_the_upgrade_message():  # existing behaviour, new number
    ...  # load tests/fixtures/pipeline-v11/pipeline.yml → refused, message names 11

def test_migration_moves_10_to_11_only():
    assert upgrade_blueprint_10_to_11({"pipeline": {"version": 10, "steps": []}}) == \
        {"pipeline": {"version": 11, "steps": []}}
```

Fixtures `tools`/`vocab` come from the registry stack the existing comeni-core/emit tests use
(`mendel_resolver.layers` stack over `registry/`); `rnaseq_pipeline` from
`tests/fixtures/pipeline/rnaseq-spine.yml`.

- [x] **Step 2: Run, expect FAIL** — `uv run pytest packages/comeni-core/tests/artifact/test_about.py -q` → ImportError on `about`.
- [x] **Step 3: Implement** the models, `about_of`, `SCHEMA_VERSION = 11`, migration, fixture bumps.
- [x] **Step 4: Run** `make test` → all pass (fixture bumps are what this catches).
- [x] **Step 5: Commit** `feat(core): pipeline.yml carries an about block for the report (schema 11)`

### Task 2: Mendel writes `about` when it keeps a pipeline

**Files:**
- Modify: `packages/mendel-api/src/mendel_api/services/drafts.py` (`_materialised`)
- Modify: `packages/mendel-compiler/src/mendel_compiler/orchestrate.py` (the `mendel build` path)
- Test: `packages/mendel-api/tests/pipelines/test_drafts.py`, `tests/emit/` or the compiler's
  build test that already writes a `pipeline.yml`

**Interfaces:**
- Consumes: `about_of`, `RegistryNote` (Task 1); `stack.tools` (`mendel_resolver.layers`);
  `registry_releases.status()` (`using`, `signature`).
- Produces: every kept `pipeline.yml` and every `mendel build` output has `about`.
  Mendel API: `RegistryNote(release=status.using, signature=status.signature or "not applicable")`.
  Compiler CLI: `RegistryNote(release=None, signature="not applicable")`.

- [x] **Step 1: Failing tests:** keeping a draft writes a `pipeline.yml` whose `about.tools` is
  non-empty and whose `about.registry.release` equals the followed tag (monkeypatch `status()`);
  `mendel build` of `examples/rnaseq.yml` writes `about` with `signature == "not applicable"`.
- [x] **Step 2: Run, expect FAIL** (no `about`).
- [x] **Step 3: Implement:** `pipeline.model_copy(update={"about": about_of(...)})` right after
  `Pipeline.of` at both sites. The preview in `services/build.py` is not saved; leave it.
- [x] **Step 4: Run** the two tests and `make test`.
- [x] **Step 5: Commit** `feat: kept pipelines record their tools and registry release`

### Task 3: `comeni-report` package and its facts

**Files:**
- Create: `packages/comeni-report/{pyproject.toml,README.md,LICENSE,architecture.yml}` (copy
  `dag-core`'s shape; deps `comeni-core`, `wiener-core`, `dag-core`, `jinja2>=3.1`)
- Create: `packages/comeni-report/src/comeni_report/{__init__.py,facts.py,wording.py}`
- Modify: root `pyproject.toml` (workspace dependency + source), pytest testpaths,
  `tests/support/purity.py` (pure set + allowed imports per Global Constraints), `uv lock`,
  CLAUDE.md source map row ("The pipeline report: facts, sections, renderers | packages/comeni-report/")
- Test: `packages/comeni-report/tests/test_facts.py`

**Interfaces:**
- Produces (all frozen pydantic):
  - `RunFacts(phase: str, started_ms: int | None, ended_ms: int | None, rows: list[ProcessRow])`
  - `ReportInputs(pipeline: Pipeline, name: str, comeni_version: str, made_on: date | None,
    run: RunFacts | None = None)`
  - `DecisionFact(step: str, what: str, value: str, who: str, group: str, reason: str,
    overrode: str | None, checked: bool, premise_note: str | None)` — `group` ∈ the six spec
    groups: "Forced by your inputs", "Standard practice", "Measured from your data", "You chose",
    "The AI suggested — please check", "Still undecided"; plus `IN_THE_RUN` for at-run settings.
  - `StepFact(id: str, tool: str, description: str | None, container: str | None)`
  - `ReportFacts(title, name, made_on, comeni_version, steps: list[StepFact],
    decisions: list[DecisionFact], tools: list[ToolNote], registry: RegistryNote | None,
    goal: list[str], inputs: list[tuple[str, str]], run: RunFacts | None, has_about: bool)` —
    `inputs` is (plain label, value) pairs from `pipeline.facts` (layout, read length, organism,
    reference) and the number of sample-sheet columns; never a sample name.
  - `facts_of(inputs: ReportInputs) -> ReportFacts`
  - `wording.py`: `SOURCE_WORDS`, `IN_THE_RUN`, `IN_THE_RUN_WHAT`, `NOBODY`, `FOOTER` moved from
    `mendel_compiler/report.py`; `GLOSSARY: dict[str, str]` (paired-end, single-end, container,
    cached, sample sheet); `plain(term: str) -> str`.
- Reuse `mendel_compiler/report.py`'s `_who`, `_value`, `_choice`, `_decisions` logic as the
  starting point for `DecisionFact` (move, then adapt).

- [x] **Step 1: Failing tests:** `facts_of` on the rnaseq fixture with `about` gives decisions
  sorted by step order then `what`; every AI choice with `AiChoice.reviewed=True` has
  `checked=True`; a `Why.overrode` decision has `overrode` set; `facts_of` twice gives equal
  objects; `has_about` is False on a pipeline without `about`.
- [x] **Step 2: Run, expect FAIL.**
- [x] **Step 3: Implement** package, wiring, purity entry.
- [x] **Step 4: Run** `uv run pytest packages/comeni-report -q` and `make guards`.
- [x] **Step 5: Commit** `feat(report): comeni-report package and report facts`

### Task 4: Sections

**Files:**
- Create: `packages/comeni-report/src/comeni_report/sections/{__init__.py,base.py,heads_up.py,
  inputs.py,steps.py,choices.py,changes.py,settings.py,tools.py,run.py,methods.py,
  references.py,rerun.py,closing.py}`
- Test: `packages/comeni-report/tests/test_sections.py`

**Interfaces:**
- Produces:
  - `Cell = Text | Link | Code | Badge` (pydantic, discriminated by `kind`)
  - `Table(caption: str, number: int, head: list[str], rows: list[list[Cell]])`
  - `Figure(caption: str, number: int, svg: str)`
  - `SectionModel(key: str, heading: str, paragraphs: list[str], tables: list[Table],
    figures: list[Figure], items: list[str])` — `items` is a bullet list (heads-ups).
  - `Numbering` with `table() -> int`, `figure() -> int`, counting from 1.
  - `class Section(Protocol): key: str; def build(self, facts, numbers) -> SectionModel | None`
  - `SECTIONS: tuple[Section, ...]` in spec order: heads_up, inputs, steps, choices, changes,
    settings, tools, run, methods, references, rerun, closing.
- Fixed patterns pinned here (exact copy):
  - Heads-up AI: "{n} choice(s) were made by the AI and not yet checked. See Our choices."
  - Heads-up undecided: "{n} choice(s) still need your decision."
  - Heads-up no about: "Tool details were not recorded for this pipeline; build it again to include them."
  - Heads-up signature (anything but verified / not applicable): "The registry release was not verified as signed: {signature}."
  - Heads-up unverified source: "{tool}: its source could not be checked against its description."
    (from `pipeline.registry.unverified`)
  - Heads-up premise: "{what} rests on a fact that was {model-read|not measured|measured from part of the data}."
  - Step with no note: "No description is recorded for this tool."
  - Settings: list settings whose `why` is not (`tier == CONVENTION` and `source == RESOLVER`);
    then "{k} other settings keep their standard values."
  - Methods: "This pipeline was built with Comeni {v} [{c}]{ from registry release R [r]}. In
    order, it runs: {Tool} [i], {Tool} [j], … ." followed by "Every choice, who made it and why,
    is listed in this report."
  - Steps figure: `wiener_core.graph.graph_of(pipeline)` → `dag_core.layout.of(graph)` → inline
    SVG of boxes and arrows (labels = tool names), drawn in `steps.py`.

- [x] **Step 1: Failing tests:** each section returns `None` on a pipeline where it has nothing
  to say (no AI choices → no AI heads-up line; no person choices → `changes` is `None`; no run →
  `run` is `None`); with `changes` and `run` absent, table numbers in the built list are
  consecutive (Review Focus 2); a step with no `ToolNote` gets the no-description sentence and
  is absent from `references` (Review Focus 5); methods numbering matches references numbering.
- [x] **Step 2: Run, expect FAIL.**
- [x] **Step 3: Implement** one class per file; `build_sections(facts) -> list[SectionModel]`
  in `sections/__init__.py` runs `SECTIONS` with one `Numbering`.
- [x] **Step 4: Run** `uv run pytest packages/comeni-report -q`.
- [x] **Step 5: Commit** `feat(report): one class per report section`

### Task 5: Renderers and `build_report`

**Files:**
- Create: `packages/comeni-report/src/comeni_report/render/{__init__.py,html.py,markdown.py}`,
  `packages/comeni-report/src/comeni_report/templates/{report.html.j2,report.css}` (start from
  `mendel_compiler/templates/decisions.html.j2`'s print layout)
- Create: `packages/comeni-report/src/comeni_report/build.py`
- Move: `tests/emit/test_decisions_report.py` → `packages/comeni-report/tests/test_report_page.py`
  (keep its assertions: every step and setting reason appears, escaped)
- Test: `packages/comeni-report/tests/test_render.py`, golden files under
  `packages/comeni-report/tests/golden/`

**Interfaces:**
- Produces: `class Renderer(Protocol): def render(self, title: str, sections: list[SectionModel]) -> str`;
  `HtmlRenderer`, `MarkdownRenderer`;
  `build_report(inputs: ReportInputs, fmt: Literal["html", "md"] = "html") -> str`.
- HTML: one file, CSS inlined, a copy button for the methods paragraph (tiny inline script), the
  `pipeline.yml` embedded as a `data:text/yaml;base64,…` download link in "How to run it again";
  print CSS: sections break before `h2`, buttons hidden.

- [x] **Step 1: Failing tests:**
  - golden: rnaseq fixture with `about`, `made_on=date(2026,12,18)`, `comeni_version="0.0.3"`,
    html and md each equal their golden file; two builds are identical.
  - jargon: rendered text (HTML stripped of tags) matches none of the Global Constraints terms
    (word-boundary, case-insensitive; `IR` case-sensitive).
  - escaping: a decision reason `<script>alert(1)</script> & | pipe` appears escaped in HTML
    and with `|` escaped in the Markdown table (Review Focus 3).
  - no about: a v11 pipeline without `about` builds, shows the no-about heads-up, and its
    references list only Comeni (Review Focus 1).
  - offline: build under a socket that raises on connect (monkeypatch `socket.socket.connect`).
- [x] **Step 2: Run, expect FAIL.**
- [x] **Step 3: Implement;** generate goldens with a `--update-golden` style env flag the way
  `packages/mendel-compiler/tests/golden` does; read the goldens before committing them.
- [x] **Step 4: Run** `uv run pytest packages/comeni-report -q`.
- [x] **Step 5: Commit** `feat(report): HTML and Markdown renderers`

### Task 6: The report replaces `decisions.html`

**Files:**
- Modify: `packages/mendel-api/src/mendel_api/services/bundle.py` (`decisions` → `report`,
  `archive` writes `report.html`), `packages/mendel-api/src/mendel_api/routes/build.py`
  (route `/drafts/{draft_id}/report`, `operation_id="pipelineReport"`, `?format=md` optional),
  `packages/mendel-compiler/src/mendel_compiler/readme.py` (`REPORT = "report.html"` and its sentence)
- Delete: `packages/mendel-compiler/src/mendel_compiler/report.py`,
  `templates/decisions.html.j2`; update `packages/mendel-compiler/architecture.yml`
- Modify: `frontend/src/build/living/PipelineFile.tsx` (the decisions link → "Report",
  new path); `make client`; served-surface fixture (`tests/fixtures/served-surface.json`)
- Test: `packages/mendel-api/tests/pipelines/` bundle and route tests; vitest for the link

**Interfaces:**
- Consumes: `build_report`, `ReportInputs` (Task 5). `name` = the draft's name;
  `comeni_version = metadata.version("mendel-api")`; `made_on = date.today()` in the route.
- Bundle determinism: the bundle's `report.html` is built with `made_on=None` (the header then
  omits the date), so two downloads of the same kept pipeline give the same zip (`bundle.of`
  docstring). The route passes today's date.

- [x] **Step 1: Failing tests:** the bundle contains `report.html` and no `decisions.html`;
  two `bundle.of` calls give identical bytes; `GET /pipeline/drafts/{id}/report` returns HTML
  containing the draft's name; `?format=md` returns Markdown; 404 when nothing is kept.
- [x] **Step 2: Run, expect FAIL.**
- [x] **Step 3: Implement;** regenerate client; update surface fixture and architecture.
- [x] **Step 4: Run** `make check`, `cd frontend && npx vitest run && npx tsc -b`.
- [x] **Step 5: Commit** `feat: the pipeline report replaces the decisions page`

### Task 7: "How the run went" and Wiener's report route

**Files:**
- Modify: `packages/comeni-report/src/comeni_report/sections/run.py` (filled by Task 4's stub)
- Modify: `packages/wiener-api/src/wiener_api/routes/runs.py` (`GET /runs/{run_id}/report`,
  `operation_id="runReport"`), reusing the artifact read in `services/projection.py`
  (`_artifact_pipeline`) and the overview computation of `run_overview`
- Modify: the run page in `frontend/src/` (a "Report" link beside the run's results);
  `make client`; served-surface fixture
- Test: `packages/comeni-report/tests/test_run_section.py`, `packages/wiener-api/tests/test_run_report.py`

**Interfaces:**
- Consumes: `RunFacts` (Task 3), `wiener_core.overview.overview`, `RunState.started_at_ms`,
  `ended_at_ms`, `phase`.
- Produces: run section table "Step · Tasks · Done · Failed · Reused (cached)" per declared row,
  sentence "The run {finished|failed|stopped} after {duration}." and "Open first:" listing the
  pipeline's terminal steps (no downstream step) by tool name. Undeclared rows (`declared=False`)
  are listed with "not described by this pipeline". Empty rows: "No step started."
- Route: 404 with the existing unreadable-artifact reason when the artifact has no readable
  `pipeline.yml`; `name` = the artifact's `name` or the first 12 characters of its
  `pipeline_digest`; `comeni_version = metadata.version("wiener-api")`; `made_on = date.today()`.

- [x] **Step 1: Failing tests:** section with a fixture overview (one failed row) gives the
  failed heads-up and the table; empty rows → "No step started." (Review Focus 4); route returns
  HTML for a run with a readable artifact, 404 for one without.
- [x] **Step 2: Run, expect FAIL.**
- [x] **Step 3: Implement.**
- [x] **Step 4: Run** `make check`, vitest, tsc.
- [x] **Step 5: Commit** `feat: a run's report, with how the run went`

### Task 8: Docs and the browser check

**Files:**
- Modify: `CHANGELOG.md` (comeni-report, comeni-core schema 11, mendel-api, wiener-api,
  frontend), `docs/explanation/package-boundaries.md` (comeni-report row),
  the user how-to that mentions `decisions.html` (`git grep -l decisions.html docs`)
- Modify: `docs/notes/now.md` (one line)

- [x] **Step 1:** `git grep -n "decisions.html\|decisionsReport"` → no hits outside the CHANGELOG history.
- [x] **Step 2:** `make dev`; keep a draft; open its report at desktop width and in print
  preview; run it and open the run's report. Screenshot both; check heads-ups, figure, tables,
  copy button, embedded `pipeline.yml` download.
- [x] **Step 3:** `make check` and `make guards` green; `make doc-sizes` green.
- [x] **Step 4: Commit** `docs: the pipeline report`

## Rulings made while planning

- **Ruling:** the existing decisions page (#619, `mendel_compiler/report.py`) is replaced, not
  kept beside the report — two pages explaining the same choices would drift. Its wording and
  print layout are moved into `comeni-report`. Cost if wrong: links to `/decisions` break
  (internal only; the frontend link moves with it).
- **Ruling:** no licence column — `tool.yml` declares none (`Tool` has no licence field).
  Cost: the spec's "licence where declared" is empty until the registry adds one.
- **Ruling:** `about` is optional in schema 11; migrated v10 pipelines have none and the report
  says so (Review Focus 1), instead of forcing a rebuild before the pipeline opens.
- **Ruling:** Comeni version and date made are passed in by the routes, keeping the package pure.
- **Ruling:** the bundle's report carries no date (`made_on=None`), so the zip stays
  deterministic; the served report shows today's date.

## Deviations (recorded while executing, 2026-12-18)

- **No 10 → 11 migration** (the user's call): nobody had sessions to carry. Old migration tests
  check upgraded JSON instead of opening a session; v10 dev data no longer opens.
- `about` also carries `inputs` (the data's types in words); `ReportInputs` carries
  `pipeline_text` (the file as written, embedded in the page).
- Sections hand renderers ordered `blocks`, not separate paragraph/table/figure lists. The step
  diagram is laid out in the facts layer.
- Containers drop their `@sha256` digest in reader text; tool choices read "Tool version"; two
  steps of one tool are told apart ("STAR (align)").
- Heads-ups always render, saying when nothing needs checking (#619's "said, not left out"). A
  person's choices are listed once, under What you changed.
- The internal-terms test covers the report's own words. Recorded engine reasons are quoted
  verbatim and can still hold internal terms; rewording them is separate work.
- The #619/#625 guarantees moved to `packages/comeni-report/tests/test_report_page.py`.
- The live walk found the inline stylesheet HTML-escaped and phone tables squeezed (both fixed);
  the final review found run, decision-record and checked-AI-step defects (fixed, each with a
  test). Deferred minors: Markdown escapes only `<`, `>` and `|`; homepage links are not
  scheme-checked; Choices can show only its intro; the run page's Report link sends no token;
  an old run's Report opens a bare 404.
