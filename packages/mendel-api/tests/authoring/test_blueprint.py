"""The engine's build: laid out with every declared port, the same each time, and whole when it is
stored (§1.4)."""

import pytest
from mendel_api.services import blueprint as bp
from mendel_api.services import registry
from mendel_resolver.goal import Goal
from support.example import example_goal
from support.paths import ROOT as REPOSITORY_ROOT

ROOT = REPOSITORY_ROOT
STAR = "nf-core/star/align@2.7.11b"
HISAT2 = "nf-core/hisat2/align@2.2.2"
SORT = "nf-core/samtools/sort@1.24"


def _rnaseq() -> Goal:
    return example_goal()


def _one_step() -> Goal:
    return Goal.model_validate({"have": [{"type_id": "fastq.reads"}], "want": ["qc.report"]})


def _gathered() -> Goal:
    return Goal.model_validate(
        {
            "have": [{"type_id": "fastq.reads"}],
            "want": ["qc.report"],
            "constraints": {"required_states": {"qc.report": ["aggregated"]}},
        }
    )


@pytest.fixture(scope="module")
def spine() -> bp.Build:
    return bp.resolve(_rnaseq())[0]


@pytest.fixture(scope="module")
def contracts():
    return registry.stack().registry


# ── the shapes Task 6 names ───────────────────────────────────────────────────────────────


def test_the_blueprint_is_laid_out_with_each_steps_declared_ports(monkeypatch):
    """Plan 2 review I1: a step grows with its declared ports (#494), so the server's placement
    must count them too; counting only wired ones put a tall step's sibling under it."""
    from mendel_compiler import layout

    seen = {}
    real = layout.of

    def spy(ir, ports=None, hangs=frozenset()):
        seen["ports"] = ports
        return real(ir, ports=ports, hangs=hangs)

    monkeypatch.setattr(bp.layout, "of", spy)
    blueprint, _ = bp.resolve(_rnaseq())
    assert seen["ports"], "the layout is given the declared ports"
    stack = registry.stack()
    for step in blueprint.pipeline.steps:
        contract = stack.routing.get(step.module.contract_id)
        assert seen["ports"][step.id][0] == [p.name for p in contract.consumes], step.id


def test_the_rnaseq_spine_is_revealed_in_layout_order(spine):
    """A branched blueprint: the index and the trimmer share rank 0, and the order between them
    comes from the layout rather than from dictionary order or which one the router met first."""
    # samtools faidx and its measuring step measure the genome's length for STAR's index in
    # the run (#217); nothing feeds STAR from them on the graph, the fact travels on `meta`.
    # The measurement comes before the index whose setting it decides (issue 496).
    # Laid out with each step's declared ports (plan 2 review), the trimmer sits with the
    # genome's own steps in rank 0; the measurement still precedes the index it decides, and,
    # hung under the step it reads (#517), comes straight after it.
    assert spine.order == [
        "samtools_faidx",
        "measure_genome_length_fai",
        "trimgalore",
        "star_genomegenerate",
        "star_align",
        "samtools_sort",
        "subread_featurecounts",
    ]


def test_a_per_item_flow_and_a_gatherer_keep_their_cardinality(contracts):
    """N→N and N→1. FastQC runs once per item and MultiQC once for all of them, and the
    blueprint has to carry that so the canvas can draw `×N` into one node rather than N wires."""
    blueprint, _ = bp.resolve(_gathered())
    assert blueprint.order == ["fastqc", "multiqc"]

    per_item = blueprint.step("fastqc").inputs[0]
    gathered = blueprint.step("multiqc").inputs[0]
    assert per_item.gather is False
    assert gathered.gather is True and gathered.source == "fastqc.zip"


def test_the_same_goal_and_registry_and_policy_give_the_same_blueprint():
    """The checkpoint, stated as bytes rather than as a similar-looking object."""
    first, _ = bp.resolve(_rnaseq())
    second, _ = bp.resolve(_rnaseq())
    assert first.model_dump_json() == second.model_dump_json()


def test_a_blueprint_survives_being_stored_and_read_back(spine):
    """It lives in a JSON column. `admit()` dropping fields and a record that did not survive a
    read-back are both on this project's list of defects found by running rather than testing."""
    assert bp.Build.model_validate_json(spine.model_dump_json()) == spine


# ── alternatives ──────────────────────────────────────────────────────────────────────────


def _payload(
    blueprint, node: str, present: frozenset[str] = frozenset(), goal: Goal | None = None
) -> dict:
    """The step's card as the building stage stores it (`step_payload`, spec §14.4)."""
    from mendel_api.services import declared
    from mendel_api.stages.building import step_payload
    from mendel_authoring.pacing import Stop
    from mendel_authoring.plan import plan_of

    plan = plan_of(blueprint, declared.of(registry.stack()))
    planned = next(s for s in plan.steps if s.node == node)
    return step_payload(blueprint, planned, goal or _rnaseq(), present, Stop.TOGETHER)


def test_each_step_knows_its_site_and_its_candidates():
    """§14.3 of the consultant build: a step's alternatives are the router's candidates at the
    site where its tool was chosen."""
    blueprint, _ = bp.resolve(_rnaseq())
    assert set(blueprint.sites) == set(blueprint.order)
    assert blueprint.sites["star_align"].type_id == "alignment.bam"
    assert "nf-core/hisat2/align@2.2.2" in bp.candidates(blueprint, "star_align")
    assert "nf-core/samtools/sort@1.24" not in bp.candidates(blueprint, "star_align"), (
        "the sorter consumes the BAM it would stand in for"
    )
    assert bp.candidates(blueprint, "no_such_step") == []


def test_a_build_loads_the_registry_once_per_registry_state(monkeypatch):
    """#545. `orchestrate.build` loaded the layers and ran conformance on every build, about
    200 ms each, bypassing the cache `registry.stack()` keeps by digest. A warm build loads
    nothing; the registry is loaded again only when its digest moves."""
    from mendel_resolver import layers

    bp.resolve(_rnaseq())
    loads, load = [0], layers.load

    def counted(roots):
        loads[0] += 1
        return load(roots)

    monkeypatch.setattr(layers, "load", counted)
    bp.resolve(_rnaseq())
    bp.resolve(_one_step())
    assert loads[0] == 0, "a warm build loaded the registry again"


def test_a_build_from_the_cached_registry_is_the_build_from_a_fresh_one():
    """#545. The cached layers are shared between builds, so a build that mutated them would
    change the next one. The saved pipeline from the cache is byte for byte a fresh build's."""
    from comeni_core.artifact.digest import digest_of_directory
    from mendel_api.settings import registry_roots
    from mendel_compiler import orchestrate, pipeline_file
    from mendel_resolver.ports import FlagOnlyResolver

    roots = list(registry_roots())
    for goal in (_rnaseq(), _one_step(), _rnaseq()):
        cached = orchestrate.build(goal, registry_roots=roots, resolver=FlagOnlyResolver(),
                                   prepared=registry.prepared(roots))
        fresh = orchestrate.build(goal, registry_roots=roots, resolver=FlagOnlyResolver())
        assert pipeline_file.dump(cached.pipeline) == pipeline_file.dump(fresh.pipeline)
        # Both builds take their digests from `prepare`, so they are also checked against the
        # layers' bytes: what a pipeline pins is the content, however it was remembered.
        assert [layer.digest for layer in cached.pipeline.registry.layers] == [
            str(digest_of_directory(root)) for root in roots]
