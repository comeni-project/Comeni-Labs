# The forge for every registry piece: design (step 5, #524)

Step 5 of [the forge and agent rework](2026-12-08-forge-and-agent-rework-design.md), on top of
[the forge as proposals](2026-12-10-forge-proposals-design.md). It answers #524. Its point 3,
trust for server-run code, is deferred to #661 by the operator.

## Intent

Today the forge drafts one kind of registry piece, a tool from an nf-core module (with its tool
measurers). The registry has more kinds of piece, and a person adding a new data type needs the
others too. Codecs, format readers and code measurers are written by hand, each with its own
declaration file and entry functions.

The operator wants:
- **one standard interface** for every piece, "really reusable and flexible", using sound design
  patterns
- **the forge drafting all of them**, as proposals a person reviews item by item
- **a scaffold like Braidworks'** (`weaverkit`): a pure generator from a spec and a real sample,
  with checks and golden examples, usable from a **CLI** and over **MCP** as well as by the forge's
  agent

He also chose to make **tool forging the first kind of this model, not a separate path** (option B),
so the forge has one shape.

## Goals

1. **A `PieceKind` per kind of registry piece.** Every kind meets one interface: tool, codec,
   format, code measurer, tool measurer. A new kind is a class plus an entry in `KINDS`, and
   nothing branches on kind elsewhere.
2. **One scaffold.** A spec plus a real sample becomes the piece's files: its declaration, code
   with numbered TODO slots, fixtures, golden tests and a short README. The generation is pure and
   deterministic.
3. **One verify.** Static checks, plus (`--strict`) golden examples run on the sample: in the
   existing sandbox for code pieces, through today's assembly and Wiener tests for tools.
4. **Composition by signature.** Every piece declares what it consumes and produces. A format
   and every measurer of its record shape work together, as today, now as a general rule of
   matching ports.
5. **A kind-agnostic proposal.** Drafts are keyed by `PieceRef(kind, id)`. The dashboard, review,
   assembly, tests, publishing, chat and update check serve every kind.
6. **The same facade from three places:** the CLI `comeni-forge`, MCP tools, and the forge
   agent's tools.
7. **A person's own file as a sample, if they choose it**, through its own declared door (the
   operator's decision, 2026-12-11).

## Non-goals

- Trust for server-run code (signatures, keys, lab-only layers): #661.
- New record shapes beyond today's `sequence` and `contig`. A format adds its shape when the
  measurers it needs exist; the kinds model makes that a declaration, not code.
- Vocabulary and rules as kinds of their own. They stay items inside a tool's proposal, as today.
- Changing how pieces run (the sandboxed child, `comeni-inspect`) or the registry's file layout
  beyond what a kind's declaration already holds.

## Anti-goals

- **A second forge.** No path that drafts pieces outside proposals: the CLI's `propose` opens a
  proposal like anything else.
- **Generated code nobody proved.** No piece is publishable without its golden examples passing
  on a real sample.
- **Regenerating over someone's work.** `new` never overwrites filled-in code in place.
- **Lab data reaching a model unasked.** A person's file reaches a model only when they mark it as
  a sample, through its declared door.

## Constraints

- `mendel-forge`'s domain stays pure: kinds, specs, scaffold and checks do no I/O. The writer, the
  CLI and MCP are adapters.
- The declared models stay the judges: `comeni_core.declared.inspection` (`CodecPiece`,
  `FormatPiece`, `Measurer`, on the shared `_Piece`) and the contract models. A kind's spec is, or
  wraps, its declared model.
- The import allowlist for server-run pieces (`mendel_compiler.registry_lint`) and the sandboxed
  child (`comeni_inspect.child`) are kept and called by verify.
- Closed vocabularies: the set of kinds is closed; the record shapes are `RecordShape`'s.
- Model calls only through declared doors, with typed payloads; egress guards pinned.

## Approaches considered

- **A. Kinds and a scaffold for measuring pieces only.** Tool forging stays as built. This is the
  smallest change, but it leaves two shapes in the forge.
- **B. One forge for every piece (chosen).** Introduce `PieceKind`, make tool forging its first
  kind, then add the measuring kinds. It costs about one slice of refactoring of unmerged code.
- **C. The generic layer now, tool forging later.** This avoids reworking the forge before its
  PR, but it keeps two paths alive.

## Design

