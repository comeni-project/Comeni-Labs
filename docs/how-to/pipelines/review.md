# Reviewing decisions

Comeni's core promise is that choices are labeled. A pipeline is defensible when you can tell
which parts were forced, which parts followed convention, which parts followed data-backed
rules, and which parts needed a human.

```mermaid
flowchart TD
  T1[Tier 1: forced by shape] --> T2[Tier 2: registry convention]
  T2 --> T3[Tier 3: data-backed rule]
  T3 --> T4[Tier 4: human review required]
```

## Share the pipeline as a report

**Download → Open the report**, beside the pipeline file, opens one page, written for a reader who
is not in informatics:

- **Heads-ups**: what to check first, such as choices the AI made that nobody has checked,
  choices still undecided, and facts that were guessed rather than measured. When there is
  nothing to check, it says so.
- **What you gave us**: your data, as the facts you stated or Comeni measured. No sample names.
- **What we did**: a diagram of the steps, and what each tool does.
- **Our choices**: every choice, grouped by who made it (the AI, nobody yet, you, your data, a
  rule while the pipeline runs, standard practice, your inputs), each with its reason. An AI
  choice shows the rule's value it replaced.
- **Tools and versions**, a **methods** paragraph you can copy, numbered **references** for the
  tools used, and **how to run it again**, with the saved `pipeline.yml` attached to the page.

Print the page to save it as a PDF. The same page is `report.html` in a
[download](build.md#download-the-pipeline), and a
run's page offers a **Report** too, which adds how each step went. Add `?format=md` to the
report's address for Markdown.

A setting under *Decided in the run* has no value yet: a rule sets it while the pipeline runs,
from a fact the run measures, such as STAR's index size from the genome's length. Its reason
names the rule and what it reads.

The report describes the tools as the registry did when the pipeline was built: that record is
the `about` block of [`pipeline.yml`](../../reference/pipelines/pipeline-schema.md#about).

## What to do with each label

| Label | Meaning | What you do |
|---|---|---|
| Structural | there was no real choice to make | usually ignore |
| Convention | the loaded registry has a documented default | glance if your lab differs |
| Data-profiled | a declared rule matched a data fact | check the premise and citation |
| Ambiguous | Comeni could not defend a choice | answer before relying on the pipeline |

The interface uses this same idea in quieter language: green is ordinary, yellow is advisory,
and red means the pipeline still needs a person.

![Selected STAR step in the alpha builder](../../assets/screenshots/step-card.jpg)

## RNA-seq example

The shared [RNA-seq example](../../tutorials/rnaseq-example.md) gives a useful mix of decisions:

| Item | Tier | Why | User action |
|---|---|---|---|
| Trim Galore | structural when it is the sole compatible producer | the loaded contracts force the choice | scan |
| STAR genomeGenerate | structural when it is the sole compatible producer | STAR align requires its index | scan |
| STAR align | data-profiled | `read_length: 150` matches the STAR rule | check read length |
| samtools sort | structural when it is the sole compatible producer | counting requires coordinate-sorted BAM | scan |
| featureCounts | structural when it is the sole compatible producer | it produces the requested gene-level counts | scan |
| `seq_platform` | ambiguous | no rule knows the sequencing platform | answer |

This is the difference between a useful assistant and an unreviewable answer. The same pipeline
can contain defaults, evidence-backed choices, and open questions.

## Review the premise, not just the answer

A data-backed rule is only as good as the measurement it read. If a value was asserted by a
person, check that assertion. If it was measured by a profiling step, check whether that
profiling step fits the data and lab protocol.

For example, STAR is a reasonable result only if the read-length fact is true for the data being
run. If a later profiling step measures a different read length, the aligner decision should be
revisited rather than treated as a permanent preference.

## Answering a red decision

When the app asks for a value, answer the narrow question it is asking. Do not use the answer as
a place to smuggle a broader pipeline change.

| Red decision asks | Good answer | Better long-term fix |
|---|---|---|
| Which sequencing platform? | choose the actual platform for this run | add a lab rule if the platform is always known from context |
| Which implementation? | choose the tool and record why | add a cited rule if the choice depends on data |
| Which new state/type/role? | propose or select the correct vocabulary term | maintain the registry vocabulary |

## When to change the registry

If you keep answering the same question the same way, that answer probably belongs in a rule.
If the tool you need is absent, it probably belongs as a contract. The builder should not become
a pile of private one-off edits when the lab has a repeatable convention.

For the exact tier semantics, see [The four tiers](../../explanation/decision-tiers.md).

For how tool choices reach those tiers, read [How tools get chosen](../../explanation/tool-selection.md).
