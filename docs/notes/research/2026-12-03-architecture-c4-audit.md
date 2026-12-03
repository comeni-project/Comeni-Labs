# C4 audit: Comeni level by level, against the revision-2 spec

**2026-12-03.** A second audit, from the C4 side. It starts at each running container's
entry point and asks what that container runs, then groups the code into candidate
components, and compares the result with
[spec revision 2](../../superpowers/specs/2026-12-03-architecture-c4-levels-design.md). The
first audit (by package) is [here](2026-12-03-architecture-audit.md).

**Method.** Entry points come from `docker-compose.yml` commands and console scripts. What
each loads was found with grimp (`find_upstream_modules`, `find_shortest_chain`,
`find_modules_directly_imported_by`). A trial grouping of `mendel_api` was scored for coverage
and for the arrows between its groups. The frontend was listed by folder.

**Verdict.** Levels 1, 2, 4 and deployment match the spec. Level 3 does not, in five ways
(section 5). The worst: **"what a container runs" cannot be read from imports**, because both
workers import their web app.

---

## 1. Level 1: context

| Element | Kind | Evidence | In spec |
|---|---|---|---|
| Researcher | person | the app's Data, Build, Run pages | yes |
| Operator | person | Settings, models, registry following | yes |
| AI model providers | external | `comeni_ai` transports; API key, local endpoint, subscription | yes |
| GitHub: `comeni-registry` | external | `github_publisher`, `github_releases`, `registry_releases` | yes |
| nf-core/modules | external | `mendel_forge.nfcore.source` (a git clone) | yes |
| Container registries | external | `comeni_vendor.images` (tag → digest); runs pull by digest | yes |
| Docker on this machine | external | the Docker socket in `wiener-worker` and `wiener-term` | yes |
| Your data folders | external | read-only mounts in five services | yes |
| Other agents over MCP | external | `mendel_api.agent.mcp`, bearer token | yes |
| OTLP endpoint | external (optional) | `wiener_api.services.telemetry` | yes |

**Matches.**

## 2. Level 2: containers

| Container | How it runs | Entry | Loads (packages) | In spec |
|---|---|---|---|---|
| The app | nginx serving the React build | `frontend/` (`web` service) | (TypeScript) | yes |
| Mendel API | uvicorn | `mendel_api.main:app` (`api`) | 11 (231 modules) | yes |
| Database migrations | runs before the API starts | `alembic upgrade head` in `api`'s and `wiener-api`'s commands | mendel_api / wiener_api models | **no**: a step, not a container; mention on the API boxes |
| Mendel worker | arq | `mendel_api.worker.WorkerSettings` | 11 (232) | yes |
| AI worker | arq | `mendel_api.ai_worker.AIWorkerSettings` | 11 (187) | yes |
| Inspection child | a subprocess per inspection | `comeni_inspect.child` | 1 module, standard library only | yes |
| Local models | Ollama (profile `ai`) | image | n/a | yes |
| Wiener API | uvicorn | `wiener_api.main:create_app` | 4 (75) | yes |
| Event intake | uvicorn, a separate process | `wiener_api.main:create_ingest_app` | **same module as the API** | yes (see 5.3) |
| Run console | uvicorn | `wiener_api.terminal:create_app` | 3 (46) | yes |
| Wiener worker | arq | `wiener_api.worker.WorkerSettings` | 4 (76) | yes |
| Nextflow run | a head process per run, launched by the worker | `wiener_api.services.launcher` | Nextflow + the emitted pipeline | yes |
| `mendel` CLI | console script | `mendel_compiler.cli` | 3 (73) | yes |
| `comeni-vendor` CLI | console script | `comeni_vendor.cli` | 2 (10) | yes |
| Measuring step | inside a pipeline task | `comeni_inspect.measure_cli` | 1 package (5 modules) | yes |
| Stores | Mendel DB, Wiener DB, Redis (db 0 and 1), drafts folder, Wiener artifacts and run folders, forge cache, registry clone, telemetry (optional) | compose, settings | n/a | yes |

**Matches, with one addition:** database migrations run inside the API services' start
commands. Note them on those boxes; they are not containers.

## 3. Level 3: what each container runs

### Mendel API, Mendel worker and AI worker (`mendel_api`, 115 files)

**Entry surfaces, which say what each container runs:**