### The domain (`packages/mendel-forge/src/mendel_forge/pieces/`)

| Abstraction | Pattern | What it is |
|---|---|---|
| `PieceKind` | Strategy, plus the `KINDS` registry | The interface below; one class per kind. |
| `PieceSpec` | Typed value | Per kind: the declared model (`FormatPiece`, …), or for a tool the contract items it already has. |
| `Port`, `Signature` | Composition by type | `Bytes`, `Records(shape)`, `ToolOutput(contract, port)`, `Measurement(id)`; a signature is consumes and produces. |
| `Files` | Immutable value | `{PurePosixPath: str}`. |
| `Sample` | Value with a digest | Example files a piece is generated against and proven on, each with its origin: `public` (URL or test-datasets path) or `person` (marked by a person). |
| `scaffold` | Template Method | A fixed skeleton whose sections each kind fills. |
| `checks` | Composable checks | `(files, stack) -> list[Problem]`, composed per kind. |
| `seed` | Adapter | A spec from a source: an nf-core module, the registry's current piece, a sniffed sample. |
| `PieceRef` | Identity | `(kind, id)`; the key of a proposal's drafts. |

```python
class PieceKind(Protocol):
    name: KindName                     # closed: tool, codec, format, code_measurer, tool_measurer
    def signature(self, spec) -> Signature: ...
    def items_of(self, spec) -> dict[str, JsonValue]: ...      # spec ↔ draft items
    def spec_of(self, values: dict[str, JsonValue]) -> PieceSpec: ...
    def scaffold(self, spec, sample: Sample) -> Files: ...     # pure
    def checks(self) -> list[Check]: ...
    def prove(self, files: Files, sample: Sample, stack) -> Proof: ...  # golden examples
    def place(self, spec) -> PurePosixPath: ...                # where in the registry
    def seeders(self) -> list[Seeder]: ...
```

- **Tool** wraps today's code. `items_of` and `contract_of` (from `proposals.values`),
  `write_layer` as its scaffold, `check_items` and `unproven` as its checks, and `prove` from
  `proposals.assemble` plus Wiener tests. Its seeders are the nf-core module and the registry's
  contract.
- **Codec** (`CodecPiece`) consumes `Bytes` and produces `Bytes`. Its TODO slot is `open(stream)`,
  and its golden example is that the sample decompresses.
- **Format** (`FormatPiece`) consumes `Bytes` and produces `Records(shape)`. Its TODO slots are
  `confirms(first)` and `records(stream)`. Its golden examples: `confirms` holds on the sample,
  a decoy of another format is refused, and `records` yields at least one record.
- **Code measurer** (`Measurer`, `by: code`) consumes `Records(shape)` and produces
  `Measurement(id)`. Its TODO slot is `measure(records)`, and its golden example is an expected
  value on the sample.
- **Tool measurer** (`Measurer`, `by: tool`) consumes `ToolOutput(contract, port)` and produces
  `Measurement(id)`. It is today's `measurers:*` items of a tool's proposal, now also a kind of
  its own.

### The proposal, kind-agnostic

- `Proposal.modules` and `drafts: {module: ContractDraft}` become `pieces: tuple[PieceRef, ...]`
  and `drafts: {PieceRef: ContractDraft}`. A draft's items are its kind's items: a tool's are
  today's keys; a format's are `format:<field>` keys plus `code:<slot>` keys holding each TODO
  slot's code as text.
- **Assembly** asks each piece's kind to scaffold, fill the slots, run its checks and prove. One
  layer is still written per proposal, and digest and publishing are unchanged.
- **The update policy stays about tools.** Other kinds are opened by a person, the CLI or MCP.
- A migration re-keys `forge_proposal_module` as `forge_proposal_piece` (`kind`, `id`), with every
  existing row becoming `tool`.

### The facade (`mendel_forge.pieces.service`) and its three callers

```
kinds() -> [KindInfo]                       # signature and spec schema per kind
new(kind, spec | source, sample) -> Files   # scaffold (pure)
verify(kind, files, sample, strict) -> [Problem]
chains(ref, stack) -> [PieceRef]            # what it connects to by signature
```

**The CLI `comeni-forge`** (a script in `mendel-forge`; offline on a registry checkout):

