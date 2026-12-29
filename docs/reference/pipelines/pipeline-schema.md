# `pipeline.yml` — the pipeline file

This is the pipeline. Read it, edit it, and rebuild the Nextflow from it:

```bash
uv run mendel emit build/pipeline.yml --out build/
```

It replaced three files — `pipeline.ir.json`, `mendel.lock.yml` and a publish bundle. Before
that, "what settings does this pipeline use, and why" was four files and four mechanisms, and
one of the four mechanisms carried nothing at all: a resolved value became a `params.<x>` line
in the workflow that no module read.

A `pipeline.yml` is **generated, never hand-authored from nothing**. Resolution needs a
registry and always will. This is the output of resolution that you may then edit; it is not a
second way in. `mendel build` is the only way to make one, from a starter: the same file
with only its `intent` and `facts` ([goal-schema.md](goal-schema.md)).

**It is a save file, and you are not its only reader.** Mendel is the engine and the AI is its
primary operator (`docs/design/mendel.md` §1, decided 2026-08-14): an agent writes one of these,
sets it down, picks it up later, tunes a setting and re-emits, rather than carrying a pipeline
around in its context. So every field here has two audiences — a person deciding whether to trust
this pipeline, and a machine deciding what to change. Where those pull apart, the machine's need
is the stricter one: a person reading a value with no reason beside it sees a blank and asks; a
model sees a blank and fills it. That is why a missing `why:` is a defect here rather than an
omission.

## What a pipeline directory holds

```
build/
  pipeline.yml       the pipeline — read this
  main.nf            generated
  nextflow.config    generated
  modules/           vendored module source
```

**The archive unit is the directory, not the file.** `pipeline.yml` is enough to regenerate
`main.nf` and `nextflow.config` byte for byte with no registry and no network. It is not enough
to *run*: `include` statements point into `modules/`, which `mendel build` copies in and `emit`
has no source to copy from. `mendel emit` refuses when `modules/` is missing rather than
writing a workflow that cannot launch.

What that buys is the part that matters for reproducing a decision: **emission no longer
depends on the registry.** `modules/` is inert vendored source; the registry is the thing that
resolves differently as it changes.

## The file

```yaml
version: 11

intent:                        # what was wanted
  want: [counts.matrix]
  constraints: {required_states: [{type_id: counts.matrix, states: [gene_level]}]}
                               # producers: [{site: {type_id: alignment.bam, states: []},
                               #   contract: nf-core/hisat2/align@2.2.2}]  — a tool you chose
facts:                         # what is known, each with where it came from
  inputs: [{type_id: fastq.reads}, {type_id: annotation.gtf}, {type_id: genome.fasta}]
  measurements:
    - {measurement: strandedness, value: reverse, source: said, by: null}

ai:                            # what could have been consulted, and what was
  available: []                # nothing was wired to a model
  used: []

registry:                      # provenance. NOT a dependency of `emit`.
  layers: [{name: comeni-registry-examples, digest: sha256:1a4f…}]
  displaced: []
  unverified: []

steps:
  - id: star_align
    module:
      contract_id: nf-core/star/align@2.7.11b
      digest: sha256:9f2c…
      container: community.wave.seqera.io/library/…
    process: STAR_ALIGN
    include: modules/nf-core/star/align/main
    why:                         # why THIS CONTRACT fills the step
      tier: 3
      source: resolver
      reason: "rule implementation:alignment where read_length is 150, measured: STAR's
               seed-and-extend search is built for long reads; doi:10.1093/…"
      premise:                   # the facts the rule read, and how good each one is
        - {id: read_length, value: 150, origin: measured}
      review_level: advisory     # derived from the tier, never stored
      from_layer: comeni-registry-examples
      displaced_layer: null
    presence:                    # why the step EXISTS, which is a different question
      tier: 1
      source: resolver
      reason: "the goal asks for counts.matrix"
      review_level: none
    ext_args: "--readFilesCommand zcat"
    inputs:
      - {port: reads, source: trimgalore.reads, states: [trimmed]}
      - {port: gtf, channel: annotation.gtf, states: []}
    call:
      - {ports: [reads]}
      - {literal: false, why: {tier: 1, source: resolver,
                               reason: "no GTF-free splice-junction path in this spine"}}
    settings:
      - name: seq_platform
        value: illumina
        via: ext
        key: args
        template: "--outSAMattrRGline 'ID:${meta.id}' 'SM:${meta.id}' 'PL:{value}'"
        why: {tier: 4, source: human, reason: "our sequencer"}

channels:                      # what the laboratory supplies
  - type_id: fastq.reads
    grain: sample               # or study: one file for the whole analysis
    params: [input]
    expression: "Channel.fromFilePairs(params.input, checkIfExists: true)…"
    meta: [{key: single_end, value: false}, {key: strandedness, value: reverse}]
    test_data: ["https://…/samplesheet.csv"]

decisions:                     # the review queue: tier 4, ties, overrides
  - kind: param
    key: star_align.seq_platform
    subject: seq_platform
    tier: 4
    candidates: [null]
    chosen: null
    resolved_by: flag-only
    reason: "nothing decided 'seq_platform'"
    human_override: illumina

emitted:                       # what was written, and what it was written from
  from_digest: sha256:c41a…
  files:
    - {name: main.nf, digest: sha256:7b31…}
    - {name: nextflow.config, digest: sha256:0ac9…}

gate: test                     # the strongest gate this pipeline actually passed
```

