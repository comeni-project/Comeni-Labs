# Architecture as code: one LikeC4 model for structure and flows

**Status:** proposed, 2026-12-03.

## Intent

People who want to understand Comeni have no picture of it. `docs/explanation/architecture.md`
is 640 lines of prose. The one generated diagram, forging (`comeni_flow/diagram.py` → Mermaid),
was judged ugly. The readers are:

- **a PI, or anyone not very technical**, who wants to see who uses Comeni, how a sentence
  becomes a pipeline, and where a rule decides versus where the AI or the person decides;
- **new contributors**, who want to see the services, the packages and what imports what.

The pictures must **move with the code**. A diagram that disagrees with the code fails a check;
it is never left to drift. They must be pleasant to read, and they must cost little to keep.

## Decisions taken (operator, 2026-12-03)

- **LikeC4**, not Structurizr. The flows of data and choices matter more than strict C4 rules.
  Structurizr enforces the hierarchy but cannot draw a choice in a flow.
- **Approach A:** one LikeC4 model holds everything. Hand-written structure and flows sit next
  to generated parts. The engine flows stay declared in Python in `comeni_flow` and are
  generated into the model.
- **Retire the old diagram system completely:** `comeni_flow/diagram.py`, `to_mermaid`,
  `tools/generate_protocol_doc.py` and `docs/explanation/diagrams/forging-protocol.md`.
- The wiki is the home. The output should work anywhere.

## Approaches considered

| | What | Trade-off | |
|---|---|---|---|
| **A** | One LikeC4 model; engine flows generated into it from `comeni_flow` | One look, one site, every picture checked. The most work. | **chosen** |
| B | LikeC4 for structure and cross-codebase flows; engine flows stay Mermaid, restyled | Cheaper, but two looks and Mermaid's layout limits | |
| C | LikeC4 for structure only; all flows in `comeni_flow` + Mermaid | Flows not tied to the architecture's boxes, so they drift quietly | |

## What the spike showed (scratch only, LikeC4 1.61.1)

- A container view of Comeni lays out cleanly left to right, with labelled arrows and
  descriptions on the boxes (`likec4 build`, then a screenshot of the static site).
- Forging, generated from `FORGING` by a 30-line script, renders correctly. The main path reads
  well both left to right and top to bottom. The arrows that go back (*change something*,
  *says what failed*) make long loops; this design styles them so they stay quiet (below).
- `likec4 validate` passed on three files merged into one model. `export png` needs
  Playwright's browser; `build` plus a headless screenshot works without it.

## Design

### Layout of the files

```
architecture/                       # the LikeC4 project (my call: a top-level folder, since
  likec4.config.json                #   it describes the whole repo, not the docs alone)
  package.json, package-lock.json   # pins likec4; its own lock, kept out of the app's deps
  specification.c4                  # element kinds, tags, colours, notation (the legend)
  context.c4                        # people and external systems
  containers.c4                     # the running parts, one per Compose service that matters
  stories/*.c4                      # flows for the PI: dynamic views, plain words
  generated/flows.c4                # from comeni_flow declarations — do not edit
  generated/imports.c4              # package → package imports, from grimp — do not edit
packages/<pkg>/architecture.c4      # each package declares itself as a component
```

- **A package describes itself beside its code** (operator's choice, 2026-12-03, for modularity).
  Each `packages/<pkg>/architecture.c4` holds that package's component, written as `model { extend
  <parent> { … } }`, with one or two sentences in plain words. A new package ships its own file,
  and deleting a package deletes its description in the same pull request.
  `likec4.config.json` reads these files with `"include": {"paths": ["../packages"]}`; this was
  checked in the spike, and LikeC4 1.61.1 validated the files as one model. The defaults
  (`maxDepth` 3, a warning above 30 files) fit 13 packages.
- **Where a package sits (my call):** a package goes inside the service that owns it, following
  CLAUDE.md's source map: `mendel-*`, `comeni-vendor` and `comeni-inspect` under Mendel, and
  `wiener-*` under Wiener. The packages both services use (`comeni-core`, `comeni-ai`,
  `comeni-flow`, `dag-core`) sit in a **Shared libraries** box, because an element can have only
  one parent. The service views pull in the shared packages they use through the generated
  `imports` arrows.
- **Generated files are committed**, so the model builds with Node alone and a reviewer sees
  each change in the pull request. A `--check` mode fails when they are stale, as
  `generate_protocol_doc.py --check` does today.

### The vocabulary (`specification.c4`)

- **Structure:** `person`, `system`, `external`, `container`, `store` (cylinder), `component`
  (a workspace package).
- **Engine flows:** one kind per `Actor`: `you`, `engine`, `ai`, `safety`, `stop`. Each keeps
  today's meaning, with the colour drawn from LikeC4's theme so light and dark both work. Tags
  `#tier12`, `#tier3` and `#tier4` style the border; `#planned` makes it dashed and faded.
- **Relationship kinds:** `imports` (generated; thin and grey) and `back` (an edge that goes
  back: dotted, lighter and unlabelled where its label repeats). This keeps the main path
  readable.
- **Every kind has a `notation` line,** which LikeC4 shows as the diagram's legend. That
  replaces today's key subgraph. C4's own rule is that every diagram has a key.

### The views, first set

