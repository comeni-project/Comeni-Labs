# The agent in its own package (#660) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the builder and forge agents out of `mendel-api` into a `mendel-agent` workspace package that depends on `mendel-api`, with `mendel-api` never importing it.

**Architecture:** The stored conversation (`record.py`) stays in `mendel-api` as data. The handful of calls `mendel-api` makes into the agent go through a `Protocol` slot (`mendel_api.agent_hook`) that `mendel-agent` fills. The app and both workers are composed in `mendel-agent`, which adds its routers, jobs and the MCP mount to `mendel-api`'s.

**Tech Stack:** Python 3.12, FastAPI, arq, uv workspace, pytest.

**Spec:** `docs/superpowers/specs/2026-12-15-mendel-agent-package-design.md`

**Execution:** Claude executes this plan itself (CLAUDE.md: subagents only for review), with `superpowers:executing-plans`.

## Global Constraints

- No behaviour change: same URLs, operation ids, prompts (`builder.agent.v7`, `forge.agent.v2`), tools, events and tables.
- `mendel-api` source never imports `mendel_agent`, at top level or in a function.
- No function-level import may remain in `mendel-api` that exists only to dodge the agent cycle.
- Entrypoints become `mendel_agent.main:app`, `mendel_agent.worker.WorkerSettings`, `mendel_agent.ai_worker.AIWorkerSettings`.
- Alembic stays under `packages/mendel-api`.
- Generated clients are rebuilt with `make client`, never hand-edited.
- Database tests run through Make targets (`make test`), never bare `uv run pytest` against `.env`.

## Review Focus

1. **A missing composition swallowed by a broad `except`.** `routes/data.py::_rebuild_after_choice` and `worker.scan_analysis_data` catch `Exception` around the rebuild. If the hook were unregistered, the rebuild would silently not happen. Expected: the app and the worker refuse to start uncomposed. Pinned in Task 3 (`test_uncomposed_app_refuses_to_start`) and Task 5 (`test_worker_startup_requires_the_agent`).
2. **A route lost in the split.** Expected: the composed app serves exactly the routes `main` serves today. Pinned by Task 1's snapshot.
3. **A job lost between the two workers.** Expected: the same function names on the same queue as today, with the two lists still disjoint. Pinned by Task 1's snapshot.
4. **Prompt files not shipped in the wheel.** `prompt.md`, `forge_prompt.md` and `compaction.md` are read by path. Expected: they are package data in `mendel-agent`. Pinned in Task 5 (`test_prompt_files_ship_with_the_package`).
5. **MCP's session manager not started.** A mounted app's lifespan never runs. Expected: `/api/mcp` still answers with a token set. Covered by the existing `test_mcp.py` once it runs against the composed app (Task 5).

---

### Task 1: Snapshot the served surface (regression guard)

**Files:**
- Create: `tests/repo/test_served_surface.py`
- Create: `tests/fixtures/served-surface.json`

**Interfaces:**
- Produces: `served_surface(app, worker, ai_worker) -> dict`, a sorted record of `{"routes": [[method, path, operation_id]...], "worker": [names], "ai_worker": [names]}`. Tasks 3 and 5 repoint the app and workers it reads.

- [x] **Step 1:** Write `test_the_served_surface_is_unchanged`. It builds the surface from `mendel_api.main.create_app()`, `mendel_api.worker.WorkerSettings.functions` and `mendel_api.ai_worker.AIWorkerSettings.functions`, and asserts it equals the fixture. Assert each list is nonempty first. Include the `/api/mcp` mount as `["MOUNT", "/api/mcp", null]`.
- [x] **Step 2:** Generate the fixture from `main` (a `--write` helper in the test module guarded by an env var `SERVED_SURFACE_WRITE=1`). Run it and check the fixture by eye: 18 authoring agent routes, 9 forge conversation routes, `run_agent_turn` and `propose_rules` in `ai_worker`.
- [x] **Step 3:** Run `uv run pytest tests/repo/test_served_surface.py -v`. Expected: PASS.
- [x] **Step 4:** Guard evidence: delete one `include_router` line in `create_app`, then run. Expected: FAIL naming the missing routes. Restore, and record the result in `tests/fixtures/guard-ledger.md`.
- [x] **Step 5:** Commit `test: snapshot the routes and jobs Mendel serves (#660)`.

### Task 2: The stored conversation stays as `mendel_api.services.agent_record`

