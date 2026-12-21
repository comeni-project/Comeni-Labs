# Audits

Started 2026-12-19, after the app was found to save and run a different pipeline from the one its
engine built. One question, asked of each part of Comeni:

> **Is there one source of truth, and does everything else read it?**

## How an audit is done

1. **Trace** every place the information is created, copied, changed in form or read.
2. **Measure** the loss: send varied cases through each route and compare them. Reading the code is
   not evidence.
3. **Reproduce** each finding in the app's own routes or a real run, and say which were only read.
4. **Record** it here, with what was not checked.
5. **Design** the fix with a guard that makes the fault impossible, not only repaired. The operator
   approves it before code changes.

Severity: **wrong result** (a person gets a wrong answer), **misleading** (the screen or record says
something untrue), **fragile** (right today, with nothing keeping it so).

**The plan** for what audits 1 to 3 found:
[One source of truth](../superpowers/plans/2026-12-20-one-source-of-truth.md).

## The series

| # | Part | State | Where |
|---|---|---|---|
| 1 | The pipeline: decisions → engine → file → run, and its drawings | audited; design approved 2026-12-19; fixed for 0.0.5, re-audited 2026-12-21 | [design](../superpowers/specs/2026-12-19-one-pipeline-design.md) |
| 2 | Data: files on the machine and in buckets → local, SSH, AWS, Azure → results home | audited; design approved 2026-12-20; fixed for 0.0.5, re-audited 2026-12-21 | [design](../superpowers/specs/2026-12-20-one-dataset-design.md) |
| 3 | Identity: one object and one digest for each thing on paths 1 and 2 | audited; design approved 2026-12-20; fixed for 0.0.5, re-audited 2026-12-21 | [design](../superpowers/specs/2026-12-20-one-identity-design.md) |
| 4 | The wide audit: seven kinds of problem in every part of the code; takes in the forge, runs, what the agent is told, settings, and registry releases, once proposed as audits 4 to 8 | abstraction, 10 agents; running 2026-12-21 | [plan](../superpowers/plans/2026-12-21-wide-audit.md) |

## 1. The pipeline

| Finding | Severity | Evidence | Fixed |
|---|---|---|---|
| P1 A value the person sets is not saved or run | wrong result | app routes | Task 2 |
| P2 A tool chosen per sample runs on every sample | wrong result | yeast run | Task 2 |
| P3 Open facts (strandedness) are never asked or recorded | wrong result | yeast run | recorded, Task 2; asked, Task 11 |
| P4 Alternatives, premises and layers are missing from the file | misleading | comparison, 13 goals | Task 2 |
| P5 *Changed since saved* misses a changed value | wrong result | app routes | Task 2 |
| P6 Reopening a file reports no difference when values are gone | misleading | app routes | Tasks 2 and 4 |
| P7 The Run page draws today's pipeline, samples and references | misleading | code | Task 10 |
| P8 Pictures leave out branches that join again | misleading | yeast canvas | Task 9 |

## 2. Data

Details and evidence are in the design, under the same numbers.

| Finding | Severity | Evidence | Fixed |
|---|---|---|---|
| D1 Samples read each other's files on AWS, Azure and SSH | wrong result | staging code | Task 6 |
| D2 Labels and left-out marks move to another sample | wrong result | app routes | Task 5 |
| D3 A file changed after measuring is run with the old facts | wrong result | app routes | Tasks 5, 7 |
| D4 A stated fact hides samples that measure otherwise | wrong result | merge code | Task 5 |
| D5 A linked file is named after its target | misleading | app routes | Task 5 |
| D6 Results lost on the way home read as success | misleading | session code | Task 7 |
| D7 A run does not record which data it used | misleading | yeast run | Tasks 7, 10 |
| D8 A failed upload leaves the run queued, until a restart starts it again | misleading | launch code | Task 7 |
| D9 Renamed files are not found on a cluster (older pipelines) | fails | staging code | Task 6 |
| D10 One failed scan empties the samples | misleading | app routes | Task 5 |
| D11 Uploads hold a database lock, one file at a time | fragile | read | Tasks 6, 7 |
| D12 Two rules decide which cells are files | fragile | read | Task 6 |

## 3. Identity

| Finding | Severity | Evidence | Fixed |
|---|---|---|---|
| I1 A sample's name is run as a command; a space stops the run | wrong result, unsafe | real Nextflow | Task 5 |
| I2 Opening a file misses 51 fields that change what runs | wrong result | field by field | Task 4 |
| I3 102 fields that run nothing make another pipeline | misleading | field by field | Task 4 |
| I4 Changed tool code counts as the same pipeline and is not checked | wrong result, unsafe | Wiener's routes | Task 4 |
| I5 Outputs guess their sample from the file name | misleading | read | Task 10 |
| I6 A hash of a path looks like a hash of a file | fragile | read | Task 5 |
| I7 Many classes for one thing | fragile | counted | Task 12 |

## What the audits have in common

- **Copies that are read back.** A view or a copy becomes a second source.
- **Names used as identity.** They repeat and change.
- **Each path has its own version of the same step.** One handles a case the others do not.
- **Tests check one side.** Each half works; nothing compares the two ends.
