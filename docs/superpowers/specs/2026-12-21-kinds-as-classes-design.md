# Kinds as classes, served to the browser

Plan 2 of three fixing [audit 4](../../notes/audits.md), section "4. Abstraction": findings X7,
X9, X10, X15 (all but measured-fact kinds and routes, which are plan 1's) and X19. Evidence is in
`.superpowers/audit-4/P2-1.md`, `P2-2.md`, `P3-1.md`, `P3-2.md`, `P4-1.md` and `P4-2.md`.
Plan 1 is the [one condition parser](2026-12-21-one-condition-parser-design.md); this spec reuses
its shape and does not touch its scope (rule conditions, measured-fact kinds, `Via` and routes,
port filling, emission).

## Intent

Comeni has many things that come in kinds: run phases, runners, cloud data sources, model
providers, the agent's tools, change kinds, forge pieces, report blocks, output files, a tool's
input rules. For most of them the kind's name is a string, and what the kind means (its words,
its colour, its fields, what it does) is written beside each caller, in Python and again in
TypeScript. The copies already disagree.

The rule this plan establishes:

> **A kind's label, words, fields, tone and behaviour live on its class. Callers loop over the
> registry or ask the instance; they never compare a kind string. The browser reads all of it
> from the API and keeps one table of its own: tone to colour.**

## What is wrong today

### Run phases (X7)

- `wiener_core/state.py:17` `RunPhase` has no notion of "ended". The set
  succeeded/failed/cancelled/lost is typed separately in `wiener-api` `routes/runs.py:1226`
  (`TERMINAL`, strings), `repository.py:319` (strings), `services/deletion.py:16`,
  `services/telemetry.py:148`, `services/retention.py:19-20`, `services/projection.py:37`,
  `services/launcher.py:42`, `services/verbs.py:34`, and in `mendel_forge/runner.py:10`.
- In the browser: `analysis/run/model.ts:25` `TERMINAL`, `analysis/run/DeleteRun.tsx:7`,
  `registry/RegisteredTests.tsx:12`, `home/progress.ts:11` (`LIVE`), and the whole list in
  `analysis/run/phases.ts:9`.
- Words: `model.ts:37-40` `phaseWords` has no `launching`, so the run page shows the raw word.
  `home/progress.ts:43-48`, `analysis/run/Send.tsx:257` and `RegisteredTests.tsx:122` word the
  same phases differently.
- Colours: `phases.ts:18` `colourOf`, `model.ts:132` `dotOf` and `RunPage.tsx:168` `inkOf`
  disagree. A queued run is grey in Jump and purple on its run page.

### Change kinds (X9)

`mendel_api/services/changes.py` dispatches the 17 values of `ChangeKind`
(`mendel_authoring/payloads.py:32-34`) through four if-chains: `check` (:78), `retracts_something`
(:107), `apply` (:199) and `describe` (:329). Each has a different silent default: `check` does
nothing for six kinds, `retracts_something` answers `True` for four, and `describe` ends with
"selected the evidence for …", which `observation` gets today. `apply` keeps a second string map
(`family = {...}` near :278). The `pin` retraction test differs between `retracts_something`
(:118) and `apply` (:248).

### The chat's tools (X10)

- `frontend/src/chat/summary.ts:6-14` (`FAMILY`) lists 15 of 34 tools; `:36` files every other
  tool as "change", so a reply that only read things says "Made 3 changes".
- `mendel_agent/builder.py:48-77` (`_LABELS`, `_DOING`) has no words for `add_reference`,
  `apply_fix`, `read_data`, `set_reading_rule`, `suggest_command`; the chat shows the raw name.
- `comeni_ai/agent/tools.py` `Tool` already has `writes`, but `ToolCalled`
  (`comeni_ai/agent/events.py:69`) does not carry it.

### Kinds without classes (X15)

- **Runners.** `wiener_api/runners/__init__.py:32` `KINDS` holds config and class but no label or
  description. Labels and field lists are copied in `comeni_core/settings/catalogue.py:445-447`,
  `frontend/src/preferences/Runners.tsx:34-45` (`KINDS`, `KIND_LABEL`),
  `analysis/run/RunOn.tsx:12`, `analysis/run/RunPage.tsx:50`. SSH is "Cluster over SSH" in three
  and "A cluster or server over SSH" in the catalogue. `routes/runners.py:46-58` `_destination`
  branches on `isinstance` and computes `remote = runner.kind != "local"`. `RunPage.tsx:50` and
  `RunOn.tsx:133` split `SshRunner.summary()` on `" · "`. `services/launcher.py:365,510` and
  `services/retention.py:43` test `run.runner != "local"` before `clean`.
- **Data sources.** `runners/local.py:59-69` builds credentials with `if s.kind == "s3" … elif
  s.kind == "azure"`; the same variable names are in `aws.py:80-85` and `azure.py:103-110`.
  `sources.py:69` `DataSource` has no `environment()`. Labels and fields are copied in
  `Runners.tsx:63-74` and `catalogue.py:516`.
