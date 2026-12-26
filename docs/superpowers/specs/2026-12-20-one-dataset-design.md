# One dataset: audit and design

**Status:** proposed, 2026-12-20. Audit 2 of [the series](../../notes/audits.md). It follows the rule
of [One pipeline](2026-12-19-one-pipeline-design.md).

## The path of the data

```
folders ticked ─► files listed ─► samples named, paired ─► facts measured ─► pipeline built
     (machine or bucket)                                        │
                                        labels, samples left out ┘
Run ─► paths looked up again ─► params ─► PLACED ─┬─ this machine: read where they are
                                                  ├─ SSH: shared folder, or rsync
                                                  ├─ AWS, Azure: uploaded
                                                  └─ cloud data: signed links
results ─► copied home ─► Run page, results zip
```

No data is uploaded through the browser. Files are read from the machine's data folders or a
configured bucket; a sample sheet is the only file a person uploads.

## What is wrong

| # | Finding | Severity | Seen |
|---|---|---|---|
| D1 | **Samples read each other's files on AWS, Azure and SSH.** An uploaded file is stored under its name alone, so two samples with `reads_R1.fastq.gz` in different folders share one place and the last one wins. No error | wrong result | real staging code, in-memory store |
| D2 | **Labels move to another sample.** Labels and left-out samples are kept by name, and a repeated name is numbered by folder order. Untick the first folder and *control* lands on the treated sample | wrong result | app routes |
| D3 | **A file that changed after it was measured is sent anyway**, with facts that describe the old one. Only its existence is checked | wrong result | app routes |
| D4 | **A stated fact hides samples that differ.** Say 150 bp when the samples measure 101 and 50, and every sample is treated as 150 with no warning. The check only works when all samples agree | wrong result | merge code |
| D5 | **A linked file is named after its target.** A folder of links called `patientA_R1.fq.gz` becomes sample `L7_0001` | misleading | app routes |
| D6 | **Results that fail to copy home from a cluster are reported as a success** | misleading | real session code, stand-in SSH |
| D7 | **A run does not record which data it used.** It keeps paths, rewritten for where it ran; no size, date or checksum. Nobody can show later what was analysed | misleading | yeast run |
| D8 | **A failed upload leaves the run *queued***, with the reason only in a log. Restarting the service starts the run again, unasked | misleading | launch code |
| D9 | On a cluster, a saved pipeline that reads a folder looks for renamed files, but they are copied under their old names, so it finds none | fails | real staging code |
| D10 | One failed scan empties the list of samples | misleading | app routes |
| D11 | Uploads happen one at a time while the run's database row is locked; the job's time limit is five minutes | fragile | read |
| D12 | Which samplesheet cells are files is decided in two ways: by column for a download, by a leading `/` for a run | fragile | read |

Checked and sound: order of ticked folders, links that lead outside the data folders, names of files
behind signed links, keys never written to a run's folder.

**None of this has met a real cloud account or cluster** (#645). D1 and D9 are in the code that
would run there. Cloud data read through links is not affected by D1; local runs are not either.

## Why

- **Data has no identity.** A sample is its display name, a file is its path. Both change or repeat.
- **Every step looks again.** The scan, the run and the page each read today's folders, so each can
  see something different.
- **Every destination places files its own way**, and the download has a fourth way. The download
  handles repeated names; the runners do not.
- **Nothing is checked on arrival**, in either direction.

## The rule

> **Data is described once, with an identity for every file and sample. Every step is handed that
> description, and every copy is checked against it.**

```
folders ─► DATASET (immutable, named by its digest)
              ├─► facts ─► the pipeline's build
              ├─► labels and left-out samples, by sample identity
              └─► run ─► PLACEMENT ─► local │ SSH │ AWS │ Azure │ download
                            └─► manifest kept with the run ─► Run page, report
```

## Design

**`DataFile`** keeps the name it was found under, where it really is, and a **stamp**: size and
change time here, size and ETag in a bucket. The stamp is already computed for rescans and thrown
away. A full checksum is made whenever a file is copied, since its bytes are read then anyway.

**`Sample`** has an identity made from its files. Its name is a label on it. Labels, fixes and
left-out marks hold the identity, so they follow the files whatever the folders or names do.

**`Dataset`** is the immutable set of samples and references with their facts, named by a digest.
The scan makes a new one; a failed scan leaves the last one in place and says it is older. The
pipeline's build records which dataset its facts came from.

**Stated and measured facts are compared per sample.** A stated value stands, as now, and every
sample that measures otherwise is listed beside it as an open question.

**`Placement`** is one plan, made once from a dataset: each file, its sample, its parameter or
column, and a place no other file has (`inputs/<sample>/<n>_<name>`). Planning refuses two files in
one place. Each destination is a class that only knows how to deliver a planned file: read in place,
link, rsync, upload, sign a link, or add to a zip. The download is one of them. A new destination is
one class.

**Nothing starts until the data is the data.** Before launch each stamp is compared with the file.
One that changed stops the run, names the file, and offers to read the data again. After a copy, the
size and checksum are compared.

**A run keeps its manifest**: every file's name, size, stamp and checksum where known, its sample,
and where it was placed. It lives in the run's folder with the other data, never in a table. The Run
page and the run's report read the run's samples from it.

**Results come home the same way.** The head lists what it published with sizes; the copy is compared
with that list. If it is incomplete the run says *finished, results incomplete* and offers to fetch
them again.

## What makes it impossible to repeat

1. **One contract test for every destination**, present and future: samples sharing file names, odd
   characters, links, one file used twice. Each delivered cell must hold its own sample's bytes.
2. **A guard** fails if anything but `Placement` chooses where a file goes, or if a label is stored
   by name.
3. **The launch check** is part of every run, not a test: no run starts on data that changed.
4. **Every failure before launch ends the run** with a reason a person can read.

## Alternatives

| | For | Against |
|---|---|---|
| **Dataset and placement (proposed)** | one description and one plan for every destination; runs can be traced to their data | changes how samples are stored |
| Repair each finding where it is | quick | leaves names as identity and four ways to place files, which is why they differ |
| Checksum every file when it is scanned | strongest identity | reads whole sequencing files before anything can start |

## Order of work

1. **Stop the harm**, in 0.0.5: places no two files share (D1, D9), the launch check with stamps
   (D3), failed results and uploads reported (D6, D8), per-sample disagreement shown (D4). The
   contract test comes first, failing.
2. **Identity**: samples and labels by identity, names as found (D2, D5), the last good dataset kept
   (D10). Existing labels move to the sample that holds the name today.
3. **One placement** for every runner and the download (D11, D12).
4. **The manifest**, on the Run page and in the report (D7).
5. **Prove it** on one real cluster or account, which #645 already asks for.

## Not audited

Whether each measurer's answer is right, standard reference downloads, and data kept or deleted by
the retention settings.
