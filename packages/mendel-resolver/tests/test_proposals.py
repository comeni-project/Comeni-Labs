"""Rule proposals from people's answers (#462): the cases, the engine's judge and the replay.

Pure: a saved pipeline and the shipped registry in, records out. No model is called here; the
model's part is `mendel_api.services.rules_ai`, and its rows are judged by these functions."""

import pathlib

import pytest
import yaml
from comeni_core.artifact.pipeline import Pipeline
from mendel_resolver import layers
from mendel_resolver.proposals import (
    MIN_CASES,
    Case,
    Replayed,
    cases_of,
    cite_for,
    evidence,
    evidence_digest,
    judge,
    replay,
    table_with,
)
from mendel_resolver.rules import Decision, DecisionRow, DecisionTarget

ROOT = pathlib.Path(__file__).parents[3]
FIXTURE = ROOT / "tests/fixtures/saved-pipeline/pipeline.yml"
STAR, HISAT2 = "nf-core/star/align@2.7.11b", "nf-core/hisat2/align@2.2.2"
SORT = "nf-core/samtools/sort@1.24"


@pytest.fixture(scope="module")
def registry():
    return layers.load(ROOT / "registry").registry


def _producer(chosen=STAR, *, person=True, candidates=(STAR, HISAT2), tier=4, key="alignment.bam"):
    record = {"key": key, "subject": key, "kind": "producer", "reason": "asked",
              "resolved_by": "flag-only", "tier": tier, "candidates": list(candidates),
              "chosen": chosen}
    if person:
        record["human_override"] = chosen
    else:
        record |= {"model_override": chosen, "model_override_by": "fake/model"}
    return record


def _setting(chosen, *, because="", key="samtools_sort.index_format"):
    return {"key": key, "subject": key.split(".")[1], "kind": "param", "reason": "asked",
            "resolved_by": "flag-only", "tier": 4, "candidates": ["bai", "csi"],
            "chosen": chosen, "human_override": chosen, "override_reason": because}


def pipeline(decisions, facts=None, ai_choices=None) -> Pipeline:
    data = yaml.safe_load(FIXTURE.read_text())
    data["decisions"] = decisions
    if ai_choices is not None:
        data["ai_choices"] = ai_choices
    if facts is not None:
        data["facts"]["measurements"] = [
            {"measurement": name, "value": value, "source": "said"}
            for name, value in facts.items()]
    return Pipeline.model_validate(data)


def test_a_persons_tool_choice_is_evidence(registry):
    (case,) = cases_of(pipeline([_producer()], {"read_length": 150}), registry, "p1")
    assert case.target == DecisionTarget(effect="implementation", of="alignment")
    assert case.target_key == "implementation:alignment"
    assert case.facts == {"read_length": 150}
    assert case.answer == STAR and case.by_person and case.tier == 4
    assert case.pipeline == "p1" and case.decision == "alignment.bam"
    assert case.evidence


def test_a_models_answer_is_a_case_but_not_evidence(registry):
    (case,) = cases_of(pipeline([_producer(person=False)]), registry, "p1")
    assert not case.by_person and not case.evidence
    assert cases_of(pipeline([_producer(candidates=(STAR,))]), registry, "p1") == [], \
        "a tool drawn with no alternative is not a choice"


def test_rules_learn_only_from_answers_a_person_gave_or_reviewed(registry):
    """#463: an AI choice a person looked at and kept counts as their answer; one nobody
    reviewed stays a case the replay compares against."""
    choice = {"node": "star_align", "what": f"chose {STAR}"}
    model = [_producer(person=False)]
    (unseen,) = cases_of(pipeline(model, ai_choices=[choice | {"reviewed": False}]), registry, "p1")
    assert not unseen.evidence
    (seen,) = cases_of(pipeline(model, ai_choices=[choice | {"reviewed": True}]), registry, "p1")
    assert seen.evidence and seen.reviewed and not seen.by_person
    setting = _setting("bai") | {"human_override": None, "model_override": "bai",
                                 "model_override_by": "fake/model"}
    reviewed = [choice | {"reviewed": True}]
    (other,) = cases_of(pipeline([setting], ai_choices=reviewed), registry, "p1")
    assert not other.evidence, "a review of one step is not a review of another"