- **Model providers.** Written in `catalogue.py:94-97`, `mendel_api/routes/model_setup.py:19-21`
  (a `Literal` without `chatgpt`), `:60`, `:70-76` (ports and hosts by `if provider ==
  "ollama"`), `services/probe.py:48,70-71,85-90` (headers and model prefix by provider),
  `services/settings_actions.py:34`, `comeni_ai/tool_policy.py:7-14` (`lm_studio`, which no
  connection carries; the browser and catalogue say `lmstudio`), and
  `frontend/src/preferences/providers.ts:2-11`. Nothing checks they agree.
- **Model dialects** (how a model id's prefix is called). `comeni_ai/client.py:263` tests
  `startswith("anthropic/")` for cache marks, `:525` `_CLAUDE` tests five prefixes; they
  disagree for `bedrock/anthropic/…`. `client.py:507-510` (cache-key parameter) and `:591`
  (keep every choice) branch on `chatgpt/` and `openai/`. `formats.py:83-88` `_BY_PREFIX` is a
  registry of reply formats only. The ChatGPT "temperature 1" rule lives in the browser, twice:
  `preferences/ModelConnections.tsx:33` by provider, `ModelPicker.tsx:120` by prefix.
- **Forge pieces.** `mendel_forge/pieces/kinds.py:93-111` `PieceKind` declares only `signature`
  and `place`. Behaviour by kind sits outside: `workshop/prove.py:194` (`record_missing`),
  `:225-235` (`prove_on`), `:245` `PROVERS`; `workshop/cli.py:21-31` `_spec` and the argparse
  choices; `workshop/service.py:116,163` (`kind.declares == "measurer" and data.get("by") !=
  "code"`, twice); `service.py:184`; `mendel_api/services/forge/work.py:260` `WORK`.
- **Report blocks.** `comeni_report/render/markdown.py:31-49` and `templates/report.html.j2:23-53`
  are two if-chains over `Block.kind` (`sections/base.py:105`). The Markdown chain has no
  `download` branch and drops the block silently.
- **Model-call purposes.** `frontend/src/build/living/format.ts:27-40` `PURPOSE` has no words for
  `agent`, `compaction`, `characterise_family`, `characterise`
  (`mendel_api/authoring/types.py:78-91`), so the call panel shows "agent" for nearly every call.

### The browser re-implements server rules (X19)

- **Input rules.** `analysis/build/OptionalInputs.tsx:16-18` (`GROUP_WORDS`), `:41-59`
  (`blockedBy`, the `requires` cascade) and `build/living/LivingCanvas.tsx:223-227` (a second set
  of words, with an `else` that calls any unknown kind "both or neither") re-derive what the
  contract's `ConstraintRow` and `Group` (`comeni_core/declared/contract.py:496-532`) mean. The
  server already evaluates them (`mendel_api/services/build.py:557` `rules_of`, view `InputRule`
  at :356).
- **Output kinds.** `analysis/run/Outputs.tsx:30-39` `kindOf` files any name containing `/` as an
  index, so `sample1/Aligned.sortedByCoord.out.bam` and `multiqc_data/multiqc.log` are "Indexes".
  `ResultFile` (`wiener_api/routes/runs.py:1011`) has no kind.

## Goals

1. Each family below has one interface, one class (or enum member) per kind, and one registry. A
   test fails when a member of the closed vocabulary has no class.
2. No caller compares a kind string outside its kind's class; a guard per family scans for it.
3. The browser reads labels, words, fields, tone and classifications from two endpoints and from
   fields on existing views. It keeps no list of kind ids, except types generated by `make client`.
4. Behaviour is unchanged except where the audit found it wrong: `launching` gets a word, the run
   page and Jump colour phases alike, read-only tools stop counting as changes, five tools get
   words, `observation` gets a sentence, a nested BAM is an alignment, the Markdown report keeps
   the Download block, an `openrouter/anthropic/` or `bedrock/anthropic/` model is cache-marked on
   both paths, and the ChatGPT temperature rule applies however the model was chosen.

## Non-goals

- Plan 1's scope, listed above. `InputRule.when` here is a list of names, not plan 1's `When`.
- Plan 3's bugs: the forge's crashed-child launcher (`prove._run`), reference matching, demo seed,
  versions, the step card, formatters, raw-dict readers, run-start admission, lost-run recording,
  and the file rule with its cloud schemes (X5: `comeni_core.data.placement.CLOUD` stays the one
  owner, so `DataSource` gains no `scheme`).
- **Owned here, not by plan 3:** the Markdown report's Download block (P4-2 #6, X11's Markdown
  item), because every block must render (Task 12); and X16's duplicate "is this a Claude model"
  test (`client.py:263` against `_CLAUDE` at `:525`), which the dialects remove (Task 8).
- Mendel's data fix kinds (`use_file`, `keep`, `leave_out`): P2-1 lists them as unverified.
- New runner, source or provider kinds. Re-skinning screens.

