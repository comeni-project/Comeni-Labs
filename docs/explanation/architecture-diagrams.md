# Architecture diagrams

These diagrams show what Comeni is made of and how data and choices move through it. They follow
the [C4 model](https://c4model.com/): four levels of zoom, from the people who use Comeni down to
the code, plus where everything runs. They are drawn from one model kept beside the code, in
`architecture/`. Checks fail when the model and the code disagree, so the pictures move with the
code instead of going stale.

Open them in the [diagram viewer](../assets/architecture/index.html), or run
`make architecture-serve` and open the link it prints. Each box opens its description, and a box
with more detail opens its own diagram. Each diagram's key explains its colours and shapes.

**One visual language.** Every box is coloured by the part of Comeni it belongs to: Mendel
(describe and build) indigo, the Forge (add and maintain tools) amber, Wiener (run and watch)
green, and code shared by all of them slate. Outside systems are grey and people are steel blue.
Each box names its C4 type first ("Container · Python, FastAPI", "Component · Python",
"Store · PostgreSQL"). Dotted amber arrows hand work over through the Redis queue, and amber
arrows on the first view mark where data reaches an AI model. Faded boxes are planned, not built.

## For anyone: the story

- **[Comeni at a glance](../assets/architecture/index.html#/view/index/)**, the first view:
  Mendel, the Forge and Wiener, the few capabilities in each that explain the product, the
  outside systems each one uses, and what you get at the end. Planned parts (AI memory, a Wiener
  AI, launching on Kubernetes or AWS Batch) are drawn faded. Most boxes open the diagram of the
  code they stand for.
- **[Comeni and its world](../assets/architecture/index.html#/view/world/)**: who uses
  Comeni, and the systems it works with: AI model providers, GitHub, nf-core, Docker on this
  machine, and your data folders, which are read where they are.
- **[How a sentence becomes a pipeline](../assets/architecture/index.html#/view/sentence_to_pipeline/?dynamic=sequence)**:
  from the researcher's description to a saved `pipeline.yml`. It shows where a rule decides
  and where no rule can, so the AI chooses with its reason and the choice is flagged for you.
- **[How a run is watched](../assets/architecture/index.html#/view/watching_a_run/?dynamic=sequence)**: Wiener
  starts Nextflow, records each event as it happens, and the app shows the outcome.
- **[Forging a tool](../assets/architecture/index.html#/view/forging_protocol/)**: how a new
  tool goes from questions to a pull request on the registry. It is drawn from the forge's own
  declaration (`mendel_forge/forging/protocol.py`), so the picture is the machine.

## The four levels

1. **Context.** [Comeni and its world](../assets/architecture/index.html#/view/world/): the
   people, Comeni as one box, and every outside system it talks to.
2. **Containers.** [What Comeni is made of](../assets/architecture/index.html#/view/containers/):
   an overview of the services, the databases, the queue and the outside systems, kept to 16
   boxes by a check. The focused views hold everything else, including every part that can read
   your data folders or control Docker:
   [Mendel](../assets/architecture/index.html#/view/containers_mendel/) (with the inspection
   process and the folders), [Wiener](../assets/architecture/index.html#/view/containers_wiener/)
   (with the run console and each Nextflow run) and
   [the commands](../assets/architecture/index.html#/view/containers_tools/).
3. **Components.** One view per running container, for example the
   [Mendel API](../assets/architecture/index.html#/view/components_comeni_mendel_api/) or
   [the app](../assets/architecture/index.html#/view/components_comeni_web/). As in C4, the
   container is the dashed boundary around its parts. Inside it, *What it starts* holds the parts
   the container starts; the rest are parts those use in the same process. Every arrow is labelled
   with the names imported. The libraries it uses are a row of small boxes with no arrows to them:
   each opens its own view, where the arrows into it are drawn.
   A command or process that is only an entry into one library (the `mendel` command, say)
   opens that library's view instead. Each library has its own view, for
   example the [resolver](../assets/architecture/index.html#/view/library_mendel_resolver/), with
   the packages that use it and the ones it uses beside it, again without arrows across its
   boundary.
   [The packages](../assets/architecture/index.html#/view/packages/) shows what every package
   imports. Code every part uses (error replies, persistence, settings, the job queue, the app
   shell) is left out of these views to keep them readable.
4. **Code.** One view per component, with its public classes and functions, generated when
   the site is built.

**Where it runs:** the
[development](../assets/architecture/index.html#/view/development/) and
[production](../assets/architecture/index.html#/view/production/) deployments, generated from
the Compose files. Each service is shown with the containers it runs, its read-only data mounts
and its Docker access. The optional telemetry services and the docs site each sit in a box of
their own.

## How the model stays true

- **Levels 1 and 2 are written by hand** in `architecture/context.c4` and
  `architecture/containers.c4`. Every arrow out of a container that runs code names the function
  that makes the call (`metadata { via 'module:function' }`), and a check fails if that function
  disappears. Every Compose service must be drawn.
- **Each package describes itself** in `packages/<name>/architecture.yml` (the app in
  `frontend/architecture.yml`): which part of Comeni it belongs to (`part: mendel | forge |
  wiener | shared`, which a component may override), and its components, as groups of modules or
  folders, with a plain description. A check fails if any module or file is in no component, or a
  package names no part.
- **Comeni at a glance is written by hand** in `architecture/glance.c4`. Each capability stands
  for real code (`metadata { stands_for '<element id>' }`). An arrow between two capabilities must
  be backed by an import between the code they stand for, and any other arrow names its call in
  `via`; a check fails otherwise. Planned parts are tagged `#planned` and exempt.
- **Level 3 is generated** by `tools/generate_architecture.py`:
  - what each container runs, read from the routes and jobs it registers;
  - which component uses which, from direct imports;
  - the package-level imports;
  - the engine flows declared on `comeni_flow`.

  These files are committed, and `make docs` fails when they are stale.
- **Level 4** is generated by `make architecture` and `make architecture-site`, and never
  committed. **The deployments** are generated by
  `uv run python tools/generate_architecture.py --deployment` (it needs Docker, and runs after
  `make architecture` has exported the model) and committed; `make architecture` checks them.
- **`make architecture` validates the whole model** (a diagram naming something that no longer
  exists fails), and checks that pure packages stay pure.

To see the built diagrams, run `make architecture-serve`. While editing, `npx likec4 start` in
`architecture/` (after `npm ci`) reloads as you type. To make one HTML file for someone without the wiki, run
`npx likec4 build --output-single-file -o <folder>`.
