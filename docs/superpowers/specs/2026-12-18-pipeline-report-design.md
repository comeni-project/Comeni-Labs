# Pipeline report: design

**Status:** proposed, 2026-12-18. Prior art: braidworks' run report
(`braidworks-core/src/braidworks/core/report.py`, its design `2026-12-14-run-report-design.md`),
nf-core's MultiQC methods text, Snakemake `--report`. braidworks' own module is due a split
(rafaelmdc/braidworks#555); this design starts from the shape that issue proposes.

## Intent

A researcher who does not work in informatics, and their PI, get **one file** per pipeline that
says, in plain words: what we did, what we chose and who chose it, what to cite, and what to
check. It is the readable face of the project's central claim: a model's contribution stays
visible and reviewable. It is also what they keep, send, print and paste into a paper.

## Goals

- One self-contained HTML file: no network, no external fonts or scripts, prints cleanly.
  A Markdown rendering of the same content for pasting.
- Built from the saved `pipeline.yml` alone (plus a run, when there is one), so every built
  pipeline has one before any run and the pipeline file is the complete record.
- After a run, the same report gains a "How the run went" section.
- Same inputs, same bytes: rebuilding from the same pipeline (and run) gives an identical file,
  apart from the "made on" date, which is an input.

## Non-goals

- A QC report. MultiQC is that; the report points at it.
- An RO-Crate. Later: Nextflow's nf-prov plugin can write a Workflow Run RO-Crate at run end,
  and the report would attach it. Not in this version.
- Editing anything. The report is read-only; changes happen in the app.

## Anti-goals

- Jargon. A reader must not meet "tier", "digest", "contract", "layer", "IR", "port" or a
  diagnostic code. Internal terms are translated at the facts layer, not in templates.
- Prose that claims what the record does not hold. Every sentence is a fixed pattern filled
  from recorded facts (braidworks' rule): no adjectives, causes or judgements the pipeline
  cannot know, and no model-written text other than recorded reasons, quoted as such.
- Sample names, paths or file contents. The pipeline never holds them; nor does the report.
- Claims of clinical validation, compliance or anonymisation (CLAUDE.md, public claims).

## Contents

In order. A section with nothing to say is left out, and table/figure numbers skip it.

1. **Header.** The analysis name and goal in words, Comeni version, date made, and whether a run
   is included.
2. **Heads-ups.** A short list, most important first, each linking to where it is explained:
   - choices the AI made, and any where it set a value over a rule (`Why.overrode`);
   - choices still undecided (tier 4, "Needs your decision");
   - choices resting on facts that were model-read, unmeasured or measured from only part of
     the data (`PremiseRecord` origin and coverage);
   - a step whose module source could not be checked against its declared ports (unverified,
     not confirmed);
   - registry code that was not signed (only possible under `MENDEL_REGISTRY_SIGNATURES=warn`);
   - after a run: failed or not-started steps.
3. **What you gave us.** The input data as measured facts: number of samples, layout
   (single/paired-end), read lengths, organism and reference — from the sheet facts and
   recorded premises. No names.
4. **What we did.** A diagram of the steps (laid out by `dag-core`, drawn as inline SVG), then
   one short paragraph per step: what it does, from the tool's registry `description`.
5. **Our choices.** Every recorded decision, grouped by who decided, using the existing
   vocabulary (`TIER_VOCABULARY`, `ValueSource`): forced by your inputs; standard practice;
   measured from your data (with the fact it read); you chose; the AI suggested — please check
   (with its recorded reason, and the rule's value it replaced, if any); still undecided.
   Each row: what was decided, the value, and the reason in one line.
6. **What you changed.** Choices whose source is the person (`said`, `human`). Where the record
   holds what was suggested before, it is shown beside the choice.
7. **Settings in plain words.** Only the settings that differ from the tool's default or that a
   decision set; the rest are counted, not listed.
8. **Tools and versions.** Name, version, container, homepage and licence where the registry
   has one, per tool used.
9. **How the run went** (only with a run). Per step: tasks done, failed, cached; time; then
   which results to open first (the counts table, the MultiQC report) with one line each.
10. **Methods paragraph.** Ready to paste, numbered citations, with a copy button.
11. **References.** Only the tools in this pipeline, plus Comeni (cited as software with its
    version and repository URL until a paper DOI exists), plus the registry release.
12. **How to run it again.** Comeni version, registry release and whether its signature was
    verified, Nextflow version, containers. The saved `pipeline.yml` is embedded in the file
    (a download link from a data URI), so the report alone is enough to reproduce the build.
13. **Closing note.** Fixed text: the tools are reference material for the lab to validate,
    not a validated clinical test.

Terms are defined where they first appear (paired-end, container, cached), from one glossary.

## Approaches considered

- **A. A pure package, `comeni-report` (chosen).** Typed facts from `pipeline.yml` + registry +
  an optional run overview; one class per section; HTML (Jinja) and Markdown renderers. The
  services only gather inputs and serve the file. Every sentence is testable from fixtures with
  no services. Cost: a new package and its purity-guard entry.
- B. The browser builds it from JSON with React. Reuses app styles, but a self-contained file
  saved from React is awkward and nothing outside the browser can make one.
- C. Nextflow writes it at run end (a MultiQC section). No report until a run, and Nextflow
  cannot read the decision history. Rejected.

## Design

Three layers; each depends only on the one before it.

**1. Facts** (`comeni_report/facts/`). Frozen pydantic models, built by pure functions:
`ReportInputs(pipeline, name, run: RunFacts | None, made_on: date)` →
`ReportFacts` with `InputFacts`, `StepFact`, `DecisionFact`, `ToolFact`, `ReferenceFact`,
`HeadsUp`, `RunFacts`. All translation to plain words happens here (one `wording.py` holding the
glossary and the internal-term → word map, reusing `TIER_VOCABULARY`). Collections are sorted
before they are stored.

**2. Sections** (`comeni_report/sections/`). One class per section, all implementing:

```python
class Section(Protocol):
    key: str                                   # stable anchor id
    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel | None: ...
```

`SECTIONS` is the ordered list; adding a section is one class and one entry. A section returns
`None` when it has nothing to say. `Numbering` hands out table and figure numbers in order of
appearance. Sentence patterns live in the section that uses them, so both formats share them.
`SectionModel` is format-free: headings, paragraphs (already-filled sentences), tables (typed
cells: text, link, code, badge), a figure (SVG built by the section from `dag-core` layout).

**3. Renderers** (`comeni_report/render/`). `Renderer` protocol with `HtmlRenderer` (Jinja,
autoescape on, CSS and the small script as package data inlined into the page) and
`MarkdownRenderer`. A renderer only lays out section models; it computes nothing.

Entry point: `build_report(inputs: ReportInputs, fmt: Literal["html", "md"]) -> str`.

**Purity.** `comeni-report` is pure: no network, no clock, no file reads outside its own package
data. It depends on `comeni-core`, `wiener-core` (for the run overview model) and `dag-core`.
`jinja2` is already allowed on a pure package (`mendel-compiler`).

**Where it is served.**
- Mendel API: `GET` a report for a draft, built from its saved pipeline. A "Report" button
  beside the pipeline's download.
- Wiener API: `GET` a report for a run, built from the artifact the run used (Wiener keeps it,
  `RunArtifact`) plus `wiener_core.overview(...)`. A "Report" button on the run page.
Neither needs the registry at report time. Both call `build_report`; neither renders anything
itself. `made_on` is passed in by the route.

## Decided calls (mine, open to correction)

- **References without network.** The registry stores only a DOI per tool (`cite:`). This
  version shows the tool name, the DOI as a link and the homepage. Full citation text is a
  registry follow-up (a `citation:` field filled when a tool is forged), not fetched at report
  time.
- **Run facts are optional, not a second report type.** One `ReportInputs` with `run=None`
  before a run.
- **Sections are a list of classes, not a template inheritance tree.** Order and presence are
  data; templates stay dumb.
- **Rendering order equals reading order:** heads-ups first, because the reader is not
  technical and must see what to check before the detail.

- **Reviewed AI choices** (`AiChoice.reviewed`) leave the heads-ups and stay in "Our choices",
  marked "checked by you". Unreviewed ones are heads-ups.
- **The analysis name** is a `ReportInputs` field (it is on the draft and the run artifact, not
  on `Pipeline`); the goal in words comes from the vocabulary's descriptions of `Intent.want`,
  carried in the `about` block below. A run with no name shows its pipeline digest's first characters.
- **No pipeline, no report.** A run whose artifact has no readable `pipeline.yml` (a hand upload,
  A192) gets no report: the route refuses with the existing reason. `ReportInputs.pipeline` is
  required.
- **Registry drift.** The report reads registry facts only from the pipeline's own `about`
  block (below), never from whatever registry the server holds later.

## `pipeline.yml` carries what the report needs (user's decision)

The report needs facts that live in the registry, and Wiener has no registry. Rather than a
second file, `pipeline.yml` gains an `about` block, written by Mendel when it builds the
pipeline, so the saved pipeline alone is the full record:

- per tool used: name, description, homepage, licence (where declared), `cite` DOI;
- the registry release and whether its signature was verified at build time;
- the goal in words (vocabulary descriptions of `Intent.want`).

It is descriptive only: the compiler and the gate never read it, and it changes nothing that is
emitted. It is a snapshot, like the layer digests beside it: the same registry gives the same
block, so the same inputs still reproduce the same file. The analysis name stays outside
(a label on the draft and the run artifact, passed to the report separately), so renaming
an analysis does not change its pipeline.

**Cost:** `SCHEMA_VERSION` 10 → 11, and the loader accepts only its own version, so a pipeline
saved before the change must be rebuilt (re-saved) before it opens. The Nextflow version is not
in `about`; it is shown only when a run supplies it.

## Left to the builder

- Exact visual style (follow the app's tokens where they exist; braidworks' article layout is
  a good reference for print).
- How "what was suggested before" is read for person-made changes, if `pipeline.yml` alone does
  not hold it (the decision history in Mendel's records may); without it, show the choice only.
- The step paragraph wording beyond the registry description.
- Which outputs count as "open first" — a small declared list per tool in the registry would be
  the clean source; until then, the final steps' published outputs.

## Done when

- A golden-file test renders the report for the example RNA-seq pipeline (with and without a
  fixture run) and the output is byte-identical across two builds.
- No internal term from the anti-goals list appears in the rendered text (a test greps for them).
- A test with network blocked builds the report.
- The report is inspected in a browser at desktop and print widths.