## Design

### The shared pattern

The same shape as plan 1:

```python
class SomeKind(ABC):              # one interface per family
    kind: ClassVar[str]           # the closed vocabulary's member
    label: ClassVar[str]          # words a person reads
    ...                           # data and behaviour the callers used to branch on

KINDS: tuple[SomeKind, ...] = (A(), B(), C())        # one registry, in display order
def kind_of(kind: str) -> SomeKind: ...               # the only lookup; refuses an unknown kind
```

- **A kind that differs only in words and tone is an enum member that carries them** (`RunPhase`,
  `Purpose`): a class per member would add nothing. A kind that behaves differently is a class.
- **Recognition**, where a kind is recognised from data (an output file, a model id, a forge
  declaration), is `claims(...) -> bool` with exactly one claimant, as in plan 1. A fallback kind
  (`OtherOutput`, `InPromptDialect`) is named as the fallback, not a claimant.
- **Coverage tests** assert the registry's kinds equal the vocabulary's members.
- **A guard per family** walks the named source with `ast` (Python) or a regex (TypeScript) and
  fails on a kind-string comparison outside the kind classes, with an `EXCEPTIONS` dict that gives
  each allowed hit a reason. Each guard is broken once and gets a row in
  `tests/fixtures/guard-ledger.md`.

### Serving kinds: two endpoints and fields on views

Each service gets one read-only endpoint built by looping over its registries; there is no
endpoint per family.

- **Wiener:** `GET /api/wiener/kinds`, operation `readWienerKinds`, in
  `wiener_api/routes/kinds.py`, returns `WienerKinds`:
  `phases: list[PhaseView]`, `runners: list[RunnerKindView]`, `sources: list[SourceKindView]`,
  `outputs: list[OutputKindView]`.
- **Mendel:** `GET /api/kinds`, operation `readKinds`, in `mendel_api/routes/kinds.py`, returns
  `MendelKinds`: `providers: list[ProviderView]`. Providers cannot ride on the catalogue's
  `connection.provider` options: `ChoiceOption` (`settings/declare.py:79-85`) holds only
  `value`, `label` and `designed`, and a preset needs its endpoint, key page, mark and whether it
  detects.