## The top-level keys

Model: `comeni_core.artifact.pipeline.Pipeline`

| Key | What it holds |
|---|---|
| `version` | the schema version. A newer one is **refused**, not partially read |
| `intent` | what was wanted: the types to end with, and anything pinned |
| `facts` | what is known: the inputs held, and each measurement with its source |
| `registry` | every layer that was loaded, pinned by content digest |
| `ai` | which model, if any, touched this. `available: []` means none was wired |
| `steps` | every process: the tool, why it was chosen, and every setting with its reason. A setting decided at run time also carries its lookup (`at_run`): the fact, the step that measures it, every row and the fallback, and `meta: meta2` when the fact reaches the step on another input than its first |
| `confirms` | each estimate a decision rested on (a fact read from part of the data), the step that measures it again over all of it, and the decisions that used it. After the run, the run page shows whether they agree |
| `sheet_facts` | the facts each sample's samplesheet row states, with their allowed values; left out when there are none |
| `channels` | how the steps are wired to each other |
| `decisions` | the record of every ambiguity, so a rerun replays rather than re-asks |
| `ai_choices` | what the builder agent chose, by step (`chose <tool>`, `set <setting> to <value>`), and whether a person reviewed it as it stands; left out when the agent chose nothing. Never a reason to refuse keeping; a reviewed choice counts as a person's answer when rules are learned |
| `emitted` | the files that were written, each by digest |
| `gate` | the strongest gate this pipeline actually passed |
| `about` | what the pipeline report needs from the registry: each tool's name, description, homepage and citation, the registry release and its signature, and the goal in words; left out when the pipeline was built without it |
| `input_form` | what a laboratory must supply at run time |

Each is described below.

## Section by section

### `version`

What schema this file uses. **A file from an earlier release is upgraded as it is read**, one
step per version, from version 10 (Comeni 0.0.1) onward; nothing emitted changes. A newer file
is refused (`MD0207`) rather than read for the parts this Mendel recognises — an older build
silently ignoring a section a newer one added is how a pipeline gets emitted without whatever
that section carried. A version older than any release is refused too: copy its intent and facts
into a starter and run `mendel build`.

### `intent` and `facts` — inert to `emit`

What was wanted, and what is known about the data. **Editing either changes nothing until
`mendel upgrade`.** Together they are the input to resolution.

That is worth stating rather than leaving implicit, for two reasons. A reader who finds
`strandedness: reverse` under `facts:` in a file they were told to edit will reasonably expect
changing it to matter. And `emit` could not honour it even in principle: validating a profile
needs the measurement registry, and `emit` has no registry by design. The facts emission needs
are already materialised into `channels[].meta`.

To change what was wanted or what is known, edit it and run `mendel upgrade`, which re-resolves
against a registry.

`intent.constraints.producers` holds the tools a person chose: each names a `site` (the type a step
makes, with its states) and the `contract` to use there. The resolver uses it in place of its
own pick, at tier 4 with your name on it and the engine's pick in the reason, and `upgrade`
keeps it. It is left out of the file when you chose none.

Three more lists hold a person's structural intent, each left out when empty, each kept by
`upgrade` and honoured on every re-plan:

- `absent_roles`: roles switched off (`{role: trimming}`). No step fills them. If the goal needs
  one, the build stops with `MD0319`.
