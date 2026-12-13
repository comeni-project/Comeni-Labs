# The forge for every registry piece: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make every kind of registry piece one `PieceKind` behind one interface, with tool forging
as its first kind, so that later slices add codecs, formats and measurers to the same forge.

**Architecture:**
- Slice 1 adds `mendel_forge/pieces/` (kinds, refs, ports, the tool kind) and re-keys the
  `Proposal` from nf-core module paths to `PieceRef`s.
- It also re-keys the store's tables and every caller: services, the agent, MCP, routes and the
  page.
- Behaviour is unchanged: a tool proposal works exactly as before. Slices 2–4 are checkpoints here,
  each detailed before it starts.

**Tech Stack:** Python 3.12, pydantic, SQLAlchemy and Alembic, FastAPI; React and TypeScript.

**Spec:** `docs/superpowers/specs/2026-12-11-forge-pieces-design.md`

## Global Constraints

- `mendel-forge`'s domain stays pure: `pieces/` does no I/O.
- The set of kinds is closed: `KindName` has `tool`, `codec`, `format`, `code_measurer` and
  `tool_measurer`. Only `tool` is registered in `KINDS` in slice 1.
- A `PieceRef` writes as `"<kind>:<id>"` (`tool:star/align`). That is how it is stored, and how a
  proposal's drafts are keyed.
- **No behaviour change in slice 1.** Every existing forge test keeps its assertions; only names
  and keys move (`module` → `piece`, `tool` → `subject`).
- CLAUDE.md applies:
  - one pytest at a time
  - `make check` and `make guards` before the slice ends
  - `make client` after an API change
  - migrations refuse to downgrade
  - database tests run as
    `MENDEL_TEST_DATABASE_URL=postgresql+psycopg://mendel:mendel@127.0.0.1:5442/mendel uv run pytest <path> -q`

## Review Focus

1. **An existing proposal after the migration** (from adaptations or from slice 2a): it opens,
   reads, assembles and publishes as before. Pinned by Task 1.3's migration test.
2. **A `PieceRef` id holding `:` or `/`** (`tool:star/align`): it parses back to the same ref.
   Only the first `:` splits. Pinned in Task 1.1.
3. **The update policy** still groups by tool and opens `tool:` refs. An open update still
   rebases. Pinned in Task 1.2's policy tests, which are re-keyed but keep their assertions.
4. **A kind that isn't registered yet** (`format` in slice 1): asking `KINDS` for it, or opening a
   proposal of it, is refused with a code, never a `KeyError` 500. Pinned in Task 1.1 and
   Task 1.3.
5. **The page and the chat with a re-keyed view** (`pieces`, each with `kind` and `id`): the
   dashboard and proposal page draw as before. Pinned by Task 1.4's component tests.

---

## Slice 1: kinds, with tool as the first

### Task 1.1: The pieces model

**Files:**
- Create `packages/mendel-forge/src/mendel_forge/pieces/__init__.py` and `pieces/kinds.py`
- Create `packages/mendel-forge/src/mendel_forge/pieces/tool.py`
- Create `packages/mendel-forge/tests/test_pieces.py`

**Interfaces (produces):**
- `KindName(StrEnum)`: `TOOL="tool"`, `CODEC="codec"`, `FORMAT="format"`,
  `CODE_MEASURER="code_measurer"`, `TOOL_MEASURER="tool_measurer"`.
- `PieceRef(kind: KindName, id: str)`, frozen pydantic:
  - `__str__` gives `"kind:id"`
  - `PieceRef.parse(text) -> PieceRef` splits on the first `:` and refuses an unknown kind or an
    empty id with `Refused(coded("MF0538", …))`
- Ports, each frozen, plus `Port` (their union) and `Signature(consumes: tuple[Port, ...],
  produces: tuple[Port, ...])`:
  - `Bytes()`
  - `Records(shape: RecordShape)`
  - `ToolOutput(contract: str, port: str)`
  - `Measurement(id: str)`
  - `FileType(type_id: str)`
- `Grammar(key: re.Pattern, pieces: frozenset[str], depends: dict[str, frozenset[str]])`.
- `PieceKind`, a Protocol:
  - `name: KindName`
  - `grammar: Grammar`
  - `signature(values: dict[str, JsonValue]) -> Signature`
  - `place(ref: PieceRef) -> PurePosixPath`
- `KINDS: dict[KindName, PieceKind]` and `kind_of(name) -> PieceKind`. `kind_of` refuses an
  unregistered kind with `MF0538`.
- `ToolKind`:
  - `grammar` is `draft.KEY`, the tool's `Piece` values, and `draft.DEPENDS`.
  - `signature` reads `contract:input:*` values' `type_id`s as `FileType` consumes, and
    `contract:output:*` as `FileType` produces.
  - `place` returns `tools/nf-core/<id>`.
- Declare `MF0538` ("no such kind of piece, or not yet") in `diagnostics.yml`; run `make docs`.

