"""Rules proposed from people's answers (#462): the evidence, the engine's judge, the replay.

When people keep giving the same tier-4 answer on the same facts, that answer is a rule nobody
wrote down. A model drafts the row (`mendel_api.services.rules_ai`); these functions hold it to
the evidence. They are pure, and their input is a list of :class:`Case` records, so they do not
know whether the cases came from this installation's kept pipelines or, later, from a server
gathering them from many.

A case holds what was decided, the study's facts, the answer and who gave it, and a reference to
the pipeline and decision. Never a sample name, key, reference or file name.
"""

from collections import defaultdict

from comeni_core.artifact.digest import digest_of_bytes
from comeni_core.artifact.pipeline import Pipeline
from comeni_core.declared.registry import Registry
from comeni_core.logic.condition import When
from comeni_core.plan.decision import DecisionKind
from comeni_core.spell.marks import ParamValue
from pydantic import BaseModel, ConfigDict

from mendel_resolver.rules.format import Decision, DecisionRow, DecisionTarget, Effect

MIN_CASES = 3
"""How many people's answers to one question it takes before the model is asked for a rule.

The first knob for how much the AI does: lower, and it proposes from thinner evidence."""


class Case(BaseModel):
    """One past decision: what it decided, on which facts, the answer and who gave it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    target: DecisionTarget
    facts: dict[str, ParamValue]
    """The study-wide facts the pipeline was built on. A per-sample list is left out."""
    answer: ParamValue
    reason: str = ""
    """What the person typed with their answer, where they typed anything."""
    pipeline: str
    decision: str
    """The decision's key in that pipeline's `decisions`."""
    by_person: bool
    tier: int
    reviewed: bool = False
    """The builder agent answered and a person reviewed that answer as it stands (#463)."""

    @property
    def target_key(self) -> str:
        return self.target.key()

    @property
    def evidence(self) -> bool:
        """A person's answer to a question the rules could not settle, or the AI's answer a
        person reviewed and kept. A model's unreviewed answer, or a rule's, is a case the replay
        compares against, never evidence."""
        return (self.by_person or self.reviewed) and self.tier == 4


def _single_role(contracts: list[str], registry: Registry) -> str | None:
    """The one role every contract fills, or None when they share none or several."""
    try:
        shared = set.intersection(*(set(registry.get(c).roles) for c in contracts))
    except (KeyError, ValueError):
        return None
    return next(iter(shared)) if len(shared) == 1 else None


def _target(record, pipeline: Pipeline, registry: Registry) -> DecisionTarget | None:
    if record.kind == DecisionKind.PRODUCER:
        role = _single_role(list(record.candidates), registry)
        return DecisionTarget(effect=Effect.IMPLEMENTATION, of=role) if role else None
    node, _, param = record.key.partition(".")
    step = next((s for s in pipeline.steps if s.id == node), None)
    if step is None or not param:
        return None
    contract = step.module.contract_id
    role = _single_role([contract], registry)
    if role is None:
        return None
    return DecisionTarget(effect=Effect.PARAM, of=role, name=param,
                          when_implementation=[contract])


def _answer(record) -> ParamValue:
    if getattr(record, "human_override", None) is not None:
        return record.human_override
    if getattr(record, "model_override", None) is not None:
        return record.model_override
    return record.chosen


def _reviewed(record, pipeline: Pipeline) -> bool:
    """Whether the AI gave this answer and a person reviewed the step it lands on: a setting's
    step by its key, a tool choice's by the step running the chosen tool."""
    if getattr(record, "model_override", None) is None:
        return False
    seen = {c.node for c in pipeline.ai_choices if c.reviewed}
    if record.kind == DecisionKind.PRODUCER:
        return any(s.id in seen for s in pipeline.steps if s.module.contract_id == _answer(record))
    return record.key.partition(".")[0] in seen


def cases_of(pipeline: Pipeline, registry: Registry, pipeline_id: str) -> list[Case]:
    """Every tool choice and setting this pipeline decided among two or more candidates, as
    cases, sorted by target, pipeline and decision. Model answers and rule answers are kept:
    the replay compares against them."""
    facts = {m.measurement: m.value for m in sorted(pipeline.facts.measurements,
                                                    key=lambda m: m.measurement)
             if not isinstance(m.value, list)}
    found = []
    for record in pipeline.decisions:
        if record.kind not in (DecisionKind.PRODUCER, DecisionKind.PARAM):
            continue
        if len(record.candidates) < 2:
            continue
        target = _target(record, pipeline, registry)
        if target is None:
            continue
        found.append(Case(
            target=target, facts=facts, answer=_answer(record),
            reason=getattr(record, "override_reason", "") or "", pipeline=pipeline_id,
            decision=record.key, by_person=getattr(record, "human_override", None) is not None,
            tier=int(record.tier), reviewed=_reviewed(record, pipeline)))
    return sorted(found, key=lambda c: (c.target_key, c.pipeline, c.decision))


def evidence(cases: list[Case]) -> dict[str, list[Case]]:
    """People's answers grouped by what they decide, for each target with at least
    :data:`MIN_CASES` of them; sorted by target key."""
    grouped: dict[str, list[Case]] = defaultdict(list)
    for case in cases:
        if case.evidence:
            grouped[case.target_key].append(case)
    return {key: sorted(found, key=lambda c: (c.pipeline, c.decision))
            for key, found in sorted(grouped.items()) if len(found) >= MIN_CASES}


def evidence_digest(cases: list[Case]) -> str:
    """The digest of these cases, independent of their order: a proposal is asked for again only
    when it moves."""
    return digest_of_bytes("\n".join(sorted(case.model_dump_json() for case in cases)).encode())


# ---------------- the engine's judge ----------------

LEARNED = "learned from people's answers"


class _Fact(BaseModel):
    """A recorded fact as a rule reads it: only its value matters here."""

    model_config = ConfigDict(frozen=True)

    value: ParamValue


def _premises(case: Case) -> dict[str, _Fact]:
    return {name: _Fact(value=value) for name, value in case.facts.items()}


def cite_for(cases: list[Case]) -> str:
    """The citation a learned row carries, set by the engine and never by the model."""
    pipelines = ", ".join(sorted({case.pipeline for case in cases}))
    decisions = ", ".join(sorted({case.decision for case in cases}))
    return f"kept pipelines {pipelines}, decision {decisions}"


def _narrowed(row: DecisionRow, existing: Decision, cases: list[Case],
              carried: set[str] | None) -> DecisionRow:
    """The row, saying `absent` for each fact the existing rows test that none of the answers it
    reaches had. That is why the question was asked, and the loader reads a row after them that
    does not say so as one that never fires (MD0323). Only a fact a case can carry (`carried`,
    when given): a derived fact is never in a case, and is present when the build runs."""
    try:
        reached = [case for case in cases
                   if case.evidence and row.when.matches(_premises(case))]
    except (ValueError, TypeError):
        return row  # the judge names it
    tested = {fact for old in existing.rows for fact in old.when} - set(row.when)
    if carried is not None:
        tested &= carried
    tested = sorted(tested)
    missing = [fact for fact in tested if reached and not any(fact in c.facts for c in reached)]
    if not missing:
        return row
    return row.model_copy(update={"when": row.when.extended(dict.fromkeys(missing, "absent"))})


def table_with(target: DecisionTarget, existing: Decision | None, rows: list[DecisionRow],
               cite: str, *, cases: list[Case] | None = None,
               carried: set[str] | None = None) -> Decision:
    """The table a proposal would put in force: the existing rows first, then the new ones.

    Appended, because the question was asked only where every existing row missed (`hit:
    first`), so the new rows only ever fire there. Given the cases, each new row is narrowed to
    the facts those rows found missing."""
    cited = [row.model_copy(update={"cite": cite}) for row in rows]
    if existing is None:
        return Decision(decides=target, rows=cited, because=LEARNED)
    cited = [_narrowed(row, existing, cases or [], carried) for row in cited]
    return existing.model_copy(update={"rows": [*existing.rows, *cited]})


def same(a: ParamValue, b: ParamValue) -> bool:
    """Equal and of one kind: `True == 1` in Python, but a person's yes is not a rule's 1."""
    return a == b and isinstance(a, bool) == isinstance(b, bool)


def _first(table: Decision, case: Case) -> tuple[int, ParamValue] | None:
    """The index of the first row of `table` that fires on this case's facts, and its value."""
    premises = _premises(case)
    for index, row in enumerate(table.rows):
        gives, value = row.value(premises)
        if gives and When.parse(row.when).matches(premises):
            return index, value
    return None


def judge(table: Decision, new: list[DecisionRow], cases: list[Case]) -> list[str]:
    """What is wrong with putting `table` in force, given the answers its `new` rows were drafted
    from. Empty when it is sound.

    - **Contradiction:** a person's answer the table would overturn: any tier-4 answer, and a
      person's override of a settled answer where a new row fires. An existing row that
      overturns a tier-4 answer is named as already in force, since the proposal cannot fix it.
    - **Unsupported:** a new row no answer reaches; the model may not invent support.
    - **Shadowed:** a new row an earlier row always beats.
    """
    answers = [case for case in cases if case.evidence]
    if table.hit == "unique":
        return ["the table decides by `hit: unique`, and a learned row is only appended to a "
                "`hit: first` table"]
    targets = table.targets()
    foreign = [f"{case.pipeline} {case.decision}: answered for "
               f"{', '.join(case.target.when_implementation)}, which this table does not decide"
               for case in answers if case.target not in targets]
    if foreign:
        return foreign
    start = len(table.rows) - len(new)
    for n, row in enumerate(table.rows[start:], start=1):
        for case in answers:
            try:
                row.value(_premises(case))
                When.parse(row.when).matches(_premises(case))
            except (ValueError, TypeError) as exc:
                return [f"row {n} cannot be evaluated: {exc}"]
    problems = []
    fired: dict[int, list[Case]] = {}
    overrides = [case for case in cases
                 if case.by_person and not case.evidence and case.target in targets]
    for case in [*answers, *overrides]:
        try:
            first = _first(table, case)
        except (ValueError, TypeError) as exc:
            return [str(exc)]
        if first is None:
            continue
        index, value = first
        if case.evidence:
            fired.setdefault(index, []).append(case)
        elif index < start:
            continue  # the person overrode a row already in force; not this proposal's doing
        if same(value, case.answer):
            continue
        chose = f"{case.pipeline} {case.decision}: a person chose {case.answer}; "
        problems.append(chose + (f"row {index + 1}, already in force, would choose {value}: "
                                 "change that row before a rule is learned" if index < start
                                 else f"the table would choose {value}"))
    for n, row in enumerate(table.rows[start:], start=1):
        reached = [case for case in answers if When.parse(row.when).matches(_premises(case))]
        if not reached:
            problems.append(f"row {n} matches none of the answers it was drafted from")
        elif not fired.get(start + n - 1):
            problems.append(f"row {n} never fires: an earlier row settles every case it matches")
    return problems


# ---------------- the replay ----------------


class Replayed(BaseModel):
    """One past decision the proposed rows would have settled, and whether the same way."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    pipeline: str
    decision: str
    recorded: ParamValue
    would: ParamValue
    agrees: bool
    by_person: bool


def replay(table: Decision, new: list[DecisionRow], cases: list[Case]) -> list[Replayed]:
    """Evaluate the proposed table against every recorded case of its target, of any tier or
    author, and list those a new row would settle: answers it would change first.

    Evaluated against the recorded facts, never rebuilt: no build or artifact is touched. For a
    model's or a rule's answer a change is information, not a refusal."""
    start = len(table.rows) - len(new)
    found = []
    for case in cases:
        try:
            first = _first(table, case)
        except (ValueError, TypeError):
            continue  # a row that cannot be evaluated settles nothing; the judge names it
        if first is None or first[0] < start:
            continue
        found.append(Replayed(pipeline=case.pipeline, decision=case.decision,
                              recorded=case.answer, would=first[1],
                              agrees=same(first[1], case.answer), by_person=case.by_person))
    return sorted(found, key=lambda r: (r.agrees, r.pipeline, r.decision))