- `exclusions`: a tool excluded at a site (`{site: …, contract: …}`). The resolver takes the next
  tool there, and its reason says what you excluded. If none is left: `MD0320`.
- `sources`: which tool feeds a step's input (`{consumer: …, port: …, producer: …}`). The
  resolver routes that tool and wires it, recorded as your choice. If its output cannot feed the
  input: `MD0321`.

Each entry under `facts.measurements` says where its value came from: `source: said` for
something a person said, `source: measured` for something measured from the data. A measured
value names what measured it, in one of two ways:

- `by:` a contract, when a profiling step in a pipeline measured it.
- `pieces:` the inspector pieces, when an uploaded sample was measured, e.g.
  `[fastq@1.1.0, read_length@1.0.0]`, with `evidence:` saying how much was read
  (`records`, `rows`, `share`). Both are left out when nothing was inspected.

```yaml
      - {measurement: read_length, value: 151, source: measured, by: null,
         pieces: [fastq@1.1.0, read_length@1.0.0], evidence: {records: 8412, share: 0.97}}
```

### `registry` — provenance, not a dependency

Which layers built this, by name and content digest; what an overlay displaced; and which
contracts had no module source to check against. `emit` reads none of it.

Layer **names** rather than paths, deliberately. A path is meaningless on the machine that
reads the file, and invariant 15 keeps filesystem paths out of anything shareable.

Each layer also says **where to fetch it**, kept apart from what it is (the `digest`), when
the build ran on a git checkout:

| Field | Holds |
|---|---|
| `source` | the repository's network URL, with any password or token removed. Left out for a layer outside git, or whose remote is a folder on that machine |
| `commit` | the full commit the layer was at |
| `dirty` | `true` when the layer had uncommitted edits, so its commit does not hold what was built |
| `path` | the layer's folder inside the repository, e.g. `registry`. Left out when the layer is the repository's top folder |

A layer with no `source` cannot be fetched from the file alone (`MD0231`), and one with
`dirty: true` cannot be rebuilt from its commit (`MD0232`). Both warn; neither refuses. The
builder's preview of `pipeline.yml` shows the same warnings beside the file.
`mendel upgrade` names the commit a changed layer was locked at.

### `steps` — what runs, pinned, with its reasons

One entry per process. `module` pins the contract by content digest and records the container
as the contract declared it — a version string cannot pin a contract, because a contract can be
edited without its `@version` moving, and in a private overlay it routinely is.

`why` is on the step and on every setting: the tier it exited at, who settled it, which layer it
came from, and the citation. This is the legibility the four-file split could not provide — the
answer sits beside the value instead of in a decision record you had to join by hand.

**`why` and `presence` answer two different questions**, and version 3 stopped conflating them.
`presence` is why the step is here at all — a downstream port required its output, or the goal
asked for it — and `why` is why *this contract* fills it. A module chosen because it was the only
candidate used to report tier 1, *"no choice exists, inputs force it"*, when what forced it was
the contents of the registry: install a second sorter tomorrow and the same pipeline becomes a
real choice. A reader deciding whether a step can be removed is reading `presence`; a reader
deciding whether the right tool was picked is reading `why`.

**`why.premise` is what tier 3 asks you to check.** Tier 3 is *advisory*: the rule matched, and
the person responsible for the analysis should check the fact it read. Until version 3 there was
no premise in the file to check. Each entry carries the fact, its value, and its `origin`:

| `origin` | means |
|---|---|
| `measured` | a tool looked at the data and produced this |
| `asserted` | somebody typed it into the goal file, or answered it afterwards |
| `derived` | a `derives:` block worked it out; nothing measured it |
| `goal` | the goal's own shape, such as `required_states` |
| `unmeasured` | the fact is absent, and a row testing `absent` read that |

The distinction between `measured` and `asserted` is the one a clinical reviewer needs: a
measured 150bp read length is a fact a
profiling run established, and an asserted one is a claim by whoever wrote the goal. Both are
legitimate; only one is checkable.

The same fact appears twice on purpose. `reason` states it as a sentence — *"where read_length is
150, measured"* — and `premise` states it as records a policy can read. Shipping only the mapping
would repeat, one level up, the defect this whole format was reformed to fix: the reason used to
read `matched {'read_length': '>= 70'}`, a Python dict repr reporting the **predicate** and never
the value, so a reader learned what the rule tested and never what it found.