- [x] **Step 1: Write the tests.**
  - `test_a_ref_round_trips_with_slashes_and_colons`: `PieceRef.parse("tool:a/b:c")` gives
    `id == "a/b:c"`, and `str(...)` gives the same text back.
  - `test_an_unknown_or_unregistered_kind_is_refused_with_MF0538`: `parse("weird:x")` and
    `kind_of(KindName.FORMAT)`.
  - `test_the_tool_kind_reads_its_signature_from_the_contract_items`: inputs
    `{"contract:input:reads": {"type_id": "reads.fastq"}}`, output `alignment.bam`, give
    `consumes == (FileType("reads.fastq"),)`.
  - `test_the_tool_kind_places_under_tools`: `tools/nf-core/star/align`.
- [x] **Step 2: Run** `uv run pytest packages/mendel-forge/tests/test_pieces.py -q`. Expected: it
  fails on the missing import.
- [x] **Step 3: Implement it, and declare `MF0538`.**
- [x] **Step 4: Run it, then `make docs`.** Expected: PASS, and the docs are fresh.
- [x] **Step 5: Commit** `feat(forge): kinds of registry piece, tool the first`.

### Task 1.2: The draft and the proposal re-keyed

**Files:**
- Modify `proposals/draft.py`, `proposals/proposal.py` and `proposals/policy.py`
- Modify their tests (`test_proposal_draft.py`, `test_proposal.py`, `test_proposal_policy.py`)

**Interfaces:**
- Consumes: 1.1's `PieceRef`, `KindName`, `kind_of`.
- Produces:
  - `ContractDraft` gains `kind: KindName = KindName.TOOL`. `apply` takes its key grammar and
    `DEPENDS` from `kind_of(self.kind).grammar`. `Item.piece` becomes `str`, and `piece_of` uses
    the grammar. `reopen(piece: str, *, itself=False)`.
  - `Proposal`:
    - `tool` becomes `subject: str`
    - `modules` becomes `pieces: tuple[PieceRef, ...]`
    - `drafts` becomes `dict[str, ContractDraft]`, keyed by `str(ref)`
    - `change(piece: PieceRef, command)`, `rebase(change, touched: dict[str, set[str]])` (keyed
      by `str(ref)`), and `open(id, subject, pieces, reason, …)`
    - `accept_unchanged(registry: dict[str, dict[str, JsonValue]], by)`, keyed by `str(ref)`
    - `ready()` messages name `str(ref)`
  - `ModuleChange` keeps `module` (an nf-core path, since updates are about tools).
    `Proposal.open` for an update builds `PieceRef(KindName.TOOL, change.module)` refs.
  - `policy.Open(tool, change)` is unchanged: the policy groups by tool, as today.
- [x] **Step 1: Re-key the three test files.** Change every `"fastp"` draft key to
  `"tool:fastp"`, and every `change("fastp", …)` to `change(PieceRef(KindName.TOOL, "fastp"), …)`.
  Keep every assertion's meaning. Add
  `test_a_draft_takes_its_key_grammar_from_its_kind`: a tool draft refuses `format:id`
  (`MF0506`).
- [x] **Step 2: Run** `uv run pytest packages/mendel-forge/tests -q`. Expected: the re-keyed
  tests fail.
- [x] **Step 3: Implement it.**
- [x] **Step 4: Run them.** Expected: all of `mendel-forge` passes.
- [x] **Step 5: Commit** `refactor(forge): a proposal holds pieces, not nf-core modules`.

### Task 1.3: The store, the migration and every API caller

**Files:**
- Modify `models.py`, and add a new migration (down_revision `f2b7d4a9c318`)
- Modify `services/forge/{store,proposals,testing,publishing,drafting,updates}.py`
- Modify `agent/forge.py`, `agent/mcp.py` and `routes/forge_proposals.py`
- Modify the forge tests under `packages/mendel-api/tests/forge/` and
  `tests/infrastructure/test_models.py`
- Create `tests/infrastructure/test_forge_pieces_migration.py`

**Interfaces:**
- Consumes: 1.2.
- Produces:
  - Tables:
    - `forge_proposal.tool` becomes `subject`
    - `forge_proposal_module` becomes `forge_proposal_piece(proposal, piece, position)`
    - `forge_proposal_item.module` and `forge_proposal_revision.module` become `piece`
    - every stored value becomes `'tool:' || module`
    - the indexes and constraints are renamed to match
  - Services take `PieceRef` or its string where they took a module path:
    - `proposals.change(proposal_id, piece: str, command)` (the string is parsed)
    - `module_folder(path)` stays, called with `ref.id` for tool refs
  - The view: `ForgeModuleView` becomes `ForgePieceView(kind, id, items, waiting)`, and
    `ForgeProposalView.modules` becomes `pieces`. `DecideForgeItem.module` becomes `piece`
    (`"tool:star/align"`). `ProposalSummary.modules` becomes `pieces` (strings), and `tool`
    becomes `subject`.
  - The agent: the forge tools' `module` arguments stay nf-core paths (the model talks about
    tools); `ForgeItemLine.module` becomes `str(ref)`. MCP is unchanged in its arguments.
  - Opening a proposal of an unregistered kind is refused (`MF0538`, 422).