def test_candidates_sharing_no_single_role_are_skipped(registry):
    assert cases_of(pipeline([_producer(candidates=(STAR, SORT))]), registry, "p1") == []


def test_a_setting_answer_names_its_tool(registry):
    (case,) = cases_of(pipeline([_setting("bai", because="our tools read bai")]), registry, "p1")
    assert case.target == DecisionTarget(effect="param", of="bam_sorting", name="index_format",
                                         when_implementation=[SORT])
    assert case.answer == "bai" and case.reason == "our tools read bai"


def test_per_sample_facts_are_left_out(registry):
    (case,) = cases_of(pipeline([_producer()], {"read_length": [100, 150], "paired": True}),
                       registry, "p1")
    assert case.facts == {"paired": True}


def test_evidence_needs_three_answers_and_its_digest_is_stable_under_order(registry):
    cases = [case for n in range(MIN_CASES) for case in
             cases_of(pipeline([_producer()], {"read_length": 150}), registry, f"p{n}")]
    assert MIN_CASES == 3
    assert evidence(cases[:-1]) == {}
    grouped = evidence(cases)
    assert list(grouped) == ["implementation:alignment"]
    assert len(grouped["implementation:alignment"]) == MIN_CASES
    assert evidence_digest(cases) == evidence_digest(list(reversed(cases)))
    assert evidence_digest(cases) != evidence_digest(cases[:-1])
    assert evidence_digest(cases).startswith("sha256:")
    assert all(isinstance(case, Case) for case in cases)


# ---------------- the engine's judge ----------------

ALIGNMENT = DecisionTarget(effect="implementation", of="alignment")


def _cases(answers, *, person=True, tier=4):
    """One case per (pipeline, facts, answer)."""
    return [Case(target=ALIGNMENT, facts=facts, answer=answer, pipeline=pid,
                 decision="alignment.bam", by_person=person, tier=tier)
            for pid, facts, answer in answers]


def _rows(*rows):
    return [DecisionRow(when=when, then=then, because="people chose it") for when, then in rows]


def existing_alignment():
    stack = layers.load(ROOT / "registry")
    return next(d for d in stack.rules.decisions if d.key() == "implementation:alignment")


def test_a_row_agreeing_with_every_answer_is_sound():
    cases = _cases([(f"p{n}", {"organism": "human"}, STAR) for n in range(3)])
    new = _rows(({"organism": "human"}, STAR))
    table = table_with(ALIGNMENT, None, new, cite_for(cases))
    assert judge(table, new, cases) == []
    assert table.because == "learned from people's answers"
    assert [row.cite for row in table.rows] == ["kept pipelines p0, p1, p2, decision alignment.bam"]


def test_a_row_overturning_a_person_is_refused_and_names_the_case():
    cases = _cases([("p0", {}, STAR), ("p1", {}, STAR), ("p2", {}, HISAT2)])
    new = _rows(({}, STAR))
    problems = judge(table_with(ALIGNMENT, None, new, cite_for(cases)), new, cases)
    assert problems == [f"p2 alignment.bam: a person chose {HISAT2}; the table would choose {STAR}"]


def test_an_invented_row_is_refused():
    cases = _cases([(f"p{n}", {"organism": "human"}, STAR) for n in range(3)])
    new = _rows(({"organism": "human"}, STAR), ({"organism": "mouse"}, HISAT2))
    problems = judge(table_with(ALIGNMENT, None, new, cite_for(cases)), new, cases)
    assert problems == ["row 2 matches none of the answers it was drafted from"]


def test_existing_rows_stay_first():
    existing = existing_alignment()
    cases = _cases([(f"p{n}", {"read_length": 150}, STAR) for n in range(3)])
    new = _rows(({"read_length": ">= 100"}, STAR))
    table = table_with(ALIGNMENT, existing, new, cite_for(cases))
    assert table.rows[:2] == existing.rows and table.rows[2].when == {"read_length": ">= 100"}
    assert table.because == existing.because
    assert judge(table, new, cases) == [
        "row 1 never fires: an earlier row settles every case it matches"]


