# The wide audit

Audit 4 in [the audit series](../../notes/audits.md). Audits 1 to 3 followed one route: an
analysis described, built, run and brought home. This one covers the whole codebase, for seven kinds
of problem, each in each part of the code. The operator asked for it on 2026-12-21: two agents per
topic per part, for findings that do not lean on one reader, then a CLAUDE.md change so these
faults stop being written.

**State:** running 2026-12-21, rescoped twice. The first launch (70 agents, seven topics) was
stopped for its token use; a narrowed one leaned on the science and was stopped too. The operator's
ruling: **this audit is about how the code is built (abstraction)**; the science is checked with the
testing work. The seven-topic grid below is kept as background, not run.

## What runs

Five parts, two independent agents each, 10 agents, four at a time, each stopping at about 50
steps (about 200k tokens). Every agent looks for the same five things in its part:

| # | Looks for | The CLAUDE.md rule it tests |
|---|---|---|
| A1 | One source of truth: a value, rule, state or shape written by hand in two places | one owner per thing |
| A2 | Branching on a kind, where one class per kind behind an interface, listed in one registry, belongs | abstract by default |
| A3 | Two ways to do one thing: an old path beside its replacement, duplicate helpers | extend an existing abstraction before adding another |
| A4 | Doing another's job: a class with two responsibilities, a package doing another package's work, a pure package reaching out | one responsibility; boundaries to preserve |
| A5 | Going around the owner: re-deriving from raw dicts or JSON instead of the typed object | one owner per thing |

The parts are P1 to P5 below. Reports go to `.superpowers/audit-4/<part>-<n>.md`.

## What is audited

### The seven topics

| # | Topic | The question | Worst case |
|---|---|---|---|
| T1 | Wrong science | Does each tool definition, rule and measurement make the tool compute what a researcher expects? Check flags against the tool's manual and version, and paired/single-end, strandedness, quality cut-offs, reference versions and defaults. | wrong result |
| T2 | One thing, many places | Is each word, state, default, version, pin, shape or label defined once, with every other place derived from it or checked against it? | wrong result |
| T3 | Two ways to do one thing | Does an old path still run beside its replacement, or do two pieces of code do the same job differently? | wrong result |
| T4 | Untrue on screen or in a record | Can the screen, a report, a log or a saved file say something false: a count, a state, a success, a missing error? | misleading |
| T5 | Tests that do not test | Does each test or guard fail when the fault it names comes back? Does it exercise the path its name claims? | fragile |
| T6 | Security boundaries | Who can reach what: logins, signed links, the worker's Docker access, paths outside the data roots, data reaching a model. | wrong result |
| T7 | Speed | What takes much longer than it needs to, for a person waiting? | fragile |

### The five parts

T2 to T7 split the code by what it does:

| # | Part | What is in it |
|---|---|---|
| P1 | Building | `comeni-core`, `mendel-resolver`, `mendel-compiler`, `mendel-authoring`, `comeni-flow` |
| P2 | Agents and the build service | `mendel-agent`, `mendel-api`, `comeni-ai`, `mendel-forge`, `comeni-vendor`, `comeni-inspect` |
| P3 | Running | `wiener-core`, `wiener-api`, run folders, moving files to and from where they run |
| P4 | What people see | `frontend/`, `dag-core`, `comeni-report`, the generated clients |
| P5 | Setup and release | Docker, Compose, `Makefile`, CI, versions, `diagnostics.yml`, `tools/`, docs against code |

T1 is about the registry, so it splits the registry's own content instead:

| # | Part | What is in it |
|---|---|---|
| S1 | Reads in | `cat/fastq`, `fastqc`, `trimgalore`, `multiqc` |
| S2 | Aligning | `star/align`, `star/genomegenerate`, `hisat2/align`, `hisat2/build`, `rules/` |
| S3 | Counting and alignments | `subread/featurecounts`, `samtools/sort`, `samtools/index`, `samtools/faidx` |
| S4 | Assembly and references | `quast`, standard references, `vocabulary/` (types, states, formats) |
| S5 | Measuring the data | `measurers/`, `inspectors/`, and the code in `comeni-inspect` that runs them |