- [x] **Step 1: Write the migration test** (the pattern of
  `test_adaptations_become_proposals.py`). At `f2b7d4a9c318`, insert a proposal with a module
  `star/align`, one item and one revision. After the upgrade:
  - `forge_proposal_piece.piece == "tool:star/align"`
  - the item's and revision's `piece == "tool:star/align"`
  - `forge_proposal.subject == "star"`
- [x] **Step 2: Run it.** Expected: it fails.
- [x] **Step 3: Write the migration and models, then re-key the services, agent, MCP and
  routes.** Re-key the forge tests' fixtures and request bodies (`"module": "star/align"`
  becomes `"piece": "tool:star/align"`) without changing what they assert. Add
  `test_opening_an_unregistered_kind_is_refused` to `test_proposal_routes.py`.
- [x] **Step 4: Run `make test-db`, then each forge test file and `test_models.py`, one at a time,
  then `make client`.** Expected: all pass.
- [x] **Step 5: Commit** `refactor(forge): proposals keyed by piece, in the store and the API`.

### Task 1.4: The page re-keyed, and the whole check

**Files:** modify `frontend/src/forge/{api.ts,Dashboard.tsx,ProposalPage.tsx,ForgeChat.tsx,Forge.test.tsx}`.

- [x] **Step 1: Re-key `Forge.test.tsx`'s fixtures** (`modules` becomes `pieces` with `kind` and
  `id`; `tool` becomes `subject`), keeping each assertion.
- [x] **Step 2: Run** `cd frontend && npx vitest run src/forge`. Expected: the tests fail.
- [x] **Step 3: Re-key the page.**
  - A piece's heading shows its id, and its kind when it isn't `tool`.
  - Decisions send `piece: "<kind>:<id>"`.
  - The `@` items in the chat use `"<kind>:<id>:<key>"`.
- [x] **Step 4: Run vitest and `npx tsc -b`, then `make check` and `make guards`, regenerating
  the architecture.** Then do a browser walk on the dev stack (forge on, migrated): the dashboard
  and a proposal draw as before. Expected: all pass.
- [x] **Step 5: Commit** `refactor(frontend): the forge's page keyed by piece`.

## Slice 2: the scaffold, verify and the measuring kinds

Detailed before it starts.
- `Files`, `Sample`, the template-method `scaffold`, and composable `checks`.
- `CodecKind`, `FormatKind` and `CodeMeasurerKind` on `comeni_core.declared.inspection`'s
  models, with their TODO slots and golden examples proven in `comeni_inspect`'s sandboxed child.
  The format's decoys are other formats' fixtures.
- `ToolKind.scaffold` and `ToolKind.prove`, wrapping `write_layer` and assembly.
- The writer (refuses traversal and symlinks; writes into scratch and shows a diff on a non-empty
  folder).
- The facade `pieces.service` (`kinds`, `new`, `verify`, `chains`), and the CLI `comeni-forge`
  (`kinds`, `new`, `verify`, `chains`, all with `--json`).

## Slice 3: proposals for the new kinds

Detailed before it starts.
- Assembly and publishing per kind (`place`), and a changed piece bumping its version.
- The page shows a piece's code slots as code with Accept and Change.
- The agent's `scaffold_piece` and `verify_piece`, and its prompt's section per kind.
- MCP `piece_kinds`, `piece_scaffold` (writes into the proposal, returns a summary) and
  `piece_verify`. `open_proposal(kind, …)` opens a proposal of any kind.
- `comeni-forge propose`.

## Slice 4: samples

Detailed before it starts.
- Public samples (test-datasets paths, URLs), stored by digest under the proposal.
- A person's mark on their own file, recorded (who, when, digest).
- The `forge_sample` door: the first 8 KB or 200 lines, a line count and a digest. Never a name or
  path. Its egress guards and a guard-ledger entry.

## Ledger

Rulings, deviations and walks are recorded here as the work goes.

**Slice 1 (2026-12-13), done.** `make check` 4370 passed; `make guards` passed; frontend 717
passed and `tsc` clean. Walked on the dev stack with the forge on (backup
`.run/backups/mendel-before-forge-pieces-2026-12-13.dump`), then switched off again.
- Ruling: the stored and API field for a piece is `ref`, not `piece` (`piece` already names an
  item's part). Cost if wrong: one more rename.
- Ruling: the agent's tools and egress payload keep nf-core module paths. Cost if wrong: slice 3
  adds refs there for other kinds.
- Ruling: `Item.piece` and `ContractDraft.kind` are plain strings, the grammar read through
  `kind_of` (avoids a circular import). Cost if wrong: a misspelt piece is caught by the grammar,
  not the type checker.
- Ruling: the catalogue state and releases join through `TOOL_PATH` with `ref LIKE 'tool:%'`.
- Final review (fresh reviewer): no Critical or Important findings. Deferred minors, for slice 3
  or the PR: the dashboard says "pieces" where the page says "modules"; stored `opened` events
  keep `modules`; MCP `open_proposal` returns `subject`/`pieces`; tool-only code filters non-tool
  pieces instead of refusing; `reopen` ignores an unknown piece; seeded drafts don't check their
  kind; no CHANGELOG entry for the re-key yet; the migration test checks rows, not `store.load`.