def test_a_threshold_row_is_judged_by_its_comparison():
    cases = _cases([("p0", {"organism": "human", "insert": 300}, STAR),
                    ("p1", {"organism": "human", "insert": 250}, STAR),
                    ("p2", {"organism": "human", "insert": 90}, HISAT2)])
    sound = _rows(({"insert": ">= 100"}, STAR), ({"insert": "< 100"}, HISAT2))
    assert judge(table_with(ALIGNMENT, None, sound, cite_for(cases)), sound, cases) == []
    loose = _rows(({"insert": ">= 50"}, STAR))
    assert judge(table_with(ALIGNMENT, None, loose, cite_for(cases)), loose, cases) == [
        f"p2 alignment.bam: a person chose {HISAT2}; the table would choose {STAR}"]


# ---------------- the replay ----------------


def test_replay_lists_what_the_rows_would_settle():
    cases = _cases([(f"p{n}", {"organism": "human"}, STAR) for n in range(3)])
    cases += _cases([("p9", {"organism": "mouse"}, HISAT2)])
    new = _rows(({"organism": "human"}, STAR))
    replayed = replay(table_with(ALIGNMENT, None, new, "c"), new, cases)
    assert [(r.pipeline, r.recorded, r.would, r.agrees, r.by_person) for r in replayed] == [
        (f"p{n}", STAR, STAR, True, True) for n in range(3)]
    assert all(isinstance(r, Replayed) for r in replayed)


def test_replay_shows_a_models_answer_it_would_change_first():
    cases = _cases([(f"p{n}", {"organism": "human"}, STAR) for n in range(3)])
    cases += _cases([("p8", {"organism": "human"}, HISAT2)], person=False)
    new = _rows(({"organism": "human"}, STAR))
    replayed = replay(table_with(ALIGNMENT, None, new, "c"), new, cases)
    assert replayed, "the replay found the cases"
    first = replayed[0]
    assert (first.pipeline, first.recorded, first.would, first.agrees, first.by_person) == (
        "p8", HISAT2, STAR, False, False)
    assert [r.pipeline for r in replayed[1:]] == ["p0", "p1", "p2"]


def test_replay_skips_cases_an_existing_row_settles():
    cases = _cases([("p0", {"read_length": 150}, STAR)], tier=3, person=False)
    cases += _cases([(f"q{n}", {"organism": "human"}, STAR) for n in range(3)])
    new = _rows(({"organism": "human"}, STAR))
    replayed = replay(table_with(ALIGNMENT, existing_alignment(), new, "c"), new, cases)
    assert [r.pipeline for r in replayed] == ["q0", "q1", "q2"]


def test_a_new_row_is_narrowed_to_where_the_existing_rows_missed():
    """The question was asked because the facts the existing rows test were missing; the engine
    says so in the row (`absent`), or the loader reads it as dead (MD0323)."""
    cases = _cases([(f"p{n}", {"paired": True}, HISAT2) for n in range(3)])
    new = _rows(({"paired": True}, HISAT2))
    table = table_with(ALIGNMENT, existing_alignment(), new, cite_for(cases), cases=cases)
    assert table.rows[2].when == {"paired": True, "read_length": "absent"}
    assert judge(table, table.rows[2:], cases) == []


# ---------------- review fixes ----------------


