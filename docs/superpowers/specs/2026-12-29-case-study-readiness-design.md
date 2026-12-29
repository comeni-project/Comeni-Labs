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

**Proposal (revised 2026-12-29 after three reviews).** Gate on the record, for every condition,
with the definition of "open" the app already has. `comeni_core.artifact.questions.open_questions`
is the one list of what a pipeline still needs a person for; it already treats a fact given by each
sample's row and a per-sample `!stop` fallback as settled, and an empty setting on a route Nextflow
cannot omit as open. It gains one case: a rule tie is open on any route. A read-only verb,
`mendel questions <pipeline.yml>`, prints that list and exits 3 when it is not empty. The study runs
it on the saved `pipeline.yml` of **every** condition (A, B, C) and executes only pipelines with
nothing open. Building is unchanged: a leftover choice still gets a placeholder so the record is
complete, and graders read it as unresolved.

**Revised again after round-2 reviews (plan revision 3).** `open_questions` missed three guesses,
now marked where they arise: a rule tie on a setting, a rule targeting a setting that could not
apply because a fact is unknown (invariant 4, as the router already treats tools), and a tie in how
a step is wired. The agent's facts were recorded as the person's (`set_fact` ignored the actor); they
become the model's. The verb refuses a starter, an unstamped record, a stale one and a hand-edited
one.

**Decided (2026-12-29, delegated by the operator): the Run lock follows `open_questions`.** Run
stays locked while anything on that list is open (a tool, a setting, a wiring tie or a fact), not
only settings. Running anyway turns each of those into a guess: a placeholder tool, or an unknown
strandedness that reaches featureCounts as `-s 0` with nothing said. One owner also means the lock,
the canvas, the drafts tally and the study's gate cannot disagree. Cost: a person answers every
open question before running, which is what "Needs you" already asks. To implement: the API
serves the open-question count with the draft and the header reads it, instead of counting open
settings itself.

**Why the gate is on the record and shared.** A flag on B's build alone would treat B differently
from C, whose app build emits the first candidate wherever the model left a choice; every executed
comparison would then measure two emission rules instead of two decision makers. A gate read from
`pipeline.yml` also survives `emit`, `upgrade` and replay, which a build flag would not.

**Alternatives considered.** (a) An abstaining resolver plus a build flag (revision 1): a second
definition of "open" that disagreed with the app's on real starters, and a mark that unknown facts
never receive. (b) Keep picking and execute everything: executed metrics would measure registry
order. (c) The proposal.

**Decided (2026-12-29): a single-candidate tier-4 decision.** It counts as open when it is an
unknown fact a tool reads (`FactDecision`): nobody knows the value, so filling it would be a guess.
It does not count as open when its only candidate is leaving the setting to the tool (`null`, as in
the example above, or a parameter with `fallback_is: tool`): there is nothing to choose, and the
absence of a declared value is a coverage gap, not a guess (A and C may still set it; B cannot).
Such a decision stays flagged for review in both cases; only whether it is open differs. A rule tie
is open on any route.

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

**Where the resolver decides (checked 2026-12-29).** Two places, so the piece is medium:

- **Rules.** Every rule reaches the resolver through one `RuleTable`
  (`mendel_resolver/rules/table.py:71`), through its methods (`implementation_for`,
  `unapplied_implementation`, `presence_for`, `value_for`, `ties_for`, `decision_for`). It holds
  two halves: `decisions` (the rules that choose) and `derivations` (facts computed from facts).
  Under `ModelDecides`, `decisions` is empty and `derivations` stays: a derived fact is a fact, and
  A must see the same facts as C.
- **Registry priority (tier 2).** `_by_priority` (`router.py:875`) picks the highest-priority
  contract among several that fit. Priority is the registry's judgement, so under `ModelDecides`
  it does not pick: the choice is open unless the model pinned it.

Tier 1 stays under both: when only one tool fits structurally, there is no choice to make.
Contract defaults stay too: they are the tool's own defaults, which every condition gets.

**The gate sees as much under A as under C.** Under `ModelDecides` the rules that decide are
emptied, so the tie and inapplicable-rule marks of § 1 never arise. Instead, any setting a rule row
targets that the model did not pin is recorded open with its own **unpinned** mark (naming the
rule, and distinct from the "rule cannot apply: fact unknown" mark). The same mark goes on **every
choice left open under `ModelDecides`**: a tool choice that registry priority would have settled
(at the `_by_priority` point) and a wiring tie (at the `SourceDecision` tie), with a test in A's
plan for each, so a choice C would be gated on
cannot slip through A as the tool's default, and graders can tell A's omission (status OMITTED)
from a genuinely missing premise (status UNRESOLVED_EVIDENCE).

**The authority is recorded.** The pipeline records which authority built it (`RulesDecide` or
`ModelDecides`) in its settings, and the freeze records it per run. Replay, `upgrade`, the study's
contingency rebuilds and B's reruns honour it; a test checks that an A pipeline replays byte for
byte.

**What A is told is open.** Under `ModelDecides` a setting a rule would have filled may become
"left to the tool" and so not open, and the agent's list of open values would never mention it. A's
needs list therefore names every setting any rule row targets, without the rule's value, so A's
model knows the choice exists.

**The prompt.** A's prompt is prepared with the same care as C's and frozen with it (the
protocol's fair-comparison rule).

## 4. Measurers for the biological sabotages

These go into the registry (its own repository and release), built and frozen before the first
case that uses them, and tuned on data separate from the sabotage data.

| Sabotage | Measurer | What it compares | Open question |
|---|---|---|---|
| Y1 sample swap | sex from coverage: reads on chrY vs. chrX (or *XIST*/chrY genes for RNA) | measured sex vs. the declared sex per sample | needs an aligned file, so it is a measure after alignment, not on raw reads; genotype concordance is stronger but needs a variant caller |
| Y2 contamination | share of reads that map to the declared reference, or a k-mer composition screen | mapped share vs. an expected floor | decided: see below |
| Y5 mislabelled condition | sample-to-sample correlation on the counts: does each sample sit with its declared group? | clustering vs. labels | it measures an intermediate result, so it runs mid-pipeline, like a gate; how a mid-pipeline fact reaches a decision today needs checking |

**Decided (2026-12-29): where Y2's expected floor comes from.** From the registry, as rule rows per
assay, each citing its source (for example a consortium's published standard). Not from the answer
sheet: the answer sheet grades whether Comeni caught the contamination, so it cannot also be what
Comeni used to catch it. Where no rule covers an assay, the measurer still reports the mapped share
and the decision is tier 4, flagged: the missing floor is surfaced, not invented.

## Order and cost

1 and 2 are small and unblock B for the pilot. 3 is medium and unblocks A. 4 is a registry
release and is needed only by the first case that schedules Y1, Y2 or Y5. Each gets its own plan
once this design is approved.
