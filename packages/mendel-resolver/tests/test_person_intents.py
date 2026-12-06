"""Role absences, exclusions, and source pins survive re-planning or raise a conflict."""

import pytest
from comeni_core.goal.asked import RoleAbsence
from mendel_resolver.router import IntentConflict


def _node(ir, node_id):
    return next(n for n in ir.nodes if n.id == node_id)


def test_switching_trimming_off_routes_the_reads_straight_to_the_aligner(resolve_rnaseq):
    ir = resolve_rnaseq(absent_roles=[RoleAbsence(role="trimming")])
    assert "trimgalore" not in {n.id for n in ir.nodes}
    feeding_star = {e.from_node for e in ir.edges if e.to_node == "star_align"}
    assert feeding_star, "the aligner is fed by something"
    assert "trimgalore" not in feeding_star


def test_switching_off_a_role_the_goal_needs_is_a_coded_conflict(resolve_rnaseq):
    with pytest.raises(IntentConflict, match="MD03") as raised:
        resolve_rnaseq(absent_roles=[RoleAbsence(role="alignment")])
    assert raised.value.intent == RoleAbsence(role="alignment")
    assert "alignment" in str(raised.value)


def test_excluding_star_takes_the_next_aligner_and_says_why(resolve_rnaseq):
    from comeni_core.goal.asked import ProducerExclusion

    star = _node(resolve_rnaseq(), "star_align")
    ir = resolve_rnaseq(exclusions=[ProducerExclusion(site=star.site, contract=star.contract_id)])
    aligner = next(n for n in ir.nodes if n.site == star.site)
    assert aligner.contract_id != star.contract_id
    assert aligner.selection.reason.startswith(f"you excluded {star.contract_id} here; ")


def test_excluding_the_only_producer_is_a_coded_conflict_naming_it(resolve_rnaseq):
    from comeni_core.goal.asked import ProducerExclusion

    sort = _node(resolve_rnaseq(), "samtools_sort")
    exclusion = ProducerExclusion(site=sort.site, contract=sort.contract_id)
    with pytest.raises(IntentConflict, match="MD0320") as raised:
        resolve_rnaseq(exclusions=[exclusion])
    assert raised.value.intent == exclusion
    assert sort.contract_id in str(raised.value)


COUNTS = "nf-core/subread/featurecounts@2.1.1"


def test_without_a_pin_the_extra_tool_is_not_in_the_plan(resolve_with_markdup):
    assert "lab_markdup" not in {n.id for n in resolve_with_markdup().nodes}


def test_a_pinned_source_feeds_the_port_and_is_recorded_as_the_persons(resolve_with_markdup):
    from comeni_core.goal.asked import SourcePin
    from comeni_core.plan.decision import SourceDecision

    pin = SourcePin(consumer=COUNTS, port="bam", producer="lab/markdup@1.0.0")
    ir = resolve_with_markdup(sources=[pin])
    edges = {(e.from_node, e.to_node, e.to_port) for e in ir.edges}
    assert ("samtools_sort", "lab_markdup", "bam") in edges
    assert ("lab_markdup", "subread_featurecounts", "bam") in edges
    assert ("samtools_sort", "subread_featurecounts", "bam") not in edges
    decided = [d for d in ir.decisions if isinstance(d, SourceDecision)]
    assert decided, "the pin is recorded"
    assert decided[0].human_override == "lab_markdup.bam"
    assert decided[0].resolved_by == "person"


def test_a_pin_whose_producer_cannot_feed_the_port_is_a_coded_conflict(resolve_rnaseq):
    from comeni_core.goal.asked import SourcePin

    unsorted = SourcePin(consumer=COUNTS, port="bam", producer="nf-core/star/align@2.7.11b")
    with pytest.raises(IntentConflict, match="MD0321") as raised:
        resolve_rnaseq(sources=[unsorted])
    assert raised.value.intent == unsorted


def test_a_pin_from_a_tool_whose_role_is_off_names_both_choices(resolve_rnaseq):
    """Issue 398: a plain `UnroutableError`, not a conflict naming both intents."""
    from comeni_core.goal.asked import SourcePin

    on_star = SourcePin(consumer="nf-core/star/align@2.7.11b", port="reads",
                        producer="nf-core/trimgalore@2.3.0")
    with pytest.raises(IntentConflict, match="(?s)MD0322.*trimgalore.*trimming") as raised:
        resolve_rnaseq(absent_roles=[RoleAbsence(role="trimming")], sources=[on_star])
    assert raised.value.intent == on_star


def test_a_pin_from_a_tool_you_excluded_names_both_choices(resolve_rnaseq):
    from comeni_core.goal.asked import ProducerExclusion, SourcePin

    trim = _node(resolve_rnaseq(), "trimgalore")
    on_star = SourcePin(consumer="nf-core/star/align@2.7.11b", port="reads",
                        producer=trim.contract_id)
    gone = ProducerExclusion(site=trim.site, contract=trim.contract_id)
    with pytest.raises(IntentConflict, match="(?s)MD0322.*excluded"):
        resolve_rnaseq(exclusions=[gone], sources=[on_star])