| Container | Entry surface (declared in code) |
|---|---|
| Mendel API | 11 routers in `create_app` (`/pipeline`, `/pipeline/authoring`, `/data`, `/forge`, `/settings`, `/settings/models`, `/rules`, `/registry`, `/tool-tests`, `/health`, `/attention`), plus MCP at `/api/mcp` |
| Mendel worker | `WorkerSettings.functions`: gates, lost gates, folder scan, catalogue sync, forge tests (run, poll), publish, merge, poll pull requests, cut release, follow registry releases, retention. Six crons |
| AI worker | `AIWorkerSettings.functions`: builder turn, forge drafting, forge chat, forge review, rule proposals |

**Trial components (14), placing every module by its longest prefix:**

| Component | Modules (prefixes) | Libraries it imports directly |
|---|---|---|
| Builder agent | `agent.*` (not MCP), `services.session`, `invocations` | comeni_ai, mendel_authoring |
| MCP server | `agent.mcp` | |
| Drafts and decisions | `routes.authoring`, `services.drafts`, `decisions`, `changes`, `draft_mutations`, `authoring_*`, `blueprint`, `compare`, `gaps`, `explain`, `deletion`, `decision_models`, `authoring.*` | mendel_authoring, mendel_resolver, mendel_compiler, dag_core |
| Pipeline build | `routes.build`, `services.build`, `validate`, `candidates`, `bundle`, `lookup`, `module_page` | mendel_resolver, mendel_compiler |
| Data | `routes.data`, `services.data.*`, `services.inspect`, `services.measurers` | comeni_inspect, mendel_authoring |
| Gates | `services.gates` | mendel_compiler |
| Forge | `routes.forge`, `routes.tool_tests`, `services.forg*`, `forge_*`, `catalogue`, `github_*`, `wiener_runner`, `forge.*` | mendel_forge, comeni_ai, comeni_flow, comeni_vendor, mendel_compiler, mendel_resolver |
| Registry | `routes.registry`, `services.registry`, `declared`, *`registry_choices`, `registry_releases`* | mendel_resolver, mendel_compiler |
| Rules learning | `routes.proposals`, `services.proposals`, `rules_ai`, `rules.*` | mendel_resolver, comeni_ai, comeni_flow |
| Settings and models | `routes.settings`, `routes.model_setup`, `services.settings_*`, `installation`, `models`, `probe`, `chatgpt_signin`, `reports`, `settings` | comeni_ai |
| Retention | `services.retention`, `visits` | |
| Errors and health | `main`, `refusals`, `routes.health`, `routes.attention`, `services.attention`, `identity` | |
| Persistence | `db`, `models`, `shapes`, `migration_data.*`, `decision_migration` | |
| Job queue | `jobs`, `worker`, `ai_worker` | mendel_forge |

**Scores.**
- **Coverage:** all modules but 4 were placed. The 4 were package roots plus
  `registry_choices` and `registry_releases`. The coverage guard in the spec would have caught
  them.
- **Arrows:** **82 of a possible 182** direct arrows between the 14 groups. Most point at
  cross-cutting groups: errors (`refusals` is imported by 9 modules), persistence, settings and
  the job queue. Drawn as they are, the level-3 view is a hairball.

### Wiener API, event intake, run console and Wiener worker (`wiener_api`, 26 files)

| Container | Entry surface | Candidate components |
|---|---|---|
| Wiener API | `create_app`: `/artifacts`, `/runs/*`, `/runs/{id}/stream`, `/settings`, `/retention/last`, `/api/health` | Artifacts; Runs (submit, read, cancel, delete); Live stream; Results and measured facts; Settings; Retention |
| Event intake | `create_ingest_app`: `POST /events/{run_id}/{secret}` | Event intake (admit, fold, record, publish) |
| Run console | `terminal.create_app`: console and shell WebSockets, commands, exec | Terminals |
| Wiener worker | `WorkerSettings.functions`: launch, requeue, heartbeat; crons heartbeat, retention, clear ended work | Launcher; Heartbeat and lost runs; Retention |
| (shared) | `db`, `models`, `repository`, `shapes`, `settings`, `task_query` | Persistence (cross-cutting) |

### The app (`frontend/src`, about 190 files)

| Folder | Files | Candidate component |
|---|---:|---|
| `app/` | 15 | App shell and navigation |
| `home/` | 10 | Home |
| `analysis/` | 39 | Data and Run pages |
| `build/` | 47 | Build (conversation and canvas) |
| `registry/` | 26 | Registry |
| `forge/` | 21 | Forge |
| `preferences/` | 15 | Settings |
| `wiener/` | 2 | Run client |
| `api/` | 3 | API clients (generated) |
| `ui/` | 10 | Shared UI (cross-cutting) |

**The spec has no level 3 for the app.**

### The other containers

- **Inspection child, measuring step, both CLIs:** each is one library's entry point. Their
  level 3 is that library's components: comeni-inspect, comeni-inspect, mendel-compiler and
  comeni-vendor respectively.