Per-instance answers go on the views that already carry the instance: `RunnerView.kind_label`,
`.detail`, `.remote`, `.destination`, and `RunnersPage.default` (the default runner's name);
`ResultFile.kind`; `ToolCallEvent.writes`, `.family`; `AuthoringCallView.purpose_words`;
`InputRule.heading`, `.tag`; and per-port `blocked_by`, `brings` on the step's port view.

The browser reads them through two hooks, `useWienerKinds()` in `frontend/src/wiener/kinds.ts` and
`useKinds()` in `frontend/src/kinds.ts`, both `useQuery` with `staleTime: Infinity` (the
vocabularies are closed for an installation's life), prefetched at the app root in `main.tsx`.
Until the Wiener kinds arrive a phase pill shows no colour and no word, not a raw id.
Generated types come from `make client`.
The browser keeps one table of its own: `frontend/src/ui/tones.ts`, `TONES: Record<Tone, {colour,
ink}>`, typed from the generated `Tone`, so a new tone fails `tsc`.

### Run phases: `wiener_core/state.py`

```python
class Tone(StrEnum):            # what a colour means, not the colour
    WAITING = "waiting"; HAPPENING = "happening"; DONE = "done"; WRONG = "wrong"; STOPPED = "stopped"

class RunPhase(StrEnum):
    ...members unchanged...
    @property
    def ended(self) -> bool: ...     # SUCCEEDED, FAILED, CANCELLED, LOST
    @property
    def words(self) -> str: ...      # "Queued", "Starting", "Running", "Done", "Went wrong", "Cancelled", "Lost"
    @property
    def tone(self) -> Tone: ...

ENDED: frozenset[RunPhase]           # derived from .ended, for SQL `in_` and set tests
```

The words and tones are one private mapping inside `state.py`, keyed by member, with a coverage
test. `launching`'s word is "Starting" (the user's vocabulary: a person does not launch). Every
Python copy imports `ENDED`; `repository.py:319` uses `notin_(ENDED)`.
`PhaseView{phase: RunPhase, words: str, tone: Tone, ended: bool}`.

`RegisteredTests.tsx` reports test outcomes ("Failed"), which is a different vocabulary; it reads
`ended` from the API and keeps its own outcome words, recorded as an exception.

Other per-phase readers, found by review: `comeni_report/sections/run.py:14-19` `_OUTCOME` and
`sections/heads_up.py:8-9` `STOPPED` become tables keyed by `RunPhase` with a test that they cover
`ENDED` (comeni-report already depends on wiener-core); `mendel_api/services/forge/testing.py:199`
and `launcher.py:382,492,564` use `RunPhase` members. `mendel-forge` and `mendel-api` do not
depend on `wiener-core`, and adding the edge pulls in `dag-core`, so `mendel_forge/runner.py:10`
and `forge/testing.py` keep their strings as named exceptions of the guard. The browser's other
readers (`useDownload.ts:59-60`, `home/Bands.tsx:26,55-56`, `RunPage.tsx:91`,
`RegisteredTests.tsx:52,105,120`) read `phaseOf(...)`.

### Runners: `wiener_api/runners/`

`Runner` gains:

```python
remote: ClassVar[bool]                      # LocalRunner False; batch and SSH True
kind_label: ClassVar[str]                   # "This machine", "AWS Batch", "Azure Batch", "Cluster over SSH"
says: ClassVar[str]                         # the one line the Settings form shows under the kind
def destination_uri(self) -> str: ...       # "" here; s3://…, host:root
def detail(self) -> str: ...                # SSH: SCHEDULER_LABEL[scheduler]; batch: kind_label; local: ""
```

`Kind` in `runners/__init__.py` stays the registry and gains `fields: tuple[str, ...]`: the
config's field **names only**, in the display order the form uses today (`Runners.tsx:35-42`),
with a test that the set equals `config.model_fields` minus `name`, `label`, `kind` and that each
name is a `runner.*` catalogue field. Labels, help, secret and multiline stay with the catalogue,
which already serves them (`Runners.tsx:25` `Field`); the "AWS: …", "SSH: …" prefixes in its help
text, which `helpOf` (`Runners.tsx:83`) strips to find membership, are dropped once membership is
served. `local` joins `KINDS` as `Kind(config=None, runner=LocalRunner)` so `runner_class` and
`configured` stop special-casing it. `_destination` and `remote=runner.kind != "local"` go.
`RunnerKindView{kind, label, says, remote, fields: list[str]}`.

`run.runner != "local"` in `launcher.py:365,510` and `retention.py:43` compares a runner's
**name**, not its kind: the launcher and retention call `clean()` unconditionally
(`LocalRunner.clean` does nothing), and the retention sweep builds the installation's runners once
per sweep, not per run (`launcher.py:597-606`). The browser reads the default runner's name from
`RunnersPage.default` instead of writing `"local"` (`runners.ts:26-29,38`, `useSend.ts:24`,
`RegisteredTests.tsx:50`, `RunPage.tsx:46`, `Runners.tsx:56`), and `remote` instead of
`kind !== "local"`.

The SSH scheduler words are written twice and differ (`ssh.py:39` "PBS Pro" against
`catalogue.py:491-495` "PBS Pro / OpenPBS"). One wording is chosen and a wiener-api test holds
`SCHEDULER_LABEL` to the catalogue's `runner.scheduler` options. The RunOn "what happens"
sentences stay in the browser, branching on `remote`; moving them to a served `Copies.says` would
move byte formatting to the server, which plan 3's formatter work (X13) owns.
`mendel_compiler/emit.py:1370` (`process.executor = 'awsbatch'`) is runner knowledge in the
compiler; out of scope here, noted for a later plan.

**The catalogue's `runner.kind` and `source.kind`.** `comeni-core` cannot import `wiener-api`, and
a choice must have options (`settings/declare.py:156-159`; `Setting.check` refuses every value of
an empty choice). Both become `Setting.text(...)`. Wiener's `configured` remains the validator: it
already refuses an unknown kind and reports it under `unusable`, and the form offers the kinds
from `readWienerKinds`. See Alternatives.

### Data sources: `wiener_api/sources.py`

`DataSource` gains `label: ClassVar[str]`, `says: ClassVar[str]` and an abstract
`environment() -> dict[str, str]`. It gains no `scheme`: the cloud prefixes belong to
`comeni_core.data.placement.CLOUD`, and their copies are plan 3's (X5). `LocalRunner.source_environment`
merges `s.environment()`; `AwsBatchRunner.environment` and `AzureBatchRunner` build theirs from
the same helper on the source config. A runner states what it reads as `reads: ClassVar[frozenset
[str]]` of source kinds, and `reads_pattern`, `reads_bucket`, `cannot_read` ask `source.kind in
self.reads`, so the per-runner `source.kind == "s3"` tests go. `SourceKind` gains `fields` as
`Kind` does (names, pinned order). `SourceKindView{kind, label, says, fields: list[str]}`.

### Output kinds: `wiener_api/outputs.py` (new)

```python
class OutputKind(ABC):
    kind: ClassVar[str]; label: ClassVar[str]; plural: ClassVar[str]
    result: ClassVar[bool]                  # counted as a result (Outputs.tsx isResult)
    def claims(self, path: PurePosixPath) -> bool: ...
OUTPUT_KINDS: tuple[OutputKind, ...]   # in order: Fact, Index, Alignment, Reads, Table, Log
OTHER: OutputKind                      # the fallback
def kind_of_file(name: str) -> OutputKind: ...  # the first claimant in OUTPUT_KINDS order, else OTHER
```

**Here the first claimant wins**, unlike plan 1's exactly-one rule: today's rules overlap
(`x.measured.json` is a fact and matches the log rule's `\.json$`; `ReadsPerGene.out.tab` matches
the table and log rules), and the order is part of the rule. The test checks a table of answers
and that the order is `OUTPUT_KINDS`'s.

The rules are today's regexes from `kindOf`, applied to the **base name**, with one change for
folders: `Index` claims an index extension (`.bai`, `.csi`, `.crai`, `.fai`, `.tbi`) or a file
whose folder's name ends in `index` or `_idx` (`star_index/SA`, `salmon_index/…`), which is what
the `/` test was for. `sample1/…` and `multiqc_data/…` are classified by their names.

Name rules, not the output port's declared type (P4-1 F1's first fix): `ResultFile` is read off
disk under process folders (`runs.py:1068-1080`), and mapping a file back to a port needs the
emitted `publishDir` patterns, which this plan does not read. The port route stays open for a
later plan. `ResultFile`'s docstring ("nothing is inferred") changes to say `kind` is the one
inferred field, by name. `ResultFile.kind: str` is filled by `kind_of_file`.
`OutputKindView{kind, label, plural, result}`. `Outputs.tsx` deletes `kindOf` and groups by
`file.kind` with labels from `useWienerKinds().outputs`; its badge and style classes
(`Outputs.tsx:20-28`) stay keyed by kind id, with `bam` renamed `alignment`.

