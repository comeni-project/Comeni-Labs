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

**Placement.** The pure part stays in `mendel_forge/pieces/`: kinds, scaffold and static checks.
Anything that runs a piece's code or writes files lives in a thin shell,
`mendel_forge/workshop/`:
- `prove.py`, which runs golden examples through `comeni_inspect.run` in a subprocess
- `writer.py`
- `service.py`, the facade
- `cli.py`

`mendel-forge` gains a dependency on `comeni-inspect`.

**Golden examples are the registry's own:**
- A format's fixture folders, each holding a case and its `expected.json` report.
- A code measurer's `piece/golden.yml`: a list of `{format, case, value}`.
- A codec's `piece/fixtures/<case>/`: the file must start with one of the codec's magic prefixes,
  and opening it must give bytes.

**New codes:**
- `MF0539`: a piece breaks the rules (a static check).
- `MF0540`: a piece's golden example does not hold.
- `MF0541`: the forge will not write there.

**Tool's scaffold and prove** (`new tool --from nf-core:x`) move to slice 3, which wires
proposals per kind. They need the catalogue and assembly, which slice 3 already handles.

### Task 2.1: The scaffold, pure

**Files:**
- Create `pieces/files.py`, `pieces/scaffold.py`, `pieces/measuring.py`
- Modify `pieces/__init__.py`
- Test `packages/mendel-forge/tests/test_pieces_scaffold.py`

**Interfaces (produces):**
- `Files = dict[str, bytes]`: relative POSIX paths to contents, sorted when written.
- `Sample(name: str, data: bytes, origin: Literal["public", "person"])`, frozen pydantic.
- `MeasuringKind`, a template-method base class:
  - `scaffold(spec, samples: tuple[Sample, ...] = ()) -> Files` assembles `declaration`,
    `code`, `tests` and `fixtures`
  - `spec_model`: the `comeni_core.declared.inspection` model
  - `folder: str`: `codecs`, `formats` or `measures`
  - `declares: str`: `codec`, `format` or `measurer`
  - `place(ref)` gives `measurers/<folder>/<id>`
  - `signature(values)`
- Kinds:
  - `CodecKind`: spec `CodecPiece`; consumes `Bytes`, produces `Bytes`.
  - `FormatKind`: spec `FormatPiece`; consumes `Bytes`, produces `Records(shape)`.
  - `CodeMeasurerKind`: spec `Measurer` with `by="code"`; consumes `Records(record)`, produces
    `Measurement(measures)`.
  - All three are registered in `KINDS`. `tool_measurer` stays unregistered.
- Generated files, under `measurers/<folder>/<id>/`:
  - `<declares>.yml` (the spec dumped, `declares:` first, `entry: piece/<id>.py`)
  - `piece/<id>.py`, holding the kind's entry functions (codec `open`; format `confirms` and
    `records`; measurer `Accumulator`) as numbered `# TODO(n):` slots that raise
    `NotImplementedError`
  - `piece/test_<id>.py`
  - format: each sample as `piece/fixtures/<sample stem>/<sample name>`
  - codec: each sample as `piece/fixtures/<sample stem>/<sample name>`
  - code measurer: `piece/golden.yml` as `[]`
- Generated code imports only names in `mendel_compiler.registry_lint.ALLOWED`.

- [x] **Step 1: Write the tests.**
  - `test_a_format_scaffolds_its_declaration_code_tests_and_sample`: a `FormatPiece(id="bed",
    version="0.1.0", reads=["regions.bed"], extensions=[".bed"], record="contig",
    entry="piece/bed.py")` with `Sample(name="a.bed", data=b"chr1\t0\t10\n", origin="public")`
    gives exactly these paths:
    - `measurers/formats/bed/format.yml`
    - `.../piece/bed.py`
    - `.../piece/test_bed.py`
    - `.../piece/fixtures/a/a.bed`

    The YAML parses back through `FormatPiece` to the same spec.
  - `test_the_slots_are_numbered_todos`: `bed.py` holds `TODO(1)` and `TODO(2)`, and
    `piece_problems(code) == []`.
  - `test_each_measuring_kind_is_registered_with_its_signature`: `kind_of("format")` gives
    `Records(shape="contig")` for that spec; `kind_of("code_measurer")` consumes
    `Records("contig")` and produces `Measurement("n50")`.
  - `test_a_code_measurer_spec_must_be_by_code`: a `Measurer(by="tool", …)` is refused (`MF0539`).
