# Architecture diagrams

These diagrams show what Comeni is made of and how data and choices move through it. They are
drawn from one model kept beside the code, in `architecture/`. The checks fail when the model
and the code disagree, so the pictures move with the code instead of going stale.

Open them in the [diagram viewer](../assets/architecture/index.html). Each box opens its
description, and a box with more detail opens its own diagram. Each diagram's key explains its
colours and shapes.

## For anyone: the story

- **[Comeni and its world](../assets/architecture/index.html#/view/world/)**: who uses
  Comeni, and the systems it works with: AI model providers, GitHub, Docker on this machine, and
  your data folders, which are read where they are.
- **[How a sentence becomes a pipeline](../assets/architecture/index.html#/view/sentence_to_pipeline/)**:
  from the researcher's description to a saved `pipeline.yml`. It shows where a rule decides
  and where no rule can, so the AI chooses with its reason and the choice is flagged for you.
- **[How a run is watched](../assets/architecture/index.html#/view/watching_a_run/)**: Wiener
  starts Nextflow, records each event as it happens, and the app shows the outcome.
- **[Forging a tool](../assets/architecture/index.html#/view/forging_protocol/)**: how a new
  tool goes from questions to a pull request on the registry. It is drawn from the forge's own
  declaration (`mendel_forge/forging/protocol.py`), so the picture is the machine.

## For contributors: the parts

- **[What Comeni is made of](../assets/architecture/index.html#/view/containers/)**: every
  running part, the stores, and what each asks of the others, including every part that can
  read your data folders or control Docker.
- **[Inside Mendel](../assets/architecture/index.html#/view/inside_mendel/)** and
  **[Inside Wiener](../assets/architecture/index.html#/view/inside_wiener/)**: the packages each
  runs, and the shared libraries they use.
- **[The packages](../assets/architecture/index.html#/view/packages/)**: every workspace
  package and what it imports. The pure packages are tagged *pure*.

## How the model stays true

- **Each package describes itself** in its own `packages/<name>/architecture.c4`. A new
  package needs one; a check names any package without it.
- **Two parts are generated** by `tools/generate_architecture.py` and committed: the engine
  flows (from `comeni_flow` declarations) and the imports between packages (read from the code).
  `make docs` fails when either is stale.
- **`make architecture` validates the model.** A diagram naming something that no longer exists
  fails. Checks also compare the model with every package, every Compose service and the list
  of pure packages.

To see the diagrams while editing, run `npx likec4 start` in `architecture/` (after
`npm ci`). To make one HTML file for someone without the wiki, run
`npx likec4 build --output-single-file -o <folder>`.
