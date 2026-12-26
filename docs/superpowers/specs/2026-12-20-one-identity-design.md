# One object, one identity: audit and design

**Status:** approved 2026-12-20. Audit 3 of [the series](../../notes/audits.md). It joins
[One pipeline](2026-12-19-one-pipeline-design.md) and [One dataset](2026-12-20-one-dataset-design.md),
both approved, and settles what each thing *is* and how it is recognised. Where they differ, this
one holds.

## What was asked

For everything on the two paths: how many classes claim to be it, what identifies it, and does that
identity hold? The last part was measured: every field of a built pipeline was changed, one at a
time (158 that stay valid), to see which checks noticed.

## What was found

| # | Finding | Severity | Seen |
|---|---|---|---|
| I1 | **A sample's name is run as a command.** The name, taken from a file name, goes into each tool's script as it is. `S1$(id -u)` ran and produced `S10.bam`; a space stops the run | wrong result, unsafe | real Nextflow, nf-core's own pattern |
| I2 | **"Is it the same pipeline?" has two answers.** Opening a file uses its own comparison, which misses 51 of the fields that change what runs: wiring, inputs, the per-sample rule, the container. It then says *no differences* | wrong result | field by field |
| I3 | **Changes that run nothing make another pipeline.** 102 fields do, such as a reason or a citation. Marking an AI choice as reviewed makes an earlier run read as an *earlier version* | misleading | field by field |
| I4 | **Tool code has no identity where it runs.** Two uploads with different tool code count as the same pipeline, and nothing compares the code with what the file pins | wrong result, unsafe | Wiener's routes |
| I5 | **Outputs find their sample by guessing from the file name**, among the samples the analysis has today | misleading | read |
| I6 | **A hash of a path looks like a hash of a file.** A reference's id is `sha256:` of where it is, so a changed file keeps its id | fragile | read |
| I7 | **Many classes for one thing**, each with its own fields: at least ten for a fact, five for a file, four for a sample, four for a step in a drawing | fragile | counted |

Sound: the pipeline's own digest noticed all 158 changes and survives being saved and read back.
It is the base of what follows.

## The objects

One class for each thing, in `comeni-core`, immutable, with one identity. Everything else is a view.

| Thing | The class | Its identity is | Replaces |
|---|---|---|---|
| A file of data | `DataFile` | where it is; its **stamp** says which bytes | `ScannedFile`, `LocalFile`/`CloudFile` as records, path hashes |
| A sample | `Sample` | its files; it also has a **key** and a name | `DataSample`, `StoredSample`, `StagedSample`, names as keys |
| A fact | `Fact` | what is measured, and of what | the ten fact classes; the stores keep it, views show it |
| The data | `Dataset` | its samples, references, stamps and facts | today's folders, read again at each step |
| What was decided | `Decisions` | its entries | already one class |
| The pipeline | `Pipeline` | its whole text: the **record digest** | the drawing as a source |
| An engine result | `Build` | its pipeline, and what it was made from | `Blueprint`, `DraftGraph` + `DraftProvenance` |
| What runs | `Bundle` | the bytes that run: the **run digest** | the zip, and `differences` as a test of equality |
| A delivery | `Placement` | its dataset and destination | three runner paths and the download's |
| A run | `Run` | its id; it holds one bundle and one dataset | today's analysis on the Run page |
| A picture | `Drawing` | none: it is always made from a `Pipeline` | five derivations |
| An open question | `Question` | its decision | five definitions |

### Two digests for a pipeline, and only two

- **Record digest**: every word, reasons and reviews included. *Is this the same document?* Used for
  *changed since saved* and for proving a file was not altered.
- **Run digest**: the workflow, its config and all tool code, hashed as files. *Does this run the
  same?* Used to match runs to pipelines, to open a file, and by Wiener. It is taken from the bytes
  that will run, so it cannot forget a field.

`Bundle` carries a list of its files with their digests. Wiener computes the run digest again when a
bundle arrives and before it launches, and refuses one that does not match.

### A sample's name, key and identity

- **Name**: what people see. Any text. Never an identity, never in a script.
- **Key**: letters, digits, `_`, `-` and `.`, unique in the dataset ignoring case, made once. It is
  what Nextflow is given and what output files start with. A safe, unique name is its own key.
- **Identity**: its files. Labels, left-out marks and facts hold it. When a person changes a pairing,
  that change moves them to the new sample.

The Run page finds an output's sample from the keys in the run's manifest. `main.nf` also refuses a
key that is not safe, so a samplesheet written by hand is held to the same rule.

### Digests cannot be mixed up

A digest says what it is of: `dataset:sha256:…`, `run:sha256:…`, `file:sha256:…`. They are
made by one module, and two kinds are never equal. A path is never hashed as an identity.

Every main object extends one superclass, `Identified`, which is frozen, works out the identity from
all its fields, and makes a class list any field that does not count, with the reason.

## How it is kept true

These are contracts on the objects, so a new class or field meets them without another audit.

| Contract | What it does |
|---|---|
| **Every field counts, or says why not** | The experiment above, kept as a test for every object: change each field and require its identity to change, or the field to be on a short list with a reason. A new field fails until someone decides |
| **Run digest means runs the same** | For varied pipelines, the run digest changes exactly when the bytes that run change |
| **Save, read, same** | Every object survives storage and transport with the same identity, whatever the order or process |
| **The relay** | One analysis goes from folders to results for **every** destination, and the identities are compared at each handover: dataset, build, file, bundle, Wiener, delivery, manifest, results |
| **One maker** | A guard allows one place to construct each object, and fails on code that turns a view back into one |
| **Awkward data** | One shared set used by every test: repeated names, spaces, quotes, `$()`, accents, links, one file twice, mixed read lengths, a missing mate, names differing only in case |

## Alternatives

| | For | Against |
|---|---|---|
| **Build the objects first, and fix the faults on them (proposed)** | each fault is fixed once, where it belongs | 0.0.5 is larger |
| Patch the faults for 0.0.5, build the objects after | sooner | most patches are thrown away, and the code is wrong in new ways meanwhile |
| Keep today's classes and add comparisons between them | least change | finds differences, does not prevent them |

## What this changes for people

- Files saved by 0.0.4 still open. They are built again and shown with what differs.
- Earlier runs are matched by analysis, as now; they have no run digest and no manifest, and say so.
- Output file names change only for samples whose names were not safe.
