# C4 audit: Comeni level by level, against the revision-2 spec

**2026-12-03.** An audit from the C4 side, against
[spec revision 2](../../superpowers/specs/2026-12-03-architecture-c4-levels-design.md). The
first audit (by package) is [here](2026-12-03-architecture-audit.md).

## Method

- **Containers:** entry points come from `docker-compose.yml` commands, console scripts and
  subprocess launches.
- **Level-2 arrows:** each arrow was traced **to a call site**: the function that does the
  network or process I/O, then who calls it, then which registered route or job reaches that
  caller. Imports alone were not trusted (see 5.1).
- **Level 3:** a trial grouping for every package was scored with grimp. The scores are
  coverage (modules left unplaced) and arrows between groups (direct imports), with and without
  cross-cutting groups.
- **The app:** relative TypeScript imports between `frontend/src` folders, and the API paths
  it calls.
- **Deployment:** both Compose files read.

**Verdict:**
- Levels 1, 2 and 4 match the spec in their elements.
- Several level-2 arrows in today's model are wrong or missing (section 2b).
- Level 3 is feasible and readable once cross-cutting code is hidden, but the spec's way of
  computing "what a container runs" is wrong (5.1).
- Deployment needs Compose's own merge (5.10).
- Eleven amendments in total, in section 5.

---

## 1. Level 1: context

| Element | Kind | Traced to | In spec |
|---|---|---|---|
| Researcher | person | the app | yes |
| Operator | person | Settings, model setup, registry following | yes |
| AI model providers | external | prompts: `comeni_ai.client`, used only by AI-worker jobs. No prompt: `services.probe` (lists models) and `services.chatgpt_signin` (device sign-in), both from API routes | yes |
| GitHub: `comeni-registry` | external | `github_publisher` (git + REST: publish, merge, cut release); `github_releases` (read releases: follow, cut) | yes |
| nf-core/modules | external | `mendel_forge.nfcore.source` (blobless `git clone`), from the catalogue sync job; also `comeni_vendor.ops` (`git clone`) from the `comeni-vendor` CLI | yes |
| Container registries | external | `comeni_vendor.images` (tag → digest), **only from the `comeni-vendor` CLI**. Runs pull by digest through Docker | yes; **Mendel never contacts them** |
| Docker on this machine | external | `wiener_api.services.launcher` (Nextflow starts task containers); `wiener_api.terminal` (subprocess, socket mounted) | yes |
| Your data folders | external | read-only mounts in api, mendel-worker, ai-worker, wiener-worker, wiener-term | yes |
| Other agents over MCP | external | `mendel_api.agent.mcp` in the API | yes |
| OTLP endpoint | external (optional) | `wiener_api.services.telemetry.export`, called from `projection.record`, which the **event intake** runs | yes |

## 2. Level 2: containers

### 2a. The containers

| Container | Process | Entry | In spec |
|---|---|---|---|
| The app | nginx + React build | `frontend/`; nginx routes `/api/runs`, `/api/artifacts` and `/api/wiener` to Wiener, `/api/runs/*/terminal/` to the run console, and the rest of `/api/` to Mendel | yes |
| Mendel API | uvicorn | `mendel_api.main:app`; runs `alembic upgrade head` first | yes; note migrations |
| Mendel worker | arq | `mendel_api.worker.WorkerSettings` (12 jobs, 6 crons) | yes |
| AI worker | arq | `mendel_api.ai_worker.AIWorkerSettings` (5 jobs) | yes |
| Inspection child | subprocess | `python -m comeni_inspect.run`, which uses `child` and `core`, all standard library (corrected 2026-12-04: the process runs `run`, not `child`) | yes |
| Local models | Ollama, profile `ai` | image | yes |
| Wiener API | uvicorn | `wiener_api.main:create_app`; migrations first | yes |
| Event intake | uvicorn, own process | `wiener_api.main:create_ingest_app` | yes |
| Run console | uvicorn | `wiener_api.terminal:create_app` | yes |
| Wiener worker | arq | `wiener_api.worker.WorkerSettings` | yes |
| Nextflow run | `subprocess.Popen` per run | `wiener_api.services.launcher._spawn` | yes |
| `mendel` CLI | console script | `mendel_compiler.cli` | yes |
| `comeni-vendor` CLI | console script | `comeni_vendor.cli` (`add`, `check`, pin containers) | yes |
| Measuring step | inside a pipeline task | `comeni_inspect.measure_cli` | yes |
| Stores | Mendel DB, Wiener DB, Redis (db 0 and 1), drafts folder, Wiener artifacts and run folders, forge cache, registry clone (written by registry following), telemetry (optional) | | yes |