**Files:**
- Move: `packages/mendel-api/src/mendel_api/agent/record.py` → `packages/mendel-api/src/mendel_api/services/agent_record.py` (with `git mv`)
- Modify: every importer of `mendel_api.agent.record` / `from mendel_api.agent import record` (agent modules, `routes/authoring.py`, `routes/forge_proposals.py`, `services/forge/samples.py`, the tests).
- Move: `packages/mendel-api/tests/agent/test_record.py` → `packages/mendel-api/tests/test_agent_record.py`

**Interfaces:**
- Produces: `mendel_api.services.agent_record` with the same functions as `record.py` today (`events`, `request_stop`, …).

- [x] **Step 1:** `git mv` the module, then repoint imports (`grep -rln "agent import record\|agent.record" packages tests`). In `services/forge/samples.py`, make the import top-level.
- [x] **Step 2:** Run `make test` filtered to `packages/mendel-api/tests/agent packages/mendel-api/tests/forge packages/mendel-api/tests/test_agent_record.py` (`PYTEST_ARGS=...` per the Makefile). Expected: PASS.
- [x] **Step 3:** Commit `refactor(api): the stored conversation is a service, not part of the agent (#660)`.

### Task 3: The hook, with every reverse call through it

**Files:**
- Create: `packages/mendel-api/src/mendel_api/agent_hook.py`
- Create: `packages/mendel-api/src/mendel_api/agent/hook.py` (the implementation; it moves with the agent in Task 5)
- Modify: `services/session.py` (`ai_choices_for_draft`), `services/imported.py` (`_rebuilt`, `open_file`), `routes/data.py` (two `_rebuild…` sites), `routes/build.py` (`open_draft_session`), `worker.py` (`scan_analysis_data`, `check_forge_updates`), `services/forge/updates.py`, `routes/forge_proposals.py` (`open_proposal`), `main.py`
- Test: `packages/mendel-api/tests/test_agent_hook.py`

**Interfaces:**
- Produces, in `mendel_api.agent_hook`:

```python
class AgentNotComposed(RuntimeError): ...

class Agent(Protocol):
    def choices(self, session_id: str) -> list[dict]: ...
    def rebuild_for_data(self, draft_id: str, who: str) -> None: ...
    async def data_scanned(self, draft_id: str) -> None: ...
    def start_session(self, draft_id: str, who: str) -> str: ...
    def rebuilt_view(self, draft_id: str, session_id: str, who: str) -> "ResolvedView": ...
    async def draft_proposal(self, proposal_id: str) -> None: ...

def register(found: Agent) -> None
def agent() -> Agent          # raises AgentNotComposed when nothing is registered
def require() -> None         # the same check, for start-up
```

  `ResolvedView` is imported under `TYPE_CHECKING` from wherever `agent/build.py` takes it. Add a method only if the Step 1 scan finds another reverse edge.
- Produces, in `mendel_api.agent.hook`: `class BuilderAgent` implementing `Agent` by delegating to `chat.choices`, `chat.rebuild_for_data`, `chat.data_scanned`, `loop.start_session`, `build.resolve(ToolContext(...), Nothing())` and `drafting.draft`.

- [x] **Step 1:** Re-scan with `grep -rnE "mendel_api\.agent|from \.+agent" packages/mendel-api/src | grep -v "src/mendel_api/agent/"` and list every remaining edge. Each one is either a hook method or a route or job that moves in Task 4 or 5.
- [x] **Step 2:** Write `test_agent_raises_when_nothing_is_composed` (with the registry cleared, `agent()` raises `AgentNotComposed`) and `test_uncomposed_app_refuses_to_start` (`TestClient(create_app())` used as a context manager raises `AgentNotComposed` when the hook is cleared). Run both. Expected: FAIL (no module).
- [x] **Step 3:** Implement `agent_hook.py` and `agent/hook.py`. Repoint each call site to `agent_hook.agent().<method>(...)`, deleting its function-level `from mendel_api.agent import …`. `create_app`'s lifespan calls `agent_hook.require()` before `_warm`. Until Task 5, `mendel_api.main` and both workers call `agent_hook.register(BuilderAgent())` at module level.
- [x] **Step 4:** Run the hook tests, then `make test` (whole suite) and `tests/repo/test_served_surface.py`. Expected: all PASS.
- [x] **Step 5:** Commit `refactor(api): mendel-api reaches the agent only through agent_hook (#660)`.

### Task 4: Split the agent's routes out of the two route files

