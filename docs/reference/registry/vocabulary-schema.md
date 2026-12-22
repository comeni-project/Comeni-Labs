# Vocabulary schema

A vocabulary file declares **one type**: what it is called, which states it may carry, and how
it enters a pipeline when nothing upstream produces it.

Types are what routing matches on. `fastq.reads` and `alignment.bam` are types; `trimmed` and
`coordinate_sorted` are states of them.

```yaml
# registry/vocabulary/types/fastq.reads.yml
declares: vocabulary
id: fastq.reads
states: [trimmed, deduplicated, subsampled]
sample_columns: 2
param: input
entry_channel: "Channel.fromFilePairs(params.{param}, checkIfExists: true).map { id, reads -> [ [id: id], reads ] }"
test_data:
  - "https://.../SRR6357070_1.fastq.gz"
  - "https://.../SRR6357070_2.fastq.gz"
```

**Where the file sits is free.** The public registry keeps general types in `vocabulary/types/`
and puts a type with the only tool that produces it — `genome.index.star.yml` lives in
`tools/nf-core/star/types/`. The loader reads `declares:`, not the path.

**`id:` is required**, and `MD0012` refuses a file without one. The filename used to be the id;
once a file could live anywhere, `align.type.yml` in a tool folder would have silently declared
a type called `align.type`.

## Fields

Model: `comeni_core.declared.vocabulary.TypeDeclaration`

| Field | Type | Default | Meaning |
|---|---|---|---|
| `id` | string | *required* | the type id. Validated, because it is emitted as a channel name |
| `states` | [string] | `[]` | every state this type may carry. **Closed** — an undeclared state fails to load |
| `sample_columns` | integer | `1` | how many samplesheet columns one sample occupies. **1 or 2** |
| `second_may_be_blank` | boolean | `false` | of two columns, a sample may leave the second blank: single-end reads are one file |
| `grain` | string | `sample` | `sample` or `study`: how many arrive, relative to the analysis |
| `entry_channel` | string \| null | `null` | Groovy producing this type when nothing upstream does |
| `param` | string \| null | `null` | the parameter `entry_channel` reads. Defaults to the id's last segment |
| `test_data` | string \| [string] \| null | `null` | a pinned example, for the generated `test` profile |
| `name` | string \| null | `null` | what a person calls it, as it reads mid-sentence: *gene annotation (GTF)*. Absent, the id is shown. Read by nothing that builds |
| `explain` | string \| null | `null` | what it is and where it usually comes from, one short paragraph shown under a question about it and handed to the AI as a source |
| `standard` | [entry] | `[]` | standard references of this type, downloaded once per machine when a person switches downloads on (#514). See below |
| `extensions` | [string] | `[]` | the file endings a file of this type has, lower-case with the dot and without compression (`.gff`, `.gff3`). A file is recognised as this type by them; with none, the id's last word is used |
| `stub` | string \| null | `null` | the ending of the empty stand-in file a stub run is given; the first of `extensions` when unset |

### `standard`: public downloads, pinned

```yaml
standard:
  - set: grch38-ensembl-116           # files of one set are offered as one choice
    label: Human GRCh38 · Ensembl 116  # the same on every type in the set
    url: https://ftp.ensembl.org/pub/release-116/gtf/homo_sapiens/Homo_sapiens.GRCh38.116.gtf.gz
    sha256: ed992f0e…                  # 64 hex characters, of the file as served
    size: 141121632                    # bytes as served; a larger download is stopped
    unpack: gzip                       # gzip | none
    licence: Ensembl places no restrictions on the use of its data (…)
```

A set gathers one release's files across types, such as a genome and the annotation that goes
with it, so the two always agree. `url` must be `https`. A file is used only if its sha256
matches; one that does not is deleted. A set whose label differs between types is refused at
load, because its files are one choice. Take each checksum from the file itself, never from a
listing.

### `states` is closed, and that is the point

A contract using a state no vocabulary declares **fails to load**. New states arrive by review,
as a data change — never as a code change. That is what makes a state mean
the same thing in two contracts written a year apart.

### `grain`: `study` or `sample`

A reference genome is `study`: one file for the whole analysis, so it must emit as a **value**
channel. A Nextflow process with several *queue* inputs runs as many times as the shortest, so
a queue of one genome silently capped a twenty-four-sample run at one invocation.

A pipeline may override this, and the override carries a reason into `pipeline.yml` — per-sample
annotation instead of a shared one is a judgement about an experiment, and no judgement here is
silent.

### `sample_columns` is not derivable

`fastq.reads` is 2 — `fastq_1` and `fastq_2`, nf-core's convention, an empty second column
meaning single-end. `annotation.gtf` is 1.

Nothing about the id or the states says a FASTQ arrives in pairs. The entry channel says it only
by using `fromFilePairs`, which is a fact about the glob, not about the type. So it is declared.

Column **names** come from the channel rather than from here: `reads` becomes `reads_1` and
`reads_2`; a pipeline taking two GTFs gets `gtf` and `gtf_2`.

### `entry_channel` is the one place unbounded Groovy is allowed

It is emitted verbatim, and that is the designed exception rather than an oversight.

It carries **one placeholder**, `{param}`, substituted at materialisation with the channel's own
parameter. Not a template language — one substitution, matched as seven literal characters,
because `{` is legal Groovy and appears throughout these expressions already.

It used to hold a literal `params.<name>`, which fused a *pipeline* decision into a *type*: two
channels of the same type shared one parameter and were therefore one hole, whatever the pipeline
said.

## The stacked result

When layers load, all the type files merge into one object. You do not write this — it is what
the resolver reads.

Model: `comeni_core.declared.vocabulary.Vocabulary`

| Field | Type | Meaning |
|---|---|---|
| `types` | dict | every type id to its declared states |
| `displaced` | list | which layer replaced which, recorded rather than silent |
| `test_data` | dict | per type, from `test_data` above |
| `params` | dict | per type, from `param` above |
| `columns` | dict | per type, from `sample_columns` above |
| `grains` | dict | per type, from `grain` above |
| `blank_second` | set | the types whose `second_may_be_blank` is true |
| `entry_channels` | dict | per type, from `entry_channel` above |
| `names` | dict | per type that declares one, from `name` above |
| `explains` | dict | per type that declares one, from `explain` above |
| `standards` | list | each `set`, with its files across types, sorted by set and then by type |
| `extensions` | dict | per type that declares them, from `extensions` above |
| `stubs` | dict | per type with a `stub` or an extension, the stand-in file's ending |

**Overlays extend or replace.** `states:` replaces a type's states; `add_states:` extends them.
A replacement is recorded as a `Displacement` and printed in the build's `OVERLAY` block, so an
installed overlay can never reroute a pipeline silently.

## See also

- [Registry layers](../../how-to/registry/add-layer.md) — how a stack is assembled
- [Routing](../../explanation/tool-selection.md) — what types and states are matched on
- [Contract schema](contract-schema.md) — what consumes and produces these types
