# The agent in its own package, `mendel-agent` (#660)

Status: design, for the operator's approval. Grounded in `main` at f0a26cee (after #662).

## Intent

Comeni should have two clearly separate AI packages, each with one direction:

- **out:** `comeni-ai`, Comeni's transport to a model (API key, local endpoint, subscription).
- **in:** `mendel-agent`, the engine's tools and the agents that use them (the builder and the
  forge's agent), served to the builder's turn and to other agents over MCP.

Today the agent is `mendel_api/agent/` (3,208 lines, 20 modules) inside the `mendel-api`
monolith, and the rest of `mendel-api` imports it back, mostly through imports placed inside
functions to dodge the cycle. A reader cannot tell where the agent ends.

## Goals

- `mendel-agent` is a workspace package. It depends on `mendel-api`; `mendel-api` never
  imports it, statically or inside a function.
- No function-level import is left whose only purpose is avoiding the agent cycle.
- An import contract (the architecture check) keeps `mendel-api` from importing `mendel_agent`.
- CLAUDE.md's source map, `architecture.yml` files and the overview diagram show the in and
  out AI packages.

## Non-goals

- No behaviour change. Prompts (`builder.agent.v7`, `forge.agent.v2`), tools, MCP, routes,
  URLs, event formats and the database are unchanged. The OpenAPI document is byte-identical
  apart from ordering the generator does not control (checked by regenerating the client).
- No shared lower "core" package split out of `mendel-api` (the issue's option 2).
- `comeni-ai` gains nothing: the tools act on Mendel's drafts, decisions and database.

## Anti-goals

- A plugin system discovered at run time (entry points). It would hide the dependency the
  issue wants made visible. The composition is written out in code.
- A move that silently drops a route or a job because nothing registered it. The app and both
  workers fail at start if the agent is not composed in (see *Hooks*).

## Approaches (decided)

1. **The agent plugs into a seam in `mendel-api`** — chosen by the operator (2026-12-15).
   `mendel-agent` brings its routes, jobs and MCP mount; the app and workers are composed in
   `mendel-agent`; the few service calls go through a hook the agent registers.
2. *A shared core package* — rejected: touches most of `mendel-api` for the same result.
3. *An enforced folder boundary, no package* — rejected: it does not give the separate package.

## What stays in `mendel-api`

**The stored conversation:** `agent/record.py`, which reads and writes `agent_conversation` /
`agent_event` rows (the models are already `mendel_api.models`). It moves to
`mendel_api/services/agent_record.py`. `services/forge/samples.py` (`read_own`) and the forge
routes' history view read it. It imports nothing from the agent.

## What moves to `mendel-agent`

Everything else in `mendel_api/agent/`, as `packages/mendel-agent/src/mendel_agent/`, keeping
module names: `conversation`, `kinds`, `follow`, `loop`, `chat`, `builder`, `forge`, `tools`,
`read`, `change`, `build`, `data`, `draft`, `ask`, `console`, `direct`, `view`, `mcp`, and the
prompt files `prompt.md`, `forge_prompt.md`, `compaction.md` (package data).

Also moved, because they only drive the agent:

- **Routes.** The agent's endpoints in `routes/authoring.py` (chat, direct, stream, view,
  console) become `mendel_agent/routes/authoring_chat.py`; the forge proposal's conversation
  endpoints in `routes/forge_proposals.py` (turns, stream, say, stop, permit, mode, retry,
  sweep) become `mendel_agent/routes/forge_chat.py`. Paths and response models are unchanged;
  the non-agent parts of both route files stay. The `loop.start_session` call in
  `routes/build.py` and the two `chat.rebuild_for_data` calls in `routes/data.py` go through the
  hook (below) — those routes are not agent routes.
- **`services/forge/drafting.py`**, which opens and queues the forge's conversation, becomes
  `mendel_agent/forge_drafting.py`; its callers are the forge proposal routes and the worker,
  and the ones in `mendel-api` go through the hook.