`review_level` is derived from the tier and never stored, so the two cannot disagree. It is
carried because `tier: 3` is a number whose meaning otherwise lives in a table in another
document, and this file is the thing a stranger opens.

`inputs` says where each consumed port comes from: `source: <step>.<port>` for something an
earlier step produced, or `channel: <type_id>` for something the laboratory supplies. Exactly
one of the two (`MD0215`) — the written file carries both keys with one of them `null`, and the
example above elides the nulls for readability.

`call` is the process's positional arguments, including tier-1 literals that appeared in no
artifact at all before this — `STAR_ALIGN(reads, index, gtf, false)` recorded neither that
`false` nor why. Each `CallArg` is exactly one of three shapes, written out with no positional
shorthand (a second reading of one field is how root G miswires a pipeline silently):

| field | is | example |
|---|---|---|
| `ports` | one or more channels carrying named ports | `{ports: [reads]}` |
| `ports` with `pad` | the ports' tuple, then that many empty paths (#507) | `{ports: [reports], pad: 4}` |
| `literal` | a positional constant the process takes | `{literal: false, why: {…}}` |
| `empty_width` | an empty placeholder channel, and its **tuple width** | `{empty_width: 2, why: {…}}` |

`empty_width` is the arity of an empty tuple `[[:], []]` handed to an input the goal does not
fill — Nextflow matches arity, so a 2-tuple in a 3-tuple slot dies at launch. A literal and an
empty placeholder each carry a `why`: a positional choice is a decision, and `NfInput.empty`
already required a `because`, so the artifact records the whole provenance rather than an
exception for the one route that had no artifact.