For the PI (plain words, no package names):
1. **Comeni and its world**: the researcher, Comeni, model providers, GitHub, the Docker host.
2. **How a sentence becomes a pipeline**: a dynamic view from the researcher through the app,
   Mendel and the builder agent. A rule decides (tier 3), or no rule can and the AI chooses with
   a reason, flagged for the person (tier 4). Ends at `pipeline.yml`. Uses `alt` for the choice
   (experimental in LikeC4; if it misbehaves, two short views linked with `navigateTo`).
3. **How a run is watched**: Wiener starts Nextflow, folds the events, and the app shows the
   result.
4. **Forging a tool**: generated.

For contributors:
5. **What Comeni is made of**: containers.
6. **Inside Mendel** and **Inside Wiener**: components, meaning packages, with the generated
   imports.
7. **The packages**: every workspace package with its imports, so purity is visible (pure
   packages tagged `#pure`).

Story views click through to the detailed ones (`navigateTo`). Small and maintained beats
large and stale: **no code-level views and no per-class detail**.

### Generation (`tools/generate_architecture.py`, replacing `generate_protocol_doc.py`)

- **Flows:** `comeni_flow` gains `to_likec4(protocol) -> str`, which replaces `to_mermaid`. It is
  pure, sorted and deterministic. Stages become boxes, nodes become elements of their actor's
  kind, and edges become relationships, with `returns` and re-entry edges as kind `back`.
  Unbuilt parts are tagged `#planned`. Each flow gets one view, and it nests under the
  component that owns it (forging under `mendel-forge`), so clicking the component opens its
  flow. The protocols to draw are listed in the tool, as today (only `FORGING` exists).
- **Imports:** grimp builds the import graph of every workspace package. An edge between two
  packages becomes one `imports` relationship, without counts, so the file stays stable.
- `--check` fails on any stale or orphaned generated file and prints the command to run.

### Checks that keep it true (in `make docs` and CI)

1. `generate_architecture.py --check`: generated flows and imports match the code.
2. `likec4 validate --max-warnings 0`: a view naming a missing element fails. This is what
   keeps hand-written story views honest when something is renamed.
3. `likec4 format --check`.
4. pytest guards (`tests/repo/test_architecture_model.py`), reading `likec4 export json`:
   - every workspace package has a component, and no component lacks a package;
   - every Compose service is a container or listed as left out, with a reason (such as
     `wiki`, `args` or the observability trio, my call);
   - the pure packages named in CLAUDE.md carry `#pure`, and no `imports` edge leaves a pure
     package for a package that is not pure.
   Each guard is recorded in `tests/fixtures/guard-ledger.md`, failing against the defect it
   names.

CI already installs Node 22 for the frontend job. The architecture steps go there. Dependabot
gains an `npm` entry for `/architecture`.

### Publishing

- `make wiki` (and `wiki-serve`) runs `likec4 build --base /architecture/ --use-hash-history`
  into the MkDocs site, beside the pages. Hash routes are needed: the spike's plain routes
  returned 404 from a static server.
- `docs/explanation/architecture.md` opens with a short "See it" section linking to the views.
  The wiki nav gains **Architecture diagrams** in place of *Forging protocol diagram*.
- `docs/explanation/index.md` points its forging question at the forging view.
- For readers outside the wiki, `likec4 build --output-single-file` makes one HTML file. It is
  documented, not automated.

### Retiring the old system

Removed: `comeni_flow/diagram.py`, `to_mermaid` and its tests (`test_to_mermaid_draws_each_node`
and the drawing check in `test_forge_forging_rules.py`), `tools/generate_protocol_doc.py`,
`tests/repo/test_protocol_doc.py`, `docs/explanation/diagrams/`, and its nav entry.
`Protocol.slug` stays as the view's id, with its docstring updated. The old guard-ledger rows
stay, since they are history.

**Hand-written Mermaid in pages (my call):** there are nine small flowcharts. The four that
describe Comeni itself are replaced by links to views: `development-services.md`,
`pipeline-lifecycle.md`, `decision-tiers.md` and `inputs-and-data.md`. The others draw a
pipeline's steps or a registry concept, not the codebase: `tool-selection.md`,
`rnaseq-example.md`, `registry.md`, `run.md` and `review.md`. Those stay Mermaid, and the
Mermaid fence in `mkdocs.yml` stays for them.

## Goals, non-goals, anti-goals

- **Goals:** the seven views above, all checked; the old generator gone; a page a PI can open
  and follow without help.
- **Non-goals:** deployment views of production or cloud (decided after #618); code-level
  diagrams; LikeC4 Cloud; rendering on GitHub without the wiki; drawing the app's own pipeline
  canvas.
- **Anti-goals:** a model so detailed it needs constant edits; generated prose; any diagram that
  claims behaviour the code does not have, so planned parts are always marked; any public claim
  CLAUDE.md forbids.

## Constraints

- A public repository: wording follows the documentation style guide and CLAUDE.md's public
  claims.
- Deterministic output: sort everything the generator writes.
- `comeni-flow` is a pure package. `to_likec4` returns a string and does no I/O.
- Node 22.23.3 or later for `likec4 validate`.

## Left to the builder

- The exact LikeC4 styling syntax for tag borders and relationship kinds, checked by rendering.
- Exact names and descriptions, written in plain words and reviewed in the browser.

## Checks before calling it done

- `make docs` and `make check` green. Each guard fails on purpose once, logged in the ledger.
- Every view opened in the built wiki, light and dark, at desktop width and at 390 px. Each is
  compared against the spike screenshots for readability, with the loops in forging quiet.
- One deliberate rename of a package breaks `validate` or the guards, then is reverted.