**Files:**
- Create: `packages/mendel-api/src/mendel_api/agent/routes/__init__.py`, `authoring_chat.py`, `forge_chat.py`
- Modify: `routes/authoring.py` (keeps `vocabulary`, `fact_history`, `list_calls`), `routes/forge_proposals.py` (keeps every route except the nine conversation routes `record_expected`, `read_conversation`, `follow_events`, `say`, `stop`, `permit`, `set_mode`, `retry`, `withdraw`), `main.py`

**Interfaces:**
- Produces: `authoring_chat.router` and `forge_chat.router` (`APIRouter`) with the same prefixes, tags, operation ids and response models as the routes they replace. The shared request and response models these routes use move with them, unless a route that stays also uses them.

- [x] **Step 1:** Move the 18 agent routes of `routes/authoring.py` (`begin`, `read`, `say`, `answer_question`, `follow_events`, `stop_turn`, `set_mode`, `permission`, `revoke`, `withdraw_message`, `retry_turn`, `reviewed`, `change_authoring`, `correct_fact`, `release_tool`, `edit`, `tidy`, `preview`) and the nine forge conversation routes, unchanged. Include both routers in `create_app`.
- [x] **Step 2:** Run `tests/repo/test_served_surface.py`, then `make client`, then `git diff --stat frontend/`. Expected: the snapshot PASSES. Any client diff is path *order* only; check it with `jq -S . frontend/openapi.json | diff - <(git show HEAD:frontend/openapi.json | jq -S .)`, which should print nothing. Keep the regenerated files if they differ only in order.
- [x] **Step 3:** Run `make test`. Expected: PASS.
- [x] **Step 4:** Commit `refactor(api): the agent's routes in their own modules (#660)`.

### Task 5: Create `mendel-agent` and compose the app and workers there

**Files:**
- Create: `packages/mendel-agent/pyproject.toml` (name `mendel-agent`, version `0.0.3`, deps `mendel-api`, `comeni-ai`, `comeni-core`, `mendel-authoring`, `mendel-resolver`, `mcp>=1.9`; hatch wheel `src/mendel_agent`, the `.md` prompt files included), `README.md`, `architecture.yml`
- Move: `packages/mendel-api/src/mendel_api/agent/*` → `packages/mendel-agent/src/mendel_agent/` (module names kept; `agent/routes/` → `mendel_agent/routes/`; `agent/hook.py` → `mendel_agent/hook.py`)
- Move: `services/forge/drafting.py` → `mendel_agent/forge_drafting.py`
- Move: `ai_worker.py` → `mendel_agent/ai_worker.py`
- Create: `mendel_agent/main.py`, `mendel_agent/worker.py`
- Modify: `mendel_api/main.py` (`create_app(extra_routers: Sequence[APIRouter] = (), mounts: Sequence[tuple[str, ASGIApp]] = (), lifespans: Sequence[Callable[[], AsyncContextManager]] = ())`), with the MCP import and the module-level `app` removed. Also `mendel_api/worker.py` (the `check_forge_updates` job and its forge-kind import move to `mendel_agent.worker`; the `register` call goes).
- Modify: root `pyproject.toml` (dependency and source `mendel-agent`, pytest `pythonpath` adds `packages/mendel-agent/tests`), `uv.lock` (`uv lock`), `docker-compose.yml:146,185,215`, `docker-compose.prod.yml:28` and its worker commands, `Dockerfile:65`, `Makefile:231`, `packages/mendel-api/architecture.yml` (drop `builder_agent`, `mcp`; `runs:` moves)
- Move tests: `packages/mendel-api/tests/agent/` → `packages/mendel-agent/tests/`; repoint the other `mendel_api.agent` importers. The 36 files that use `mendel_api.main` build the app with `mendel_agent.main.create_app()`, through `mendel_api_tests/data.py` where they already do.
- Test: `packages/mendel-agent/tests/test_composition.py`

**Interfaces:**
- Consumes: `agent_hook.register`/`require` (Task 3), `authoring_chat.router` and `forge_chat.router` (Task 4).
- Produces: `mendel_agent.main.create_app() -> FastAPI` (registers `BuilderAgent`, passes both routers, the `("/api/mcp", mcp.app())` mount and the MCP session-manager lifespan) and `mendel_agent.main.app`. Also `mendel_agent.worker.WorkerSettings` (`mendel_api.worker.WorkerSettings.functions` plus `check_forge_updates`; `on_startup` registers then `require()`s, then runs `mendel_api.worker.startup`) and `mendel_agent.ai_worker.AIWorkerSettings` (unchanged list; registers at import).