A step whose tool has optional inputs (#460) also records them:

| field | is |
|---|---|
| `input_states` | each optional input's state — `off`, `optional` or `required` — with who set it (`person` or `router`) and why |
| `run_rules` | constraints only a run can settle, as the pipeline's own params: `{given: [gff], requires: [fasta], says: "…"}` |

An input that is `off` is passed as its empty placeholder (`empty_width`). The emitted workflow
checks each `run_rule` before any process starts — `if (params.gff && !params.fasta) { error
"…" }` — and the run sheet checks it before sending. Both fields are left out when empty.

### `settings` — and where each value goes

Every setting declares the **route** that carries it to the tool. There are three destinations,
and a setting without one is refused (`MD0200`):

| `via:` | lands in | `key:` |
|---|---|---|
| `ext` | `process { withName: X { ext.<key> = … } }` | `args`, `args2`, `args3`, `prefix` |
| `meta` | the channel's `meta` map | — |
| `directive` | a process directive such as `cpus` | — |

`via: ext` with an `args` key also needs a `template` mentioning `{value}` — a template that
forgets it renders real flags and silently discards your value, which is harder to spot than an
honest no-op (`MD0204`).

**Values are validated, not escaped.** A substituted value may contain letters, digits and
`_ . : + -` only, or be a number or a boolean (`MD0201`). Escaping-for-context is where
injection bugs live, and a value that cannot contain a quote cannot close one. If a real tool
setting needs a space or a slash, that is a case we assumed did not exist rather than one we
decided to forbid — please report it.

**Answering a tier-4 question is editing this file.** Set the `value`, run `mendel emit`, and
the answer reaches the tool. The tier stays 4: resolution met a real ambiguity and could not
settle it, and a reviewer needs to see that the pipeline contains a question somebody had to
answer. What clears is the *review*, not the tier — `mendel build` then prints `ANSWERED`
rather than `REVIEW`.

### `channels` — what the laboratory supplies

One entry per type consumed but not produced inside the pipeline. `expression` is the Groovy
that reads it, declared by the type's vocabulary rather than built into the compiler — the
compiler has no built-in idea what a FASTQ is. `params` lists the `params.<name>` that
expression references, and must agree with it (`MD0211`).

`meta` carries the measured facts a module reads. This is how `strandedness: reverse` becomes
featureCounts' `-s 2`: the module contains that translation, so the fact travels and the module
decides what to do with it.

A channel marked `optional: true` (#460) is one each run may leave empty. Its
`absent_width` is the empty tuple its steps take instead, and the workflow reads it as
`params.<name> ? <expression> : Channel.value(<empty tuple>)`. It is optional only when every
step it feeds has it as an optional input; one step that needs it every run makes it required.

A channel with a `table` (#466) is a study input given as several items, such as several
databases. Its parameter is a CSV with a `name` column, the table's file `columns`, and one column
per item fact a step selects on (`facts`). The run stops naming the row on a blank or repeated
name, or a file that does not exist. Each item's `meta` is `[id: <name>, <facts>]`, and a step
reading a sample and the table runs on every pair, the item's `meta` on the sample's under the
table's `name` (the type's family, such as `database`). Each pair publishes under
`<sample>_<item>`, as does every step after it until a gather, a contract's own prefix kept and
suffixed; a table no row of which the step reads stops the run. No step after the cross may join,
group or merge parts by sample, and a step crosses one table (`MD0348`). A step crossing a table,
or after one, is never split into parts.

`test_data` points at a small public example, pinned to a commit. Never a laboratory's own
path — this file is shareable, and a dataset that moves is one you cannot compare a result
against next year.

### `sheet_facts` — facts each sample's row states

Present when a person said a fact differs between samples (`intent.constraints.varies`, #466).
Each is a samplesheet column with its `kind`, allowed `values` or `minimum`/`maximum`, whether a
row must fill it (`required`) and whether a blank or `auto` is measured in the run (`auto`). The
pipeline checks every cell before any sample is processed and stops naming the row, the sample
and the column. Each value reaches the sample's `meta` under the fact's id and, where a module
reads it, under the module's key (`single_end` for `paired`). A pipeline whose varying facts are
not its columns is refused (`MD0335`). Any `sheet_facts` make the input a samplesheet.

A step's `sample_rules` are the tool's rules each sample's facts settle; a setting's `at_run`
lists every fact it reads, each with its `source`: `cell`, `measured` or `cell_or_measured`.

When each sample's tool is chosen per sample, a step only some samples take has a `guard`: a
`lookup` in the same form as `at_run`, whose rows give a tool, and the tools whose samples it
`takes`. Where the branches rejoin, a step input names its first producer in `source` and the
others in `mixed`. See [a tool chosen per sample](../registry/rule-schema.md#a-tool-chosen-per-sample).

A step that can run on parts of each sample has `parts`: whether it is `on`, the `splitter`, the
`mergers` for each output read, and `because`. It is recorded when a person keeps the step whole
too. Where it is on, the step's input from the splitter says `parts: spread` (each sample's parts
become items carrying `meta.part`), and each merger's input says `parts: gather` (one sample's
parts, gathered as soon as they are all done). Each part publishes under
`<sample>.part<n>`.

### `decisions` — the review queue

Every ambiguity, what was on the table, what was taken, and by whom. `human_override` **records**
a person's answer — it is what `mendel upgrade` replays rather than re-asking — but it is not
where you *write* one. The single writable home of a tier-4 answer is `settings[].value` (see
`settings`, above); `human_override` is derived from it, and a stored one that contradicts the
value is refused (`MD0218`) rather than silently preferred by whichever verb reads it. A setting
that claims `why.source: human` must have a matching non-null `human_override` — a review cleared
by assertion, with no recorded answer behind it, is refused (`MD0220`).

`unknown` (producer and setting decisions, absent when empty) names the facts a rule needed and
nobody knew: the question is open because of them, and answering one (`read_length: 150`) lets the
rule decide on the next resolve. On a setting decision it means a rule decides that setting but no
row could apply, so the setting is open on any route, with the rule's values as its choices.
Absent means not waiting on a fact, or written before the field.

`tied` (setting decisions only, absent when false) means two rows of a `hit: unique` rule matched
with different values: the question is open on any route and is never settled by row order. Both
fields are omitted when empty, so schema 11 stands.

**So answering a tier-4 question is two edits and neither of them is `human_override`.** Change
`settings[].value`, and change the `why.reason` beside it to say why you chose that — then
re-emit. `upgrade` promotes the answer, sets `source: human`, and **keeps the sentence you
wrote**, recording it as `override_reason` on the decision. Leave `why.source` alone: setting it
by hand is what `MD0220` refuses, because a claim that a person decided must be backed by the
record of a person deciding.

Until Plan 1.14 the sentence did not survive. `why.reason` was re-derived from the resolver on
every re-materialisation, so a hand-written *"our sequencer is an Illumina NovaSeq X; lab SOP
BIOINF-014"* was replaced by *"selected the first of 1 candidates without judgement — please
review"* under `source: human` — the artifact telling a stranger that a value a human chose was
picked without judgement (A77, A111). `MD0220`'s own message used to say *"set the decision's
human_override"*, contradicting the paragraph above it; that was A112, and it now points here.

Two things can happen to a recorded answer when the registry moves, and they are not the same
event:

- **stale** — the question is still asked but its options moved, so the answer no longer fits.
  Re-asked and flagged, because replaying would assert a choice between options that no longer
  exist.
- **orphaned** — the question is not asked at all: the step is gone, or a rule now decides it.
  **Refused** (`MD0203`), because there is nothing left for the answer to be an answer to.

### `emitted` — and why `from_digest` exists

`files` records the digest of each generated file, so a hand-edited `main.nf` is caught
(`MD0214`).

`from_digest` catches the opposite and likelier mistake: **Nextflow runs `main.nf`, not
`pipeline.yml`.** Edit the file you were told to edit, forget to re-emit, and the pipeline that
runs is not the pipeline that is documented — with every file digest matching, because the
bytes on disk are exactly what was written. `from_digest` is the digest of everything above it,
so that divergence is detectable (`MD0213`).

`mendel emit` reports `MD0213` and cures it. `mendel upgrade` and `mendel publish` refuse,
because both make statements about the generated files and a `main.nf` built from a different
`pipeline.yml` makes those statements about nothing.

### `gate`

The strongest gate this pipeline actually passed, or `null`. **`null` is not a weak gate — it
is no evidence at all**, and it must read differently from `lint`.

Only `--gate test` runs the tools on data. Conformance, `nextflow lint`, `-preview` and
`-stub-run` all pass a mis-wired pipeline, because nf-core stubs never read their inputs.
Requiring `test` to publish was considered and rejected — minutes, Docker and network per
publish is too high a floor — so the file carries the evidence instead and a curator may
decline a pipeline that never ran the gate which checks wiring.

### `about`

**What the report reads, so the file explains itself.** Written when the pipeline is built: each
tool a step uses, as the registry describes it (name, description, homepage, citation), the
registry release with what its signature showed, and what was asked for in words. Nothing
reads it to build or run the pipeline, and editing it changes no generated file. It is a
snapshot, like the layer digests: a report made later, even by a server with no registry,
describes the tools this pipeline was built with.

### `ai`

**What could have been consulted for this build, and what was.**

```yaml
ai:
  available: []      # which of the four declared AI points had an adapter
  used: []           # which of them actually answered
```

Both empty is a **positive statement**: nothing was wired to a model, so nothing could have been
consulted. Writing it down is the difference between the file saying so and merely not
mentioning it.

**Why this exists rather than trusting `why.source`.** A value settled by a model records
`source: model`, and that is the answer for a reader who wants to know *who decided this one
thing*. But `source` is set by the resolver about itself, so its absence proves nothing: an
adapter that writes `resolver` on every value is indistinguishable from the deterministic ladder.
`ai.available` is a different kind of fact — how the build was configured — and it is what makes
"no model" checkable at all. `MD0225` refuses a file whose values claim a model while
`available` says none was wired.

**The limit, so the field is not read as more than it is.** This proves the negative and not the
positive. It cannot catch a dishonest adapter, and it does not try to; that would need an
attestation, which is a different design. Same standing as `confidence` and `reason` —
declared vocabulary rather than proof.

**`[]` and absence are different.** A file with no `ai:` section was written before the question
existed and states nothing; `MD0225` does not apply to it. A file with `available: []` states
that somebody looked and nothing was wired. Collapsing the two would invent a statement nobody
made.

## Editing it safely

1. Edit `pipeline.yml`.
2. `mendel emit build/pipeline.yml --out build/`
3. `nextflow run build/main.nf -profile test,docker`

Skip step 2 and the next Mendel verb that opens the directory will tell you (`MD0213`).

Edit `main.nf` instead and `mendel emit` refuses (`MD0214`) rather than overwriting your change
in silence — and its message names `pipeline.yml`, because somebody editing the workflow was
trying to change the pipeline and that is the file which does it.

## See also

- [cli.md](cli.md) — the verbs and their flags
- [diagnostics.md](diagnostics.md) — every code, what it says, and whether it refuses
- [goal-schema.md](goal-schema.md) — what goes in `goal:`
- [The four tiers](../../explanation/decision-tiers.md) — what the four tiers mean