- [x] **Step 2: Run them, then implement until they pass.** Run
  `uv run pytest packages/mendel-forge/tests/test_pieces_scaffold.py -q`. Expected: FAIL, then
  PASS.
- [x] **Step 3: Commit** `feat(forge): a scaffold for codecs, formats and code measurers`.

### Task 2.2: The static checks, pure

**Files:**
- Create `pieces/checks.py`
- Test `test_pieces_checks.py`

**Interfaces:**
- `Problem(code: str, says: str, fix: str, where: str)`. `fix` is read from `diagnostics.yml`
  for the code.
- `check(kind, ref, files: Files, *, strict: bool) -> list[Problem]`, sorted. It composes small
  checks (`CHECKS: list[Callable]`):
  - the declaration loads through the kind's spec model, and its id is the folder's name
  - the entry file is there
  - code under `piece/` (tests and fixtures excepted) imports only the allowlist
  - a `test_*.py` holds a `def test_`
  - with `strict`, no `TODO(` remains in the entry

  Each problem is `MF0539`.
- [x] **Step 1: Write the tests.**
  - `test_a_fresh_scaffold_is_clean_but_not_strict`: its TODOs are the only strict problems.
  - `test_an_import_past_the_allowlist_is_a_problem`: `import os` in the entry.
  - `test_a_declaration_that_does_not_load_or_names_another_folder_is_a_problem`.
  - `test_each_problem_carries_its_fix`.
- [x] **Step 2: Run them, then implement until they pass.**
- [x] **Step 3: Commit** `feat(forge): static checks of a piece`.

### Task 2.3: Prove golden examples

**Files:**
- Create `workshop/__init__.py` and `workshop/prove.py`
- Test `test_workshop_prove.py`
- Modify `pyproject.toml` (`comeni-inspect>=0.0.1`)

**Interfaces:**
- `prove(ref: PieceRef, folder: Path, registry: Path) -> list[Problem]`. It builds
  `comeni_inspect.wire` requests for the piece's own folder and runs
  `python -m comeni_inspect.run --memory-bytes 536870912` with a 30 s timeout per case.
  - **format:** every `piece/fixtures/<case>/` must report exactly its `expected.json`. Every
    other format's fixtures in `registry/measurers/formats/` (decoys) must report `unreadable`,
    at least one of them.
  - **code measurer:** each `golden.yml` entry is run with `registry/measurers/formats/<format>`
    and its case, and the fact's `value` must equal `value`.
  - **codec:** each fixture starts with a declared `magic` prefix, and `open` gives bytes (run in
    the subprocess through a request with the codec and the registry's format of that extension,
    if any).
  - A failure is `MF0540`, naming the case.
- [x] **Step 1: Write the tests**, on copies of registry pieces in `tmp_path`:
  - `test_a_copied_fasta_format_proves`: its own `expected.json` holds, and FASTQ's fixtures are
    refused.
  - `test_a_wrong_expected_report_is_MF0540`.
  - `test_a_format_that_confirms_everything_is_caught_by_the_decoys`.
  - `test_a_code_measurers_golden_value_holds_or_is_MF0540`: n50 copied with
    `golden.yml: [{format: fasta, case: multiline, value: 30}]` passes; `31` is `MF0540`.
  - `test_the_gzip_codec_proves_on_a_gz_sample`.
- [x] **Step 2: Run them, then implement until they pass.**
- [x] **Step 3: Commit** `feat(forge): prove a piece on its golden examples`.

### Task 2.4: The writer, the facade and the CLI

