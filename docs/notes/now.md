# Now: what is true, and what is next

The consolidated state of the project. **Read this first**, then any entry still in
[the journal](journal/). How this page is kept: [the compaction rules](compaction.md). Each line
cites its entry; the long form is in [the archive](journal/archive/).

**Compacted through: 2026-12-03.** Later work is in issues and pull requests (checked 2026-12-18).

## Where the work is

- **Released:** 0.0.1 to 0.1.6 (12-06 to 12-31; 0.1.5 redesign and run queue, 0.1.6 keys); see `CHANGELOG.md`.
- **0.1.0:** install from a release with `curl … install.sh | sh` (#685); the open-questions gate
  and Run lock (#684). 0.1.1–0.1.3: a calm install; uninstall removes everything; Docker-only launcher. The curl install was walked here on 0.1.0. (12-30)
- **Then: case studies.** The operator uses the app on real analyses to find where it is hard;
  each hardship becomes an issue. (12-18)
- **The PI's requests (#619) are built** (forget mode, a testable zip, the report, a Docker-only download); the download is walked. Remote runs (#618) shipped in 0.0.2; their real walks wait on budget (#645).
- **Usability redesign (2027-01-01):** [audit](usability-audit-2027-01-01.md) → board → [spec](../superpowers/specs/2027-01-01-usability-redesign-design.md); released in 0.1.7.
- **Onboarding (2027-01-02):** [spec](../superpowers/specs/2027-01-01-onboarding-design.md), parts 1–4 built on `feat/onboarding` (setup card, tours, Run the example, `--maintainer`); not pushed.
- **Open:** the builder chat's quality (#497, #501–#503), the redesign's phone walk (#521–#523), #659; later #599, #579, #83.
- **Walks run on GPT** through the ChatGPT subscription (#457), not local models. (11-10)

## How work is done now

- **Every defect gets a GitHub issue first.** Mechanical ones are fixed test-first and closed citing
  the commit; a rule or protocol question is brainstormed, the operator chooses, the choice is
  commented on the issue, then implemented. (2026-09-28)
- **The simplest change that obeys the existing rules**: derive rather than declare, and say why
  any new concept is needed. (2026-10-16)
- **Reviewers run pure tests only:** a parallel database run collides. (11-10)

## The living pipeline (describe → build)

- **The builder is an agent** (#463): it reads, chooses through tools, builds and explains; the
  engine validates, routes, offers rules as advice and emits. How it works:
  `docs/explanation/builder-agent.md`. Its prompt is `builder.agent.v8`; the agents live in
  `mendel-agent`, which composes the app, and `mendel-api` reaches them through `agent_hook`. (12-15)
- A researcher types a sentence and builds beside a conversation at `/build?session=<id>`;
  `/build?draft=<id>` and a bare `/build` open one too: every pipeline has one. (09-13, 10-22)
- **The chat is one stream:** messages queue and run in order; a complete build ends with a
  hand-over card. The pipeline file is a page whose lines open their reasons (`fileLines` reads
  its layout). (10-27)
- **The MVP assumes a model:** no-model paths are not built; what was not offered is shown. (10-28)
- **Every AI choice is the AI's**: tier 4, source model, with its `because`, and any rule it
  overrode beside it; flagged for review, never blocking. The person's direct actions go
  through the same writer (`mendel_api/services/changes.py`) and rebuild at once. (11-14)
- **The same tools over MCP** at `/api/mcp`, behind `MENDEL_MCP_TOKEN`; off without one. (11-14)
- **A hand edit is read as intent** (`read_edit`): applied as the person's change and kept as
  structural intent (`absent_roles`, `exclusions`, `sources`; `MD0319`–`MD0321`). (2026-10-22)
- **An unanswered tier-4 setting is optional** when its route leaves the tool its own behaviour
  (`OMITTABLE`: `ext`, `directive`): still flagged, it stops nothing (#384). Tier 3 is never
  called *measured* (#387, #397). (2026-10-22)
- **Current decisions are retained rows**, one pointer per subject; truthful unbuildable answers
  stay. A review counts while its step's fingerprint matches (`packages/mendel-agent/src/mendel_agent/chat.py`). (10-11, 11-15)

## Rules, constraints and decisions

- **Rules v2** (#461): `then: {fact: <id>}`, `round`, `hit: first | unique` (a tie is asked at
  tier 4), table gap and dead-row checks (`MD0311`, `MD0323`, `MD0324`), values against tool
  constraints (`MD0325`). Worked case: STAR's `--genomeSAindexNbases` from `genome_length`. (11-10)
- **Tool constraints** (#460, #464): an optional file in a tuple passes `[]`; an `accepts` input
  takes several types. (11-10)
- **Rules learned from answers** (#462): three kept pipelines' tier-4 answers go, as study facts
  and answers only, to the forge's model; approved rows go to the installation's own layer, which
  stacks above the release. `MIN_CASES` (3) is the first knob for the AI's share. (11-12)

## Samples

- **Data is ticked folders, read in place** (#511): each file's first 4 MB, measured by a child
  process with no secrets and hard limits; facts are derived from the analysis's data at every
  read, never logged. AI reading an unrecognised file returns as an agent tool (#501). (11-16)
- **Measurers are one kind** (#465), by our code or by a tool and a parser, in
  `registry/measurers/`; `mendel profile` and the profilers are gone. A missing fact adds a
  measuring step to the pipeline, and a run-time decision is a Groovy lookup that agrees with the
  resolver. Wiener reads a run's facts back and flags a disagreement with what was built on them. (11-11)
- **Per-sample facts** (#466): grain (study, sample) replaced scope and cardinality; a varying
  fact becomes a samplesheet column; a tool chosen from one branches per sample (one branch point
  per pipeline); facts fold over the study; fan-out needs a registry splitter. (11-12)
- **A measured fact is `MEASURED`**, naming its pieces and evidence. Adding a piece:
  `registry/measurers/README.md`. The registry is one folder per tool; the path is the id. (10-03)

## Settings (Settings → behind the gear)

- **Per installation; `.env` is a lock, not a seed.** Each value says where it came from; one
  declaration per setting in `comeni_core/settings/`; the API and menu are generic. (2026-10-01)
- **A model per purpose** (`model_access(agent, purpose)`); `.env`'s `COMENI_AI_*` still work; keys
  typed in the menu are sealed with `COMENI_SETTINGS_KEY`. (2026-10-01)

## The screens

- **The redesign (#511) is the app:** Data → Build → Run, Registry, the Forge and Settings. A step
  has no *Skip*; tier words are served (`useTiers`). (11-17)

## The forge (where declared data comes from)

- **MVPs 1–6 are built** (#362–#367): the nf-core catalogue and tool page, forging on the shared
  flow engine (`comeni-flow`), tests run as Wiener runs, pull requests (the GitHub token is on the
  worker alone), and releases the app follows (`active_registry()`). (10-29, 10-30)
- **The forge drafts measurers** (#487): a `by: tool` parser checked by `MD0027`, never run on
  Mendel's server; the forge's test run must get a value from Wiener's `/measured`. (11-12)
- **Every registry change is a proposal** (#524): drafted by the forge's agent, decided item by
  item by a person, tested, published as a pull request; after reading a person's own sample,
  publishing asks them to confirm none of its data is in it (`MF0543`). (12-15)
- **Registry code runs only if the registry signed it** (#661): Sigstore, keyless, checked on
  arrival and before each run; `MENDEL_REGISTRY_SIGNATURES=require` (`warn` is a developer's
  escape, pinned away in production). v0.9.1 is the first signed release. (12-18)

## Wiener (run → watch)

- `/runs` is a board by pipeline under outcome tabs; a run opens on its failure; **cancel** is
  the only verb. The failure panel shows the record and explains nothing. (2026-09-01, 10-20)
- **The AI monitor is deferred**: not a Mendel door; the console tail never crosses. (2026-08-29)
- **Open:** `ABORTED` counts as failed in `wiener_core/graph.py`; `submitted_by` is hardcoded
  `"operator"`, so *who* filters nothing (#83). (2026-08-25, 2026-08-29)

## The emitted pipeline

- **The v1 criterion:** from a prompt and a test dataset, Nextflow that runs green on the nf-core
  test profile and produces a counts matrix (`tests/emit/test_counts.py`). (2026-09-28)
- **`pipeline.yml` is schema 10**, the only version read: until v0.1.0 an older file is rebuilt,
  not upgraded. A file kept at an older version is listed, not refused (`d634c854`). (11-18)
- **Reproducibility:** containers are pinned by digest and the run pulls the digest; the emitted
  config requires the Nextflow version it was checked on (#308). (11-21)

## Decided, and not to reopen

- The canvas flows **left to right** (`dag-core` serves both); **absence is absence**: a region
  with nothing to say is not drawn. (2026-08-29, 2026-08-30)

## Known traps

- **The stack:** `api`, `mendel-worker` and `ai-worker` mount `./packages` (`api` reloads; restart
  the workers); `wiener-api` and `web` run **baked**. A new dependency needs an image rebuild. The stack reads a registry clone `make dev`
  makes, not `registry/`. After a stored-shape change restart every writer, then migrate; a new
  migration needs `make test-db` again. (2026-09-01, 2026-09-29, 2026-10-01, 2026-10-22)
- **One pytest run at a time:** two share the test database and truncate each other. (10-22)
- **arq counts a `Retry` as a try:** a job that waits raises its own `max_tries`. (10-27)
- **CSS:** `.living`/`.tbl` beat same-specificity Tailwind utilities; `px-4` is the custom
  10 px scale, so a page gutter is `px-[16px]`. (2026-10-20, 2026-10-21)
- **Ports here:** other projects hold 5432 and 8000: `API_HOST_PORT=8020 DB_HOST_PORT=5433 make
  dev`. `.env` points host tools at 5432; name the test database for them. (2026-10-18)
- **Measure a model fix before and after, as rates** (`tools/measure_prompts.py`): one walk reply
  is a sample; a fix that passed `make check` once took refusals from 4/18 to 12/12. (2026-10-18)
- `pkill -f` and `pgrep -f <pattern>` match their own shell (exit 144, or a false "still
  running"); `#` and hex digits anywhere in frontend source fail `tokens.test.ts` as a colour:
  write *issue 307*. (2026-10-13, 2026-10-22, 10-27)
- **Compose merges volumes by target:** an overlay replaces a mount by naming its target, and
  `!override *alias` fails; restate the list. (11-24)
- **The services' home is `/`:** a library caching under `~` needs `XDG_*` pointed at `/tmp`
  (Sigstore did). (12-18)
- **Architecture:** `make architecture` checks the LikeC4 model in `architecture/` against the
  code: each package's `architecture.yml`, entry surfaces read by AST. (12-03)