### 2b. The arrows, each traced to a call site

| From → to | What happens (call site) | Today's model |
|---|---|---|
| App → Mendel API | the rest of `/api/` (generated client) | ok |
| App → Wiener API | `/api/runs`, `/api/artifacts`, `/api/wiener/*`; WebSocket `/runs/{id}/stream` | ok, but the stream is not named |
| App → Run console | `/api/runs/*/terminal/` (WebSockets) | ok |
| Mendel API → job queue | `jobs.enqueue`: builder turn, gate, folder scan, catalogue sync, forge tests, forge drafting, forge chat, forge review, release | ok |
| Mendel API → inspection child | `routes/data.py` inspects one sample on request; `data.edits` and `data.references` when a fix or reference changes | ok |
| **Mendel API → AI model providers** | **no prompt**: `probe.listed` / `probe.answers` (model setup); `chatgpt_signin` (device sign-in) | **missing** |
| Mendel API → registry clone | `services.registry` loads layers, plus a local `git describe` | ok |
| Mendel worker → inspection child | `data.scan` during the folder scan | **missing** |
| **Mendel worker → nf-core** | catalogue sync: `NfCoreSource` blobless clone | **missing** |
| Mendel worker → GitHub | `forge_publish` (publish, merge, poll pull requests) and `forge_releases` (cut) through `github_publisher`; `registry_releases.follow` reads releases | ok |
| **Mendel worker → registry clone** | `registry_releases.follow` downloads a release into `registries_root` | **missing** |
| Mendel worker → Wiener API | `forge_tests.submit_all` / `green` / `state` through `wiener_runner` | ok |
| Mendel worker → Nextflow (gates) | `gates.execute` → `mendel_compiler.gates` (Nextflow lint, preview, stub, test as subprocesses) | **missing** |
| AI worker → AI model providers | builder turn (`agent.loop`), forge drafting and chat (`forging_ai`), forge review, rule proposals (`rules_ai`) | ok |
| AI worker → inspection child | agent tool `apply_fix` → `data.edits.change` | **missing** |
| AI worker → databases, queue | records turns, decisions, invocations | ok |
| Wiener API → artifacts and run folders | `artifacts.store`; `launcher.write_params`, `results_dir` | **missing** |
| Wiener API → job queue | queues launches | ok |
| Wiener API → Redis stream | `stream.last_id`, WebSocket read | partly |
| Wiener worker → Nextflow run | `launcher._spawn` (`Popen`) | ok ("through Nextflow") |
| Nextflow run → event intake | weblog `POST /events/{run_id}/{secret}` | ok, but drawn from the worker |
| Nextflow run → Docker | task containers, pulled by digest | ok, but drawn from the worker |
| Event intake → Wiener DB, Redis stream | `projection.record` → `stream.publish` | ok |
| **Event intake → OTLP endpoint** | `telemetry.export` inside `projection.record` | **missing** |
| Run console → Docker, run folders | `subprocess.run` (exec, shell) in the run's `work/` | ok |
| `comeni-vendor` CLI → nf-core, container registries | `git clone`; image digests | **missing** |
| `mendel` CLI → registry layers, files | build, upgrade, emit, publish, lint, conformance, docs | **missing** |

## 3. Level 3: components, scored

**Cross-cutting** means code every other part uses: error replies, persistence, settings, the
job-queue plumbing, the app shell and its API client. Hiding it is how C4 diagrams stay
readable; each component's description still says what it uses.

| Package | Components | Unplaced modules | Arrows (all) | Arrows (cross-cutting hidden) | Readable? |
|---|---:|---|---:|---:|---|
| `mendel_api` | 15 | package roots only | 84 of 210 | **25** | yes, hidden |
| `wiener_api` | 10 | package roots only | 34 of 90 | **14** | yes, hidden |
| `frontend` | 10 | root files (`main.tsx`) | 40 | about 15 (api, ui, app hidden) | yes, hidden |
| mendel-resolver | 11 | none | 19 of 110 | 19 | yes |
| mendel-compiler | 7 | none | 11 of 42 | 11 | yes |
| comeni-core | 10 (+ `review`) | **`review/`: missed by my grouping**; the guard would catch it | 30 of 90 | 14 | yes |
| mendel-forge | 5 | none | 1 of 20 | 1 | yes |
| wiener-core | 5 | none | 6 of 20 | 6 | yes |
| comeni-ai | 6 | none | 7 of 30 | 7 | yes |
| mendel-authoring | 4 | none | 6 of 12 | 6 | yes |
| comeni-inspect | 4 | none | 4 of 12 | 4 | yes |
| comeni-flow, comeni-vendor, dag-core | 2 to 3 each | none | small | small | yes |