**Files:**
- Create `workshop/writer.py`, `workshop/service.py` and `workshop/cli.py`
- Register `[project.scripts] comeni-forge = "mendel_forge.workshop.cli:main"`
- Test `test_workshop_cli.py`
- Add a reference page `docs/reference/tools/comeni-forge.md`, linked from
  `docs/reference/index.md`

**Interfaces:**
- `write(files, dest: Path, *, diff: bool) -> str`:
  - refuses an absolute path, a `..`, or a path through a symlink (`MF0541`)
  - writes into an empty or missing `dest`
  - when `dest` holds files, writes nothing and returns a unified diff against them; without
    `diff`, refuses with `MF0541`
- `service.kinds() -> list[dict]`
- `service.new(kind, spec: dict, samples, dest, *, diff) -> NewResult(paths, todos, diff)`
- `service.verify(folder, registry, *, strict) -> VerifyResult(problems, proven: list[str])`
- `service.chains(folder, registry) -> list[str]`: the registered pieces whose ports match.
  For a format, the code measurers of its record shape; for a code measurer, the formats of its
  shape; for a codec, every format.
- The CLI, which prints `--json` as the result models:
  - `comeni-forge kinds`
  - `new <kind> --id ID --version 0.1.0 [kind options] [--sample FILE…] [--person-sample] [--dest DIR] [--diff]`
    - codec options: `--extensions --magic`
    - format options: `--reads --extensions --record`
    - code measurer options: `--measures --record`
  - `verify FOLDER [--strict] [--registry DIR]`
  - `chains FOLDER [--registry DIR]`
- Exit 0 when clean, 1 when there are problems, 2 when the command is refused.
- [x] **Step 1: Write the tests.**
  - `test_new_then_verify_lists_the_todos`.
  - `test_new_into_a_folder_with_files_shows_a_diff_and_writes_nothing`.
  - `test_a_traversal_dest_is_MF0541`.
  - `test_verify_strict_exits_1_on_a_scaffold`.
  - `test_chains_of_a_contig_format_name_n50_and_contigs`.
  - `test_kinds_json_lists_the_four_registered`.
- [x] **Step 2: Run them, then implement until they pass.** Then `make docs` and
  `make doc-sizes links doc-paths`.
- [x] **Step 3: Commit** `feat(forge): comeni-forge, a CLI over the pieces`.

### Task 2.5: The whole check

- [x] Run `make check` and `make guards`, regenerating the architecture if asked. Add a CHANGELOG
  entry for `comeni-forge` and for slice 1's re-key. Expected: all pass.
- [x] Walk it: `uv run comeni-forge new format --id bed …` into a scratch folder, fill in the
  TODOs by hand, then run `verify --strict` until it is clean. Record the walk in the ledger.
- [x] Commit `docs: comeni-forge in the CHANGELOG`.

## Slice 3: proposals for the new kinds

**The shape.** Each kind has one *work* object in `mendel_api/services/forge/work.py`: the
Strategy the services call instead of branching on kind. `ToolWork` wraps today's functions,
unchanged. `MeasuringWork` does the same steps for a codec, format or code measurer:

| Step | `ToolWork` | `MeasuringWork` |
|---|---|---|
| `seed(ref)` | the registry's contract as items | the registry piece's files as items |
| `write(proposal, ref, out)` | `write_layer` | the piece's folder from its items, over the registry piece's other files (fixtures) |
| `assemble` | `prove` over the registry | `check` (static) |
| `test` | queued Wiener runs | the golden examples, `workshop.prove`, on the AI worker |
| `publish` | places the module | copies the folder to `measurers/<folder>/<id>`, a changed piece with its patch version bumped |