### Change kinds: `mendel_api/services/change_kinds.py` (new)

```python
class ChangeHandler(ABC):
    kinds: ClassVar[tuple[ChangeKind, ...]]     # one class may serve kinds that act alike (pin, producer)
    def check(self, stack, change: DecisionChange) -> None: ...               # refuse a bad id; default: nothing, stated per class
    def retracts(self, draft_id: str, change: DecisionChange) -> bool: ...    # is there something to retract
    def apply(self, draft_id: str, change: DecisionChange, stack, *, said, heard, who: str) -> bool: ...
    def describe(self, change: DecisionChange) -> str: ...
CHANGES: Mapping[ChangeKind, ChangeHandler]   # built from the classes; import-time check of coverage
def handler(kind: ChangeKind) -> ChangeHandler: ...
```

`check`, `retracts` and `describe` are abstract, so every class states its answer. `changes.check`,
`retracts_something`, `apply` and `describe` keep their signatures and delegate; their callers in
`mendel_agent/change.py` and `direct.py` do not change. The `family` map inside `apply` becomes a
`family: ClassVar[str]` on the classes that need it. `pin`'s retraction test is `apply`'s (type
and states), in one method. `observation` gets a sentence of its own. The guard scans
`mendel-api/src` only: a grep finds no change-kind comparison in `mendel-agent` or the browser.

### Tools: `comeni_ai/agent/tools.py`, `mendel_agent/families.py` (new)

```python
class ToolFamily(BaseModel):         # comeni_ai.agent.tools; frozen, because it is served
    name: str; one: str; many: str   # "looked at your data"; "read a step" / "read {n} steps"

UNKNOWN: ToolFamily                  # "used {n} tools": a name no toolset knows (an old record)

@dataclass(frozen=True)
class Tool:
    ...existing fields, `writes: bool = False` among them...
    done: str = field(kw_only=True)            # "Read the step {node}"   (required)
    doing: str = field(kw_only=True)           # "Reading the step {node}"
    family: ToolFamily = field(kw_only=True)
```

