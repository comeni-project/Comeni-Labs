"""What a change to a blueprint says about its evidence."""


def _changed(blueprint, node, **fields):
    steps = [s.model_copy(update=fields) if s.id == node else s for s in blueprint.pipeline.steps]
    return blueprint.model_copy(
        update={"pipeline": blueprint.pipeline.model_copy(update={"steps": steps})}
    )


def test_receipt_describes_changed_evidence_when_the_tool_list_is_unchanged(rnaseq):
    from mendel_authoring.diff import diff_of

    before = rnaseq(150)
    after = rnaseq(100)
    difference = diff_of(before, after)
    assert not difference.empty
    assert "star_align" in difference.updated
    assert "updates" in difference.sentence()
