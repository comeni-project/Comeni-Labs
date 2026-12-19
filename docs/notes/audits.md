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

## The series

| # | Part | State | Where |
|---|---|---|---|
| 1 | The pipeline: decisions → engine → file → run, and its drawings | audited; design approved 2026-12-19; not fixed | [design](../superpowers/specs/2026-12-19-one-pipeline-design.md) |
| 2 | Data: files on the machine, uploads and cloud → local, SSH, AWS, Azure | in progress | below |
| 3 | The forge: draft → registry | proposed | |
| 4 | Runs: events → state → pages, report, telemetry | proposed | |
| 5 | What the agent is told, against what is true | proposed | |
| 6 | Settings: where each value comes from, and who reads it | proposed | |
| 7 | Registry layers, releases and signatures: what is in force where | proposed | |

## 1. The pipeline

| Finding | Severity | Evidence | Fixed |
|---|---|---|---|
| A value the person sets is not saved or run | wrong result | app routes | no |
| A tool chosen per sample runs on every sample | wrong result | yeast run | no |
| Open facts (strandedness) are never asked or recorded | wrong result | yeast run | no |
| Alternatives, premises and layers are missing from the file | misleading | comparison, 13 goals | no |
| *Changed since saved* misses a changed value | wrong result | app routes | no |
| Reopening a file reports no difference when values are gone | misleading | app routes | no |
| The Run page draws today's pipeline, samples and references | misleading | code | no |
| Pictures leave out branches that join again | misleading | yeast canvas | no |

## 2. Data

In progress.