`kw_only` because `Tool` already has defaulted fields (`tools.py:28-40`). `Toolset` refuses at
construction a tool with an empty `done` or `doing`, and gains `facts(name) -> tuple[ToolFamily,
bool]` (family and `writes`; `(UNKNOWN, False)` for an unknown name). `mendel_agent/families.py`
declares `PIPELINE`, `STEP`, `DATA`, `REGISTRY`, `VALUE`, `TOOL`, `BUILD`, `COMPILE`, `CHANGE`,
`READ` (today's `PHRASE` words; `READ` is for read-only tools in no other family). Each
`Tool(...)` in `mendel_agent` (builder and forge) names its words and family; `_LABELS`, `_DOING`
and the lookup in `builder.label` go, and the annotator formats `tool.done` / `tool.doing`.

**The words are not stored.** `ToolCalled` (`comeni_ai/agent/events.py:69`) does not change:
stored conversations have no `family`, and the loop builds `ToolCalled` for names the toolset may
not know (`loop.py:182-186`). The served view `ToolCallEvent(events.ToolCalled, _Seq)`
(`mendel_agent/routes/authoring_chat.py:181`) gains `writes: bool` and `family: ToolFamily`,
filled when the route builds it from an event by `Toolset.facts(name)` for the conversation's
agent kind; live and stored events go through the same builder. `summary.ts` deletes `FAMILY`
and `PHRASE`, groups by `call.family.name` and formats `one` or `many`.

**Which results may not be logged** (P2-2 #7) is decided twice: the builder derives
`SAMPLE_KINDS` from `Mark.SAMPLE` over `AgentView` (`builder.py:193-207`); the forge compares
`event.view.get("kind") == "sample"` (`forge.py:342,352`), because its sample view
(`SampleHeadView`, `comeni_core/egress/forge.py:144`) sits in another union. One function,
`comeni_core.spell.marks.kinds_carrying(mark: Mark, *unions: object) -> frozenset[str]`, replaces
`builder._reaches` and both forge literals; each agent's `stored` and the forge's request choice
ask it.

### Model dialects: `comeni_ai/dialects.py` (new)

```python
class Dialect(ABC):                       # how a model id's prefix is called through LiteLLM
    prefixes: ClassVar[tuple[str, ...]]
    local: ClassVar[bool] = False
    marks_cache: ClassVar[bool] = False
    keeps_all_choices: ClassVar[bool] = False
    reply_format: ClassVar[type[ReplyFormat]]
    fixed: ClassVar[Mapping[str, object]] = {}     # call settings this route requires, e.g. {"temperature": 1.0}
    def claims(self, model: str) -> bool: ...
    def cache_key_params(self, cache_key: str) -> dict: ...
DIALECTS: tuple[Dialect, ...]   # Anthropic (anthropic/, claude, bedrock/anthropic, vertex_ai/claude, openrouter/anthropic/),
                                # OpenAI (openai/), ChatGPT (chatgpt/), Ollama (ollama/, ollama_chat/),
                                # LocalOpenAI (vllm/, hosted_vllm/, lm_studio/)
GENERIC: Dialect                # the fallback: in-prompt format, no marks
def dialect_of(model: str) -> Dialect: ...
```

`client.py:263` and `_cacheable` ask `dialect_of(model).marks_cache`; `_cache_params` asks
`cache_key_params`; `:591` asks `keeps_all_choices`; `formats.reply_format_for` asks
`reply_format` and `_BY_PREFIX` goes. **Local is not a prefix property alone**:
`tool_policy.py:28-29` also calls a model local when its `base_url` host is not a hosted one, and
LM Studio's models carry `openai/`. `tool_policy.is_local(access: ModelAccess) -> bool` keeps both
halves: `dialect_of(access.model).local or (access.base_url and host not in HOSTED)`; `LOCAL`
goes. `ModelAccess` applies `fixed` when it is built (`access.py`), so the browser's two
temperature rules go. `HOSTED` hostnames move to the provider classes (below). This removes X16's
duplicate Claude test; no other plan fixes it.

### Model providers: `comeni_core/settings/providers.py` (new)

A provider is what a person picks when connecting; a dialect is how its model ids are called.
Providers are data (no I/O), so they live in `comeni-core`, where the settings catalogue can read
them.

```python
class Provider(ABC):
    id: ClassVar[str]; label: ClassVar[str]; category: ClassVar[str]; mark: ClassVar[str]
    server: ClassVar[Literal["ollama", "openai_compatible", "hosted"]]
    endpoint: ClassVar[str]; detail: ClassVar[str]; docs: ClassVar[str]; key_url: ClassVar[str]
    def prefix(self, server: str) -> str: ...      # the dialect prefix its listed models get;
                                                   # only Custom reads `server` (ollama → ollama_chat/, else openai/)
    detect: ClassVar[tuple[str, ...]] = ()          # local endpoints to try, e.g. "http://ollama:11434"
    probed: ClassVar[bool] = True                   # False for a subscription (chatgpt)
    def headers(self, key: str | None) -> dict[str, str]: ...   # Bearer by default; Anthropic overrides
    def host(self) -> str | None: ...               # the hosted hostname, for tool_policy
PROVIDERS: tuple[Provider, ...]   # Ollama, LmStudio, OpenAI, Anthropic, Gemini, OpenRouter, ChatGpt, Custom
def provider_of(id: str) -> Provider: ...
```

The catalogue's `connection.provider` options are `[(p.id, p.label) for p in PROVIDERS]`.
`ConnectionDraft.provider` becomes `str` with a validator against `PROVIDERS` where `probed`;
`LocalProvider.provider` the same where `detect`. `probe.listed` takes a `Provider` and uses
`headers` and `prefix(server)`; `probe.PREFIX`, keyed on `connection.server`
(`catalogue.py:110`), goes. `connection.server` stays a stored setting (a custom server says what
it speaks); `Provider.server` is the preset's default for it. `model_setup.detect` loops over `provider.detect`.
`settings_actions.py:34` asks `provider.probed`. `tool_policy.HOSTED` is `{p.host() for p in
PROVIDERS} - {None}`. `ProviderView` carries every class attribute above but `detect`.
`providers.ts` deletes `PROVIDERS` and reads `useKinds().providers`; `providerOf` stays, over that
list. `ConnectionSetup.tsx:66,146` ask `provider.detect.length > 0` served as `detects: bool`.

The id is `lmstudio` everywhere; the dialect prefix for LM Studio stays `openai/`, as today.

### Model-call purposes: `mendel_api/authoring/types.py`

`Purpose` gains a `words` property backed by one mapping in the module, with a coverage test:
"the agent's turn", "summarising the conversation", and words for every older member. The words
are per call, so they go on the view the panel already reads: `AuthoringCallView.purpose_words:
str` (`mendel_api/routes/authoring.py:28-40`). `AuthoringCallView.purpose` stays `str` because
stored rows may hold a purpose no longer declared; an unknown one reads its id, and the test
covers every declared member. `format.ts` deletes `PURPOSE` and `purposeWords`.

### Forge pieces: `mendel_forge/pieces/`

`PieceKind` (the `Protocol`) gains:

```python
def matches(self, declaration: dict) -> bool: ...         # replaces `data.get("by") != "code"`
work: str                                                  # "tool" or "measuring", for mendel-api's WORK
pairs_with: frozenset[KindName]                            # service.py:184, a codec beside a format
```

These are members of the `PieceKind` `Protocol` (`kinds.py:93`), implemented on `MeasuringKind`
(`pieces/scaffold.py`) and overridden by `CodeMeasurerKind`, and on `ToolKind`. They are
declarative, so they belong on the kind. Proving and the command line are not: they launch
subprocesses and parse arguments, and `pieces` must not import `workshop` (which imports
`pieces.kinds`, `prove.py:24`). So the workshop owns two registries of its own, each built from
its classes with an import-time coverage assertion:

```python
# mendel_forge/workshop/proofs.py
class Proof(ABC):
    kind: ClassVar[KindName]
    def prove(self, ref: PieceRef, folder: Path, registry: Path) -> list[Problem]: ...
    def prove_on(self, ref, folder, registry, label: str, data: bytes) -> list[Problem]: ...
    def record_missing(self, ref, folder, registry) -> tuple[list[str], list[Problem]]: ...
PROOFS: Mapping[KindName, Proof]     # FormatProof, CodecProof, CodeMeasurerProof, ToolProof

# mendel_forge/workshop/cli.py
class CliShape(ABC):
    kind: ClassVar[KindName]
    def add_arguments(self, parser: argparse.ArgumentParser) -> None: ...
    def spec_from(self, args: argparse.Namespace) -> dict: ...
CLI_SHAPES: Mapping[KindName, CliShape]   # codec, format, code_measurer
```

`ToolProof.prove_on` and `.record_missing` give today's answers ("proven on public samples only",
`([], [])`). A test holds `set(PROOFS) == set(KINDS)` (the registered kinds) and `set(CLI_SHAPES) | {TOOL}
== set(KINDS)` (a tool is not CLI-creatable today; named so).
`PROVERS`, the `prove_on` ladder, `record_missing`'s kind test, `cli._spec` and the hand-written
`choices` go. `WORK` in `mendel-api` is built from `KINDS` and `kind.work`.

### Report blocks: `comeni_report/sections/base.py`, `render/`

Each block class and each cell class (`Text`, `Link`, `Code`, `Badge`, `sections/base.py:17-45`)
gains `markdown(self) -> …` (`list[str]` for a block, `str` for a cell): `_cell`
(`render/markdown.py:13-19`) and the template's `cell.kind` branch (`report.html.j2:15-16`) are the
same defect one level down. `_escape` and `_row` move to a leaf module `comeni_report/text.py`
that `sections/base.py` and `render/markdown.py` both import, since `render/markdown.py` already
imports `sections/base.py`. `MarkdownRenderer` loops over blocks and calls `markdown()`;
`Download.markdown()` says "The saved pipeline, `{filename}`, is attached to the HTML report."
The Jinja template includes `blocks/{{ b.kind }}.html.j2` and `cells/{{ c.kind }}.html.j2`, with
whitespace control (`{%- include … -%}`) so the HTML stays byte-identical. A test asserts every
member of `Block` and `Cell` has its own `markdown` and a template, and renders one of each.

`comeni_report/facts.py:260` and `sections/settings.py:14` compare `d.kind` with strings beside
`DecisionKind`; they move to `DecisionKind` members in the same task (a lead from P4-2's
"not reached", in this package).

### Input rules: `comeni_core/declared/constraints.py`

```python
class RuleShape(ABC):
    kind: ClassVar[str]                    # requires, forbids, one_of, any_of, all_or_none
    heading: ClassVar[str | None]          # a group's heading: "Pick exactly one"; None for a row
    def tag(self, names: list[str]) -> str: ...          # the card's words: "needs x, y"
    def blocks(self, when: list[str], names: list[str], port: str, in_use: set[str]) -> str | None: ...
    def brings(self, when: list[str], names: list[str], port: str) -> list[str]: ...
RULE_SHAPES: Mapping[str, RuleShape]
```

`InputRule` is defined in `mendel_api/services/build.py`, so the classes take its fields as plain
arguments (`when`, `names`) to stay in `comeni-core`. **`RuleShape` absorbs the existing
branches on `GroupKind`** in `constraints.py` (`:78,83` expanding a group into rows, `:170,172`
`group_sentence`, `:249` in `evaluate`): the three group shapes gain `rows(group) ->
list[ConstraintRow]` and `sentence(group) -> str`, so the evaluator and the words come from one
class. Plan 1 edits `constraints.py:290-296`, so plan 1 lands before this task. `rules_of` fills `InputRule.heading` and
`.tag`; the step's port view gains `blocked_by: str | None` and `brings: list[str]`, computed from
the shapes over the ports in use. `OptionalInputs.tsx` deletes `GROUP_WORDS`, `blockedBy` and the
cascade loop (it switches `p.brings` with the port), and `LivingCanvas.tsx` reads `rule.tag`.

### Who reads what in the browser

| Today | Reads instead |
|---|---|
| `phases.ts` `PHASES`, `colourOf`, `inkOf`; `model.ts` `TERMINAL`, `phaseWords`, `dotOf`; `RunPage.tsx` `inkOf`, `:91`; `DeleteRun.tsx` `FINISHED`; `progress.ts` `LIVE`; `Send.tsx:257`; `useDownload.ts:59-60`; `Bands.tsx:26,55-56`; `RegisteredTests.tsx:12,52,105,120` | `useWienerKinds().phases` and `TONES`; one `phaseOf(phase)` in `phases.ts` |
| `Runners.tsx` `KINDS`, `KIND_LABEL`, `SOURCE_KINDS`, `kindLabel`, `:56`; `RunOn.tsx` `KIND`; `RunPage.tsx:46,50`; `runners.ts:26-29,38`; `useSend.ts:24`; `RegisteredTests.tsx:50` | `useWienerKinds().runners`, `.sources`; `RunnerView.kind_label`, `.detail`, `.remote`; `RunnersPage.default` |
| `Outputs.tsx` `kindOf` | `ResultFile.kind`, `useWienerKinds().outputs` |
| `summary.ts` `FAMILY`, `PHRASE` | `ToolCallEvent.family`, `.writes` |
| `providers.ts` `PROVIDERS`; `ModelConnections.tsx:33`, `ModelPicker.tsx:120` | `useKinds().providers`; nothing (the dialect applies `fixed`) |
| `format.ts` `PURPOSE` | `AuthoringCallView.purpose_words` |
| `OptionalInputs.tsx` `GROUP_WORDS`, `blockedBy`, cascade; `LivingCanvas.tsx:223-227` | `InputRule.heading`, `.tag`; port `blocked_by`, `brings` |

## Alternatives considered

- **Enums with metadata everywhere, no classes.** Cheapest, and right where only words differ
  (phases, purposes). Wrong where behaviour differs (runners, changes, dialects, forge): the
  branches would remain in callers. Chosen only for words-only kinds.
- **Serve kinds as OpenAPI enum extensions** (`x-labels`) and generate TypeScript constants.
  No runtime request and `tsc` catches drift. Costs a custom generator step in `make client`, and
  runner fields and provider endpoints are not enum-shaped. Rejected; generated types still give
  the compile-time check on ids.
- **One endpoint per family** (`/runners/kinds`, `/sources/kinds`, …). More operations to keep
  in the openapi tables and served surface; no gain, as all are small and closed. Rejected.
- **A tone per phase versus a colour per phase on the server.** Colours are a design token and
  change with the theme; the server would carry CSS names. A tone is meaning; the browser maps it.
- **Runner-kind options in the catalogue.** A choice cannot have no options
  (`declare.py:156-159`). (a) Make `runner.kind` and `source.kind` text settings and let the form
  offer `readWienerKinds` (chosen; Wiener validates and reports an unknown kind under `unusable`).
  Cost: Settings' generic validation no longer refuses a misspelt kind at save; Wiener says so on
  the runners page instead. (b) Keep the options in the catalogue with a wiener-api test that they
  equal `KINDS`: one more copy of each label, held by a test. (c) Let Wiener push options into the
  catalogue at startup: a cross-service write for a label.
- **Field labels on the config models** (`Field(title=…)`). Puts every label beside the field it
  names, but the catalogue already serves them; two sources. Rejected: `Kind.fields` serves names.
- **Tool words stored on each event.** Simple to read back, but old records have none and an
  unknown tool's call would fail to record. Rejected: the view resolves them from the toolset.
- **Output kinds by the port's declared type.** More exact, but needs the emitted publish patterns
  to map a file to its port. Deferred; names are classified on the server for now.
- **Providers in `comeni-ai`** with the dialects. One package for "models", but the catalogue in
  `comeni-core` could then not list them, and `comeni-core` cannot import `comeni-ai`. Rejected.
- **Forge proofs as kind methods importing the harness.** Puts subprocess work in `pieces/`, which
  today holds only declarations. A `proof` object the workshop owns keeps that boundary.
- **Report blocks rendered by a renderer registry** (`MARKDOWN: dict[kind, fn]`) instead of block
  methods. Keeps blocks pure data, but is a second dict keyed by kind beside the union. Rejected;
  HTML is the exception because Jinja owns it, and the per-kind template file is its registry.