**A measuring piece's items are its files**, a pure two-way mapping in `pieces/measuring.py`:
- `declaration` (the spec as a mapping)
- `code:<file>` and `tests:<file>` (source text)
- `golden` (a code measurer's list)
- `expected:<case>` (a format's reports)

Fixture files are not items: a recreate keeps the registry piece's own, and new samples are
slice 4. Item names are `[a-z0-9_][a-z0-9_.-]*`, so no `/` and no leading dot.

### Task 3.1: Items from files and back, pure

- `MeasuringKind.items(files: Files) -> dict[str, JsonValue]` and
  `MeasuringKind.files(values) -> Files`, relative to the piece's folder. The grammar's key
  pattern becomes `^(declaration|code|tests|golden|expected)(:[a-z0-9_][a-z0-9_.-]*)?$`, with
  `depends` declaration → code, tests, golden, expected; and code → tests, golden, expected.
- Tests (`test_pieces_items.py`):
  - `test_a_registry_format_round_trips_through_its_items`: fasta's files become items and
    back, with the same bytes for the declaration, code, tests and expected reports; fixtures are
    left out.
  - `test_an_item_name_cannot_leave_the_folder`: `code:../x.py` and `code:.hidden` are refused
    (`MF0506`).
  - `test_a_changed_declaration_reopens_the_code`.
- Commit `feat(forge): a measuring piece's files as items`.

### Task 3.2: The work per kind

- `work.py`: `Work`, a Protocol with `seed`, `write`, `assemble`, `test` and `publish_into`.
  `WORK: dict[KindName, Work]` and `work_of(ref)`. `ToolWork` delegates to the existing
  `proposals`, `testing` and `publishing` code. `MeasuringWork` is new.
- `proposals.write`, `proposals._assemble`, `testing.start` / `start_blocking` and
  `publishing._publish` loop over `proposal.pieces` and call `work_of(piece)`. No `module_paths`
  filter remains on these paths.
- `MeasuringWork.test` runs `workshop.prove` on the assembled folder against the active registry,
  in the AI worker's job `prove_forge_piece`, and records `Proposal.tested(digest, passed, says)`.
- Tests (`test_proposal_measuring.py`, database):
  - `test_a_recreated_fasta_assembles_and_proves` (opened with `open_recreate_piece`, Task 3.3)
  - `test_a_broken_code_change_fails_its_tests` (a `code:fasta.py` that confirms everything:
    tested and not passed, its `says` naming the decoy)
  - `test_publishing_places_the_folder_with_its_version_bumped` (the fake GitHub of
    `test_proposal_tests_and_publishing.py`)
- Every existing forge test still passes unchanged.
- Commit `refactor(forge): one work per kind behind assembly, tests and publishing`.

### Task 3.3: Opening a proposal of any kind

- Services:
  - `proposals.open_new_piece(kind, spec: dict, by) -> Proposal`: the scaffold's files as items;
    the declaration is `WRITE` by the person, and the code and tests are the scaffold's, `DRAFT`
    by `Actor.REGISTRY` with because `"generated from the declaration; write the TODO slots"`.
  - `proposals.open_recreate_piece(ref, by)`: seeded from the registry piece, like a tool's
    recreate.
- The route `POST /forge/proposals` takes `piece` (a kind) with either `path` (a tool) or `id`
  and `spec` (a measuring piece). The MF0538 guard now refuses only unregistered kinds.
- MCP `open_proposal(path | kind+id+spec, kind="import"|"recreate")`, and `piece_kinds()`.
- CLI `comeni-forge propose FOLDER --to URL`: opens a proposal whose items are the folder's
  files, written by the person.
- Tests: the route opens a format proposal and a recreate of `fasta`; the scaffold's slots are
  waiting; MCP returns refs; `propose` against the test app.
- Commit `feat(forge): proposals for codecs, formats and code measurers`.

### Task 3.4: The agent and the page

- Agent tools take a `piece` ref string as well as an nf-core `module` path (`_modules` accepts
  either). `read_draft` shows code items as text. `assemble` and `run_tests` serve every kind.
  `forge_prompt.md` gets a section per kind: what a format's `confirms` and `records` must do, the
  allowlist, and that `golden` and `expected` items are what tests check.
- The opening message for a measuring proposal names its slots.
- The page shows a string value as text (code in `<pre>`, not JSON-quoted), and a piece's kind
  next to its id.
- Tests: `test_forge_agent.py` proposes `code:fasta.py` on a recreate; `Forge.test.tsx` shows code
  as text.
- Commit `feat(forge): the forge's agent and page for measuring pieces`.

### Task 3.5: The whole check and the walk

- `make client`, `make check` and `make guards`. CHANGELOG. Walk with the forge on:
  - open a recreate of `fasta`
  - change its code in the page
  - assemble and test, and see the decoys refuse a broken change
  - do not publish
- Commit `docs: proposals for every kind in the CHANGELOG`.

## Slice 4: samples

**The operator's decision (2026-12-13):** a person's own file is **read in place under the data
roots, never copied**. The forge records its fingerprint, who marked it and when, and where it
lies under its data root, server-side only. It never becomes a fixture: a published piece still
proves on public samples.

### Task 4.1: Samples on a proposal

- Table `forge_proposal_sample`, holding:
  - `proposal`
  - `digest`
  - `origin` (`public` or `person`)
  - `case` (a public sample's fixture case)
  - `name` (public only)
  - `root` and `relative` (person only; never sent)
  - `marked_by` and `marked_at`
- The migration goes after `a7c3e9d1f420`.
- `services/forge/samples.py`:
  - `add_public(proposal_id, name, data, by)` stores the bytes at
    `draft_root/<id>/samples/<digest>`.
  - `mark_own(proposal_id, path, by)` checks the path under a configured data root (the data
    service's own check), digests it in place and records it. `Refused` (`MF0542`) outside the
    roots, or when the proposal is not a measuring piece's.
  - `samples(proposal_id)` and `head(sample) -> (text, lines, digest)`: the first 8 KB or 200
    lines, whichever is smaller, decoded with replacement.
- Routes:
  - `POST /forge/proposals/{id}/samples` takes `{name, data_base64}` or `{path, own: true}`.
  - `GET` lists the samples, a person's by fingerprint only.
- Tests:
  - a public sample is stored and listed
  - a person's path outside the roots is `MF0542`
  - a person's file is not copied: nothing new under `.run/forge`
  - the list carries no path for a person's file
- Commit `feat(forge): samples on a proposal, a person's read in place`.

### Task 4.2: Samples in assembly and the proof

- `MeasuringWork.write` writes each public sample as `piece/fixtures/<case>/<name>`. A person's
  file is never written.
- `MeasuringWork.test`:
  - A person's file, read in place, must be read by a format (its report not `unreadable`) or
    opened by a codec. It is an extra case, never stored.
  - A public case with no `expected:<case>` gets `MF0540` "record it".
- `POST /forge/proposals/{id}/record` gives each public case with no expected report one, from a
  run. The same approval gate as tests applies (unreviewed code never runs). Each report is
  proposed as an `expected:<case>` item, as the `registry`'s, "recorded from a run: check it says
  what the file holds".
- Tests:
  - a new format with a public sample assembles with its fixture
  - recording proposes `expected:<case>`
  - with it approved, it proves
  - a person's file that the format refuses fails the tests, naming the file by fingerprint

### Task 4.3: The `forge_sample` door

- `comeni_core/egress/forge.py`:
  - `SampleHeadView(kind="sample", digest: Digest, origin, lines: int, head: Text)`
  - `ForgeSampleRequest`: the forge's payload with that view allowed
- The door `forge_sample` in `BOUNDARIES` (`BoundaryFlow.FORGE`). The forge agent kind takes its
  door from its subject: `forge_sample` while the proposal holds a person's file, `forge_agent`
  otherwise.
- The agent's tool `read_sample(digest)` returns the head.
- Guards (`tests/support/egress.py`, `test_egress.py`):
  - `forge_sample` is in `FORGE_DOORS`
  - `SampleHeadView.head` is listed as a free-text field that may carry lab data
  - `forge_agent` still refuses a `sample` view
- A guard-ledger entry (failed first).
- Tests:
  - the agent reads a person's sample head through `forge_sample`
  - without a person's sample the door stays `forge_agent` and `read_sample` refuses
  - the head never names the file
- Commit `feat(forge): the forge_sample door, a person's file's head to the model`.

### Task 4.4: The page, the CLI and the whole check

- The proposal page gets a Samples section:
  - add a public file
  - mark one of your own by its path, saying plainly that its start goes to the model
  - each sample listed by name or fingerprint
- `comeni-forge new --own-sample FILE` is not added: the CLI runs on the person's own machine,
  where `--sample` already serves.
- `make client`, `make check` and `make guards`. CHANGELOG, and the reference page's samples
  line. Walk with the forge on:
  - open a new format
  - add a public sample
  - record, approve and prove it
  - mark an own file and see the model's request carry its head through `forge_sample`
- Commit `docs: samples in the CHANGELOG`.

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

**Slice 2 (2026-12-13), done.** `make check` 4407 passed; `make guards` passed. Walked by hand: a
new tab-separated contig format scaffolded, written, recorded, read and proven.
- Ruling: `verify --record` added (a new format had no way to get its golden report; it writes
  only missing ones, never a refused one, and lists each to read).
- Ruling: the reference page is `docs/reference/registry/comeni-forge.md`.
- Ruling: `--person-sample` waits for slice 4; a person's own file is never written into a piece.
- Final review fixed: a format or codec that does nothing was proven; the entry could dodge the
  allowlist; malformed input broke `--json` and the exits. Deferred minors: symlinks read under
  `--diff`, writer clashes without `MF0541`, the child's `sys.path`, hidden runner stderr,
  `where` mixed, `chains` missing codecs for a format, no purity guard for `pieces/`, no writer
  unit tests.

**Slice 3 (2026-12-13), done.** `make check` 4438 passed; `make guards` passed; frontend 718
passed. Walked: a recreate of `format:fasta` opened, drafted by the agent, assembled, proven in the
worker; a person's broken change caught by its expected reports and decoys.
- Ruling: one work per kind (`work.py`); a measuring piece is proven inside `run_forge_tests`.
- Ruling: the agent names a measuring piece by its registry path, a module key its door carries.
- Ruling: scaffolded code is proposed as `registry`, "generated from the declaration".
- Ruling: **unreviewed code never runs on the server**: a piece's code is proven only once a person
  approved it or it is the registry's own, in a scrubbed environment. Network isolation is #661.
- Fixed on the walk: the AI worker could not write draft layers (it now writes only
  `/app/forge/proposals`).
- Final review fixed: unvalidated piece ids, unreviewed code run with the worker's secrets, an MCP
  spec recorded as a person's, publishing over newer changes. Deferred minors: two items to one
  file, a quoted version, the bump after the digest, `read_checks` without fixtures, PR labels,
  `_can_test`'s order, `propose` without credentials, strings edited as text, a whole-file
  strike-through, unchanged items re-proposed.

**Slice 4 (2026-12-13), done; the plan is complete.** `make check` 4454 passed; `make guards`
passed; frontend forge 8/8. Walked with the real model: a new format drafted by the agent, its
tests refusing to run unapproved code, an own file marked (listed by fingerprint), a public FASTA
fetched from nf-core test-datasets, the agent reading the own file through `forge_sample`.
- Operator's decision: a person's own file is read in place, never copied.
- Ruling: a public sample comes from an `https://` address on a public host, never an upload.
- Ruling: the door switches to `forge_sample` by what the conversation holds; the record keeps a
  sample's view as a stub; MCP never serves `read_sample`.
- Fixed on the walk: `read_sample` took only a full fingerprint; the record stored a file's start.
- Final review fixed: a moved file's path in failures, a piece's words about a person's file,
  `read_sample` over MCP, whole-file reads, a codec's proof and stale samples (remove), SSRF.
- Operator's decision (2026-12-15): publishing asks a person to confirm none of their data is in
  the change once the conversation read one of their files (`MF0543`, `samples.read_own`); a
  read whose sample is gone counts. Walked on the dev page; guard failed with the check off.
- Deferred minors: URL-derived sample names, the fetch's total deadline, the
  head's own limit at the boundary, a code measurer's own sample, the codec magic for an own
  file, other OSErrors while marking.
