# Case-study readiness: design

**Status:** proposed, 2026-12-29, not approved. Nothing is built.
**Why:** the case-study protocol (comeni-thesis, `docs/evaluation/case-study-protocol.md` on
branch `docs/case-study-protocol`) compares conditions A, B and C. Only C exists. This design
covers the four pieces of Comeni Labs the protocol's "Before the pilot" table lists.

## 1. B abstains instead of picking

**Today** (checked 2026-12-29 on `fa3d56a2`): `mendel build <starter>` with no model resolves
through `FlagOnlyResolver` (`packages/mendel-resolver/src/mendel_resolver/ports.py:22`). It takes
`candidates[0]`, records it as tier 4 with confidence 0 and `resolved_by: flag-only`, and the
pipeline is emitted. Building `examples/rnaseq.yml` gives `star_align.seq_platform`, "selected the
first of 1 candidates without judgement".

The decision-status table already reads this as not resolved, so decision grading is right. The
problem is execution: B's executed runs would measure an arbitrary pick, and the protocol says an
unsettled choice "stays open and is reported, never guessed".

**Proposal.** `mendel build --abstain`: an `AbstainingResolver` beside `FlagOnlyResolver`, behind
the same `AmbiguityResolver` port. It records the decision open (`chosen: null`) with its
candidates, and the build writes `pipeline.yml` but emits no Nextflow when any decision whose
`review_level` is `required` is open. It exits with a distinct code and lists the open decisions.
B's "did not emit" is then a result: the mechanical layer could not finish alone.

**Alternatives.** (a) Keep picking and grade execution as "B with first-candidate fallback":
cheaper, but the executed metrics measure registry order, not the method. (b) Pick the registry's
priority instead of the first: still a guess. (c) The proposal.

**Open for the operator.** Whether a tier-4 decision with **one** candidate (the example above,
whose only candidate is "leave it to the tool") counts as open. Proposal: yes when the decision is
an unknown fact the tool reads, no when the single candidate is the tool's own default; the
distinction exists already (`FactDecision` vs. a parameter with `fallback_is: tool`).

## 2. Starters with measured facts

**Today.** Starters state facts as `source: said` (`examples/rnaseq.yml`). In C, the same facts are
measured from the person's files by the inspectors. B would otherwise get facts nobody measured,
and possibly better ones than C sees.

**Proposal.** The study's freeze script (comeni-thesis) runs the same measurements the app runs,
through the existing runner (`comeni_inspect/measure_cli.py`, the script a pipeline's own measure
step uses), on the case's files, and writes them into the starter as `source: measured`
(`ValueSource.MEASURED` exists in `comeni_core/review/answer.py`). The open question for the
build is only whether a starter may carry `measured` entries without the measuring step's
provenance; if not, the starter schema gains the measurement's tool and version, which the
inspector's report already holds. No new measuring code.

## 3. Condition A: the model decides, the resolver does not

**What it must be.** The same agent, model, tools, budget and compiler as C. The registry stays
readable (`read_rules`, `find_tools`, `read_facts`, `what_is_needed`), but the resolver's rules
neither decide nor filter: every choice is one the model made with `choose_tool` or `set_value`.

**Proposal.** One new setting on resolution, its **authority**, with two kinds behind one
interface: `RulesDecide` (today's behaviour) and `ModelDecides` (rules are evidence only: a
decision the model did not pin stays open, exactly as in § 1, and is reported as the model's
omission). The builder agent gets a second description, `model-led`, in `mendel-agent` with the
same toolset and a prompt that says it must make every choice; the study selects it per run. No
fork of the agent and no switch on a name.

**What it needs checked first.** Whether "rules apply" is one place in the resolver (the rule
ladder in `router.py` and the parameter rules in `resolve.py`) or several; the size of this piece
depends on it.

**The prompt.** A's prompt is prepared with the same care as C's and frozen with it (the
protocol's fair-comparison rule).

## 4. Measurers for the biological sabotages

These go into the registry (its own repository and release), built and frozen before the first
case that uses them, and tuned on data separate from the sabotage data.

| Sabotage | Measurer | What it compares | Open question |
|---|---|---|---|
| Y1 sample swap | sex from coverage: reads on chrY vs. chrX (or *XIST*/chrY genes for RNA) | measured sex vs. the declared sex per sample | needs an aligned file, so it is a measure after alignment, not on raw reads; genotype concordance is stronger but needs a variant caller |
| Y2 contamination | share of reads that map to the declared reference, or a k-mer composition screen | mapped share vs. an expected floor | the floor differs by assay; where it comes from (a rule, the answer sheet) |
| Y5 mislabelled condition | sample-to-sample correlation on the counts: does each sample sit with its declared group? | clustering vs. labels | it measures an intermediate result, so it runs mid-pipeline, like a gate; how a mid-pipeline fact reaches a decision today needs checking |

## Order and cost

1 and 2 are small and unblock B for the pilot. 3 is medium and unblocks A. 4 is a registry
release and is needed only by the first case that schedules Y1, Y2 or Y5. Each gets its own plan
once this design is approved.