```
comeni-forge kinds [--json]
comeni-forge new <kind> --id X --sample F [--public URL] | --from nf-core:path [--diff] [--json]
comeni-forge verify <folder> [--strict] [--registry R] [--json]
comeni-forge chains <folder> [--json]
comeni-forge propose <folder> --to URL
```

- **The writer** is the only part that touches disk. It refuses traversal, symlinks and
  file/folder clashes. On a non-empty folder it writes into scratch and shows the diff (`--diff`):
  it never overwrites in place.
- **`--json` everywhere**, with problems as `{code, says, fix}`. The fix comes from the diagnostics
  catalogue.
- **The declaration file is the spec.** Running `new` again from it reproduces the skeleton.

**MCP** (the existing server; refuses while the forge is off):
- `piece_kinds()`
- `piece_scaffold(proposal_id, kind, spec, sample_id)`: writes into the proposal's draft and
  returns paths, TODO slots and problems, **not file contents** (tokens)
- `piece_verify(proposal_id, piece)`
- `open_proposal(kind, id | source)`, generalised
- the existing `forge_*` tools, kind-aware

The person's verbs stay off MCP.

**The forge agent:** the same facade as tools: `scaffold_piece`, `verify_piece`, plus today's
read and propose tools. Its prompt gains a section per kind.

### Samples and the new door

- A **public sample** is fetched or read from a public source: nf-core test-datasets, or a URL the
  person names. It may reach the model through `forge_agent`, which stays lab-data-free.
- A **person's own file** reaches the model only after the person marks it ("use this file as the
  forge's example"). The mark is recorded (who, when, which file digest) and read through a new
  door, `forge_sample`, whose payload is the file's first bytes and a line count. The guard
  ledger records the decision, as it did the builder's sample-name exception. Without the mark,
  the agent sees only the sample's digest and the checks' results.
- Proving runs on the sample in the sandboxed child whatever its origin. Running is not egress.

### Slices

1. **The kinds model and tool as its first kind.** `pieces/` with `PieceKind`, `Port`, `Files`,
   `KINDS` and `ToolKind` wrapping today's code; the proposal keyed by `PieceRef`; the migration;
   every existing forge test green unchanged in behaviour.
2. **The scaffold, the writer and verify, with the codec, format and code measurer kinds.**
   Golden examples in the sandbox; the CLI (`kinds`, `new`, `verify`, `chains`).
3. **Proposals for the new kinds:** the dashboard and proposal page showing a piece's slots as
   code with Accept and Change; the agent's `scaffold_piece` and `verify_piece`; MCP; `propose`.
4. **Samples:** public samples, the mark, and the `forge_sample` door with its guards.

Each slice ends with its tests, `make check`, `make guards` and a browser walk where it changes a
page.

## Builder check answers

The fresh reviewer stopped on a usage limit, so the author read the design as its builder. Each
gap below is settled as the author's call:

1. **Item keys and dependencies are a kind's own.** `ContractDraft` keeps its rules (proposals
   wait, people decide, append-only, re-opening) but takes its key grammar and dependency graph
   from its kind. The tool kind supplies today's `KEY` and `DEPENDS`; a format's pieces are
   `format` (its declared fields) and `code` (its slots), with `format → code`.
2. **A proposal's subject.** `Proposal.tool` becomes `subject`: the tool for a tool proposal, the
   piece's id otherwise. Grouping by tool still applies to tools.
3. **Where samples live.** Under `forge_cache/proposals/<id>/samples/`, by digest, with their
   origin recorded on the proposal (`samples`: digest, origin, who marked it, when).
4. **A format's decoy.** Every other format's own fixtures in the registry; at least one must be
   refused by `confirms`.
5. **A code measurer's expected value** is part of its spec (`golden: [{sample, value}]`); the
   person or the agent states it, and verify holds the piece to it.
6. **Placement and publishing.** `place` returns the registry folder (`tools/…`,
   `measurers/codecs|formats|measures/<id>`), and publishing places every piece of the proposal in
   one pull request, as it does modules today. A changed piece bumps its `version`.
7. **What `forge_sample` carries:** a marked file's first 8 KB or 200 lines, whichever is smaller,
   its line count and its digest; never its name or path.

## Left to the builder

- File and class names inside `pieces/`; whether each kind is a class or a frozen dataclass.
- The README and TODO wording in the skeletons.
- How `chains` presents its result.
- Fixture file names inside a piece's folder, following today's `piece/fixtures/`.