- **The jobs.** `ai_worker.py` (the conversation jobs) moves whole. From `worker.py`, the jobs
  that import the agent (`chat`, the forge kind registration) move; the rest stays.

## The seam

### The hook

`mendel_api/agent_hook.py` declares a `Protocol` of exactly the calls `mendel-api` makes into
the agent today, and one module-level slot:

```python
class Agent(Protocol):
    def choices(self, owned: ...) -> list[...]: ...              # services/session.py
    def rebuild_for_data(self, draft_id: str, who: str) -> None: ...  # routes/data.py
    def resolve_view(self, draft_id, session_id, who) -> ...: ...    # services/imported.py
    def start_session(self, draft_id: str, who: str) -> str: ...     # build.py, imported.py
    async def open_forge_conversation(self, proposal_id: str) -> ...: ...  # forge services

def agent() -> Agent  # raises AgentNotComposed if nothing registered
def register(found: Agent) -> None
```

The final list is whatever the import scan shows at implementation time; the builder adds a
method per remaining reverse edge and nothing else. `agent()` raising, not returning `None`,
is the anti-goal above: a missing composition is a crash at the first call and at start-up
(below), never a silently skipped rebuild.

### The composition root

- `mendel_api.main.create_app(extra_routers=(), mounts=())` keeps building the app from
  `mendel-api`'s own routers and takes the agent's from its caller.
- `mendel_agent.main` registers the hook implementation, then builds
  `app = create_app(extra_routers=agent_routers, mounts=[mcp_mount])`. At start-up it asserts the
  hook is registered.
- `mendel_agent.worker.WorkerSettings` = `mendel-api`'s job list plus the agent's jobs;
  `mendel_agent.ai_worker.AIWorkerSettings` moves whole.
- **Entrypoints change** to `mendel_agent.main:app`, `mendel_agent.worker.WorkerSettings` and
  `mendel_agent.ai_worker.AIWorkerSettings` in `docker-compose.yml`, `docker-compose.prod.yml`,
  `Dockerfile`'s `CMD`, the Makefile's `client` target, and each `architecture.yml`'s `runs:`.
  Alembic stays under `packages/mendel-api` (the tables are `mendel-api`'s).

## Tests

- `packages/mendel-api/tests/agent/` moves to `packages/mendel-agent/tests/`. Every other test
  file that imports `mendel_api.agent` (58 files at `main` f0a26cee, including the
  `mendel_api_tests` helpers) is repointed. A test that exercises a `mendel-api` route which
  reaches the agent runs against the composed app (`mendel_agent.main`), as it does today in
  effect.
- New: a test that `mendel_api.agent_hook.agent()` raises `AgentNotComposed` when nothing is
  registered, and that the composed app has every route the current app has (route table
  compared against a snapshot taken from `main` before the move — the move's regression guard,
  shown to fail by deleting one agent router from the composition; recorded in the guard ledger).
- New import contract: `mendel_api` may not import `mendel_agent`; the existing architecture
  check runs it.

## Done when

- The goals above hold; `make check`, `make guards` and `make verify` pass, including the MCP and
  agent stream tests; frontend `npx vitest run` and `npx tsc -b` pass with a regenerated client
  that has no route or schema change.
- The dev stack starts with the new entrypoints and a builder conversation and a forge
  conversation each run one turn in the browser.
- CLAUDE.md's source map has a `mendel-agent` row; `CHANGELOG.md` notes the new package.

## Left to the builder

- Exact split of `routes/authoring.py` and `routes/forge_proposals.py` along the agent line.
- Whether `services/forge/samples.py` keeps a function-level import of `agent_record` (it is
  not cycle-driven once the record is in `mendel-api`; make it a top-level import).
- Order of the moves (suggested: record out first; then the hook with all callers repointed
  while the agent still lives in `mendel-api`; then the physical move; then entrypoints).