Each T1 agent reads the Comeni code its part passes through (for example, how a contract's
settings reach `nextflow.config`) as well as the registry files.

**Audits proposed earlier, and where they now are:** the forge, draft to registry (T2, T3 and T4
in P2); runs, events to state to pages, report and telemetry (T2 and T4 in P3 and P4); what the
agent is told against what is true (T4 in P2); settings, where each value comes from and who reads
it (T2 in every part); registry layers, releases and signatures (T2 and T6 in P1 and P5).

**Size:** 35 cells, two agents each, 70 agents, at most four at a time (18 rounds). T1 runs first,
because the case studies come next and it is the only topic that silently gives a wrong answer.
Then T2, T3, T4, T5, T6, T7.

## How the agents work

- **Independent.** The two agents on one cell get the same brief and see neither each other's
  report, nor audits 1 to 3, nor this audit's earlier findings. A finding both make is stronger
  evidence. They are not told which one is "a" and which is "b".
- **Read, do not change.** No edits to the repository, no commits, no database tests (fixtures
  truncate tables), no Docker, no live models. They may run commands that write only to their own
  scratch folder, such as `uv run mendel build examples/rnaseq.yml --out <scratch>`. T1 agents
  may read tool manuals and source on the web; others stay offline.
- **One report each,** at `.superpowers/audit-4/<topic>-<part>-<n>.md` (git-ignored: unverified
  findings are not published). Each finding gives:
  - a one-line title and the topic;
  - severity: **wrong result**, **misleading** or **fragile**, as in audits 1 to 3;
  - where: `file:line` for every place involved;
  - evidence: what the agent read or ran, and its output;
  - how to reproduce it, as a command, a route call or a run;
  - what the agent did not check;
  - its own confidence: high, medium or low.
- A report with no findings says what was checked, so an empty report is evidence too.

## What happens to the findings

1. **Merge** the two reports of each cell: found twice, found once, and where they disagree.
2. **Reproduce** every finding with a test, a route call or a real run. Reading the code is not
   evidence (rule 2 of [how an audit is done](../../notes/audits.md#how-an-audit-is-done)). A
   finding that cannot be reproduced is recorded as read only, or dropped with the reason.
3. **Record** what survives in `docs/notes/audits.md` under audit 4, by topic, with what was not
   checked.
4. **Come back to the operator** with the findings ranked, before any fix is designed.
5. **Design the fixes,** each with a guard that makes the fault impossible, for the operator to
   approve. Science fixes land in the registry repository.
6. **Change CLAUDE.md** so these faults stop being written: one rule per kind of fault that was
   found more than once, with the guard that enforces it where there can be one. CLAUDE.md has a
   300-line budget, so rules replace weaker ones rather than piling up.

## The brief

Every agent gets this, with the topic, its question and its part filled in:

> You are auditing Comeni (repository at `/home/rafael/Documents/GitHub/Comeni-Labs`, registry at
> its `registry/` folder) for one kind of problem in one part of the code. **Topic:** {T}.
> **Question:** {question}. **Part:** {part and its folders}.
>
> Trace the part: where its information is made, copied, changed in form and read. Look for the
> problem in the question and nothing else. You may follow code outside the part when the
> problem crosses into it, and say so.
>
> Do not edit the repository, commit, run database tests, run Docker or call a model. Commands
> that write only to `{scratch}` are fine. {web: T1 only}
>
> Write your report to `{report path}`. For each finding: title, severity (wrong result,
> misleading, fragile), every `file:line`, evidence, how to reproduce it, what you did not check,
> your confidence. If you find nothing, say what you checked. Prefer five findings you are sure
> of to twenty you are not, and say when one is only a guess.

## Not covered

- Other agents' worktrees and branches, and Comeni-Code.
- The released versions' behaviour, except where a finding says a past result was wrong; those
  go in the changelog's "runs to repeat".
- A penetration test. T6 reads the boundaries; it does not attack a running service.