- **Nextflow run:** its inside is the pipeline that was built for that analysis, not code in
  this repository. No level-3 view; the box links to the emit and gates description.
- **Stores:** C4 gives data stores no components.

## 4. Libraries

| Library | Pure | Also the entry of a container | Candidate components |
|---|---|---|---|
| comeni-core | yes | no | declared, goal, plan, artifact, spell, settings, egress, logic, diagnostics |
| mendel-resolver | yes | no | router, premises, resolution (tiers), rules, at-run, replay, rule judging, layers, validate, diff |
| mendel-compiler | yes | **yes**: `mendel` CLI | emit, gates, conformance, registry lint, pipeline file, decisions report and README, tool docs, CLI |
| mendel-authoring | yes | no | decisions, intent, blueprint, reviews |
| mendel-forge | mostly | no | nf-core catalogue, catalogue state, forging (model, rules, flow, validate, assemble), testing, publishing, releases |
| comeni-flow | yes | no | protocol, interpreter, drawing |
| comeni-ai | no | no | access, validated generation, closed choices, agent transport, prompts, recordings |
| comeni-inspect | no | **yes**: child, server runner, measuring step | wire, child, core pass, runners, harness (test support) |
| comeni-vendor | no | **yes**: `comeni-vendor` CLI | fetch and check, image digests, CLI |
| wiener-core | yes | no | events, state fold, policy, views (overview, timeline, series, spans, graph), measured |
| dag-core | yes | no | (one component: layout) |

**Unreached by any container:** 40 modules. Most are package `__init__` roots. The rest are
test support (`comeni_ai.recorded`, `comeni_inspect.harness`) and migration data. The
coverage guard must let these sit in components tagged `#test-support` or `#migrations`.

## 5. Where the spec and the code disagree

| # | The spec says | The code shows | Amendment |
|---|---|---|---|
| 5.1 | A container runs every component reachable from its entry module's imports | `mendel_api.worker` imports `mendel_api.main` (for `_warm`), and `wiener_api.worker` imports `wiener_api.main`. Following imports, each worker "runs" every web route. Imports are dense: a `mendel_api.services` module reaches a median of 100 modules | **Read what a container runs from its declared entry surface**: the routers `create_app` includes, the functions in `WorkerSettings.functions` and `cron_jobs`, the ingest and terminal apps. Then follow **direct** imports one level, to the components and libraries those use. All of this can be read statically from the AST |
| 5.2 | A library is a package that no container runs as its entry point | mendel-compiler (`mendel`), comeni-vendor (`comeni-vendor`) and comeni-inspect (child, runner, measuring step) are libraries **and** entry points | A library is a package other packages import. A library's file may also declare `runs` |
| 5.3 | `runs` maps a container to an entry **module** | The Wiener API and the event intake are two processes from **one** module (`create_app`, `create_ingest_app`) | `runs` names `module:function`, the form Compose uses |
| 5.4 | A level-3 view shows the container's components and the library components they use | 82 of 182 arrows among 14 Mendel groups, mostly into errors, persistence, settings and the queue | Tag `#crosscutting` components (errors, persistence, settings, job queue, shared UI). Level-3 views hide them by default; each component's description lists what it uses |
| 5.5 | Level 3 is generated for Python packages only | The app has 10 clear areas and no level 3 | Add `frontend/architecture.yml` (folders as components) and read its imports with a small TypeScript import scan |
| 5.6 | Every module belongs to exactly one component | 40 modules are run by nothing: package roots, test support, migration data | Package roots belong to their package. Test support and migrations get tagged components the views hide |
| 5.7 | (not mentioned) | Migrations run at API start (`alembic upgrade head`) | Note them on the API containers; not a container |
| 5.8 | One level-3 view per container | The inspection child, measuring step and both CLIs are thin entries into one library | Their level 3 is that library's view (link to it), not a separate view |

## 6. What matches

- Level 1 as written.
- Level 2 as written: the head process, inspection child, both CLIs, the measuring step and
  separate stores are all real, each with its own entry or process.
- Libraries as their own elements, drawn once.
- Level 4 generated at build time.
- Deployment generated from Compose: the services, profiles, read-only data mounts and Docker
  socket mounts are all in the Compose files.
- Component sizes: 14 for `mendel_api`, about 9 for `wiener_api`, 3 to 10 per library, 10 for
  the app. Inside the spec's ranges, except `mendel_api` at 14 (the spec said 15 to 20) and
  the resolver at 10 (the spec said 3 to 8). Both are fine.