**The trial groupings:**
- **`mendel_api`:** builder agent, MCP server, drafts and decisions, pipeline build, data,
  gates, forge, registry, rules learning, retention. Cross-cutting: errors and health, app,
  settings and models, persistence, job queue.
- **`wiener_api`:** artifacts, runs, live stream, event intake, launcher, terminals, retention.
  Cross-cutting: persistence, settings, app and jobs.
- **The app:** app shell, home, Data and Run (`analysis/`), Build, Registry, Forge, Settings
  (`preferences/`), Run client (`wiener/`). Cross-cutting: API client (`api/`), shared UI
  (`ui/`).
- **The libraries:** as in [the package audit](2026-12-03-architecture-audit.md), section 2.

**Which container runs which component** comes from entry surfaces: registered routers and
jobs.
- **Mendel API:** app, builder agent (chat start), MCP, drafts and decisions, pipeline build,
  data, forge (routes), registry, rules learning, settings and models, health.
- **Mendel worker:** gates, data (scan), forge (catalogue, tests, publish, merge, releases),
  registry (follow), retention.
- **AI worker:** builder agent (turn), forge (drafting, chat, review), rules learning
  (proposals).
- **Wiener API:** artifacts, runs, live stream, settings, retention (last sweep).
- **Event intake:** event intake.
- **Run console:** terminals.
- **Wiener worker:** launcher, retention.

## 4. Level 4 and deployment

- **Level 4:** public classes and functions per component, from the AST, as the spec says.
  Nothing found against it.
- **Deployment:** `docker-compose.prod.yml` is an **overlay**. It uses Compose's `!reset` tag
  and required variables (`${…:?}`), and plain YAML cannot read it. There are two more
  overlays: `forget` and `ollama-rocm`. See 5.10.

## 5. Amendments to the spec

| # | The spec says | The code shows | Amendment |
|---|---|---|---|
| 5.1 | A container runs every component reachable from its entry module's imports | Both workers import their web app's `main` for a helper (`mendel_api.worker` → `_warm`; `wiener_api.worker` → `main`). Even without that, imports show what a container **loads**, not what it **calls**: the API loads the GitHub publisher and gate runner, which only run as worker jobs | **Read "runs" from entry surfaces**: routers in `create_app`, functions and crons in `WorkerSettings`, the ingest and terminal apps. A component runs in a container if it holds one of that container's handlers. Statically readable from the AST |
| 5.2 | A library is a package no container runs as its entry | mendel-compiler, comeni-vendor and comeni-inspect have entries | A library is a package other packages import; it may also declare `runs` |
| 5.3 | `runs` maps a container to an entry module | Wiener API and event intake are two apps in one module | `runs` names `module:function`, the form Compose uses |
| 5.4 | Level-3 views show components and the library components they use | Arrows: 84 (Mendel), 34 (Wiener), 40 (app) | Tag `#crosscutting`; hidden in views by default (leaves 25, 14 and about 15) |
| 5.5 | Level 3 for Python only | The app has 10 areas, 40 arrows, readable when hidden | Add `frontend/architecture.yml` and a TypeScript import scan |
| 5.6 | Every module in exactly one component | Package roots, test support (`comeni_ai.recorded`, `comeni_inspect.harness`), migration data | Roots belong to their package; tagged components for test support and migrations |
| 5.7 | (not mentioned) | Migrations run at API start | A note on both API containers |
| 5.8 | One level-3 view per container | The inspection child, measuring step and both CLIs are thin entries into one library | Link to that library's view |
| 5.9 | Level 2 arrows are hand-written and checked only for existence | Today's model misses 10 traced arrows and misattributes 2 (section 2b) | Add them. **Each hand-written level-2 arrow cites its call site** (`metadata { via 'module.function' }`), and a guard checks that the function exists, so a renamed or deleted call breaks the check |
| 5.10 | Deployment read from the Compose files | The production file is an overlay with `!reset`; four Compose files in all | Generate deployment from `docker compose -f … config` (merged, with placeholder values for required variables), for development and production. Overlays `forget` and `ollama-rocm` are notes, not environments |
| 5.11 | Container runs are computed | Following imports is still useful for **uses** arrows between components | Keep grimp for `uses` (direct imports only), never for `runs` |

## 6. What matches

- Levels 1 and 2 elements, level 4, libraries as their own elements, and the per-package
  `architecture.yml`.
- Components per package within or near the spec's sizes: `mendel_api` 15, `wiener_api` 10,
  the app 10, libraries 2 to 11.
- The coverage guard is necessary: it would have caught the 2 unplaced `mendel_api` modules
  and comeni-core's `review/` in these trials.