def test_a_malformed_test_cannot_be_proposed():
    """Review I1: `{"in": 5}` validated as a predicate and raised when evaluated. A condition is
    now read when its row is made (audit 4, X2), so a malformed one is refused there."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="MD0305"):
        _rows(({"organism": {"in": 5}}, STAR))


def test_a_row_widened_with_absent_facts_still_matches():
    """A proposed row widened with `absent` facts stays a parsed condition (review C4: it was a
    plain dict once `model_copy` skipped validation)."""
    from comeni_core.logic.condition import When

    widened = _rows(({"paired": True}, STAR))[0].model_copy(
        update={"when": When.parse({"paired": True}).extended({"read_length": "absent"})})
    assert isinstance(widened.when, When)
    assert widened.model_dump(mode="json")["when"] == {"paired": True, "read_length": "absent"}


def test_a_unique_table_is_not_appended_to():
    """Review I3: under `hit: unique` an appended row ties rather than fires last."""
    existing = Decision(decides=ALIGNMENT, hit="unique",
                        rows=_rows(({"organism": "mouse"}, HISAT2)))
    cases = _cases([(f"p{n}", {"organism": "human"}, STAR) for n in range(3)])
    new = _rows(({"organism": "human"}, STAR))
    assert judge(table_with(ALIGNMENT, existing, new, "c"), new, cases) == [
        "the table decides by `hit: unique`, and a learned row is only appended to a "
        "`hit: first` table"]


def test_answers_for_another_tool_are_refused():
    """Review I4: a setting's answers for one tool are not a rule for another."""
    other = "nf-core/samtools/sort@1.21"
    one = DecisionTarget(effect="param", of="bam_sorting", name="index_format",
                         when_implementation=[SORT])
    two = one.model_copy(update={"when_implementation": [other]})
    cases = [Case(target=t, facts={"paired": True}, answer="csi", pipeline=f"p{n}",
                  decision="samtools_sort.index_format", by_person=True, tier=4)
             for n, t in enumerate([one, one, two])]
    new = _rows(({"paired": True}, "csi"))
    assert judge(table_with(one, None, new, "c"), new, cases) == [
        f"p2 samtools_sort.index_format: answered for {other}, which this table does not "
        "decide"]


def test_a_fact_no_case_can_carry_is_not_narrowed():
    """Review I7: a derived fact is never in a case, and is present when the build runs."""
    existing = Decision(decides=ALIGNMENT, rows=_rows(({"derived_x": ">= 3"}, STAR)))
    cases = _cases([(f"p{n}", {"paired": True}, HISAT2) for n in range(3)])
    new = _rows(({"paired": True}, HISAT2))
    table = table_with(ALIGNMENT, existing, new, "c", cases=cases, carried={"paired"})
    assert table.rows[1].when == {"paired": True}


# ---------------- deferred minors (issue 489) ----------------


def test_true_is_not_one():
    """`True == 1` in Python; a person's yes is not a rule's 1."""
    target = DecisionTarget(effect="param", of="bam_sorting", name="index_format",
                            when_implementation=[SORT])
    cases = [Case(target=target, facts={}, answer=True, pipeline=f"p{n}",
                  decision="samtools_sort.index_format", by_person=True, tier=4)
             for n in range(3)]
    new = _rows(({}, 1))
    table = table_with(target, None, new, "c")
    assert judge(table, new, cases) == [
        f"p{n} samtools_sort.index_format: a person chose True; the table would choose 1"
        for n in range(3)]
    assert [r.agrees for r in replay(table, new, cases)] == [False, False, False]


def test_a_persons_override_of_a_rule_that_a_new_row_would_change_is_refused():
    """A person overrode a settled answer (tier 3); the new row would overturn them."""
    cases = _cases([(f"p{n}", {"organism": "human"}, STAR) for n in range(3)])
    cases += _cases([("p9", {"organism": "human"}, HISAT2)], tier=3)
    new = _rows(({"organism": "human"}, STAR))
    assert judge(table_with(ALIGNMENT, None, new, "c"), new, cases) == [
        f"p9 alignment.bam: a person chose {HISAT2}; the table would choose {STAR}"]


def test_a_persons_override_an_existing_row_settles_is_not_the_proposals_fault():
    cases = _cases([("p9", {"read_length": 150}, HISAT2)], tier=3)
    cases += _cases([(f"q{n}", {"organism": "human"}, STAR) for n in range(3)])
    new = _rows(({"organism": "human"}, STAR))
    table = table_with(ALIGNMENT, existing_alignment(), new, "c", cases=cases)
    assert judge(table, table.rows[2:], cases) == []


def test_an_existing_row_overturning_an_answer_says_it_is_already_in_force():
    existing = Decision(decides=ALIGNMENT, rows=_rows(({}, STAR)))
    cases = _cases([(f"p{n}", {"paired": True}, HISAT2) for n in range(3)])
    new = _rows(({"paired": True}, HISAT2))
    problems = judge(table_with(ALIGNMENT, existing, new, "c"), new, cases)
    assert problems[:3] == [
        f"p{n} alignment.bam: a person chose {HISAT2}; row 1, already in force, would choose "
        f"{STAR}: change that row before a rule is learned" for n in range(3)]