- [x] **Step 1:** Write `test_prompt_files_ship_with_the_package` (each of `prompt.md`, `forge_prompt.md`, `compaction.md` is found through `importlib.resources.files("mendel_agent")`) and `test_worker_startup_requires_the_agent` (with the hook cleared, `mendel_api.worker.startup` called directly raises `AgentNotComposed`; this is why `mendel_api.worker.startup` itself calls `require()`). Run both. Expected: FAIL.
- [x] **Step 2:** Do the moves with `git mv`, replace `mendel_api.agent` with `mendel_agent` throughout, make `mendel_api.worker.startup` call `agent_hook.require()` first, and write `mendel_agent/main.py` and `worker.py`. Point `tests/repo/test_served_surface.py` at `mendel_agent.main`, `mendel_agent.worker` and `mendel_agent.ai_worker`. The fixture does not change.
- [x] **Step 3:** Run `uv lock`, `uv sync`, then `make test`, `tests/repo/test_served_surface.py` and the new tests. Expected: PASS. `uv lock --check` passes.
- [x] **Step 4:** Run `make client` and check `jq -S` as in Task 4. Expected: no difference.
- [x] **Step 5:** Commit `refactor: the builder and forge agents move to mendel-agent (#660)`.

### Task 6: The boundary guard and the docs

**Files:**
- Create: `tests/guards/test_agent_boundary.py`
- Modify: `CLAUDE.md` (the source map: the agent row becomes `packages/mendel-agent/`, and `comeni-ai` is described as out and `mendel-agent` as in), `CHANGELOG.md` (Unreleased: the new package and the entrypoint change), and the docs that name `mendel_api/agent` or `mendel_api.main:app` (find them with `grep -rn "mendel_api/agent\|mendel_api\.agent\|mendel_api.main:app" docs README.md packages/*/README.md`). Also `docs/superpowers/plans/2026-12-15-mendel-agent-package.md` (tick the steps).
- Modify: the guard ledger.

**Interfaces:** none.

- [x] **Step 1:** Write `test_mendel_api_never_imports_the_agent`. It parses every `.py` under `packages/mendel-api/src` with `ast` and asserts that no `Import` or `ImportFrom` node names `mendel_agent` (nested in functions too, so walk the whole tree). Assert the file list is nonempty.
- [x] **Step 2:** Guard evidence: add `import mendel_agent` inside a function in `mendel_api/services/session.py`, then run. Expected: FAIL naming the file. Revert, and record the result in the ledger.
- [x] **Step 3:** Update the docs. Run `make docs links doc-paths doc-sizes`. Expected: OK.
- [x] **Step 4:** Commit `test(guards): mendel-api never imports mendel-agent; docs (#660)`.

### Task 7: Verify the whole branch

- [x] **Step 1:** `make check`. Expected: pass, including `architecture` with the new `architecture.yml`.
- [x] **Step 2:** `make guards`, then `make verify`. Expected: pass.
- [x] **Step 3:** `cd frontend && npx vitest run && npx tsc -b`. Expected: pass.
- [x] **Step 4:** Rebuild and restart the dev stack's `api`, `mendel-worker` and `ai-worker` (Compose service names) with the new commands. In a browser: a builder conversation runs one turn; with `COMENI_FORGE=on`, a forge proposal's conversation runs one turn. Restore `COMENI_FORGE` afterwards.
- [ ] **Step 5:** Push the branch and open a PR to main that closes #660. Never merge without the operator.

## Deviations (recorded while executing)

- Task 1: routes are read from the app's OpenAPI document (FastAPI 0.165 nests included routers).
- Task 3: `draft_proposal` returns whether the turn was queued; `check_forge_updates` stays in
  `mendel_api.worker` and calls the hook.
- Task 4: `record_expected` stays with the proposal's routes (it is the forge's, not the agent's);
  eight conversation routes moved, not nine.
- Task 5: one `mendel_agent.compose.compose()` for the app and both workers; shared test fixtures
  in `mendel_api_tests/fixtures.py`; the architecture tracer follows a composed factory;
  diagnostics gain an `agent` emitter for MI0106, MI0203, MI0220, MI0232, MI0234 and MI0235.
- Task 7: the dev stack showed the composed worker starting with no jobs: arq reads a settings
  class's own `__dict__`, so `mendel_agent.worker.WorkerSettings` is `mendel-api`'s class, not a
  subclass. The surface snapshot now reads jobs through arq's `get_kwargs`. The slow tests' five
  failures are this host's (no `nextflow` installed; the STAR conformance finding MD0611) and
  touch neither package.
