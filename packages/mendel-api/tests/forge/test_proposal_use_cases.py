"""What can be done to a proposal (forge plan, slice 2a): opened from the catalogue or the
registry, changed by a person or the AI, assembled on values nobody has decided yet."""

import shutil

import pytest
import sqlalchemy as sa
from mendel_api.db import session_scope
from mendel_api.services import catalogue
from mendel_api.services.forge import proposals
from mendel_api.settings import settings
from mendel_api_tests.catalogue import FakeSource
from mendel_api_tests.database import reachable
from mendel_forge.pieces import KindName, PieceRef
from mendel_forge.proposals.draft import Actor, Command, Move, Refused, Status
from mendel_forge.proposals.policy import Open
from mendel_forge.proposals.proposal import ModuleChange, State, Update
from support.paths import REGISTRY

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")

STAR_TEST = {"inputs": {"reads": ["genomics/a.fq"], "index": ["genomics/star"],
                        "gtf": ["genomics/a.gtf"]},
             "expect": [{"port": "bam", "pattern": "*.bam"}]}


def _t(path: str) -> PieceRef:
    return PieceRef(kind=KindName.TOOL, id=path)


@pytest.fixture(autouse=True)
def forge(tmp_path, monkeypatch):
    with session_scope() as db:
        for table in ("forge_pull_request", "forge_test_run",
                      "forge_proposal_event", "forge_proposal_revision", "forge_proposal_item",
                      "forge_proposal_sample",
                      "forge_proposal_piece", "forge_proposal", "catalogue_module",
                      "catalogue_sync"):
            db.execute(sa.text(f"DELETE FROM {table}"))
    cache = tmp_path / "forge"
    shutil.copytree(REGISTRY / "tools/nf-core/star/align/module",
                    cache / "nf-core-modules/modules/nf-core/star/align")
    monkeypatch.setattr(settings, "forge_cache", cache)
    catalogue.run_sync(FakeSource(["star/align", "bwa/mem"]))


def _ai(item: str, value) -> Command:
    return Command(move=Move.DRAFT, actor=Actor.AI, item=item, value=value, because="drafted")


def _drafted_recreate() -> str:
    """star/align, seeded from the registry, with what the registry's contract leaves to the
    forge drafted by the AI: nothing decided by anyone."""
    proposal = proposals.open_recreate("star/align", "ana")
    for key, value in (("vocabulary:none", {"because": "nothing new"}),
                       ("rules:none", {"because": "nothing new"}),
                       ("tests:test:small", STAR_TEST),
                       ("measurers:none", {"because": "nothing to measure"})):
        if key not in proposal.drafts["tool:star/align"].items:
            proposals.change(proposal.id, "tool:star/align", _ai(key, value))
    return proposal.id


def test_an_import_opens_with_empty_drafts():
    proposal = proposals.open_import("nf-core", "bwa/mem", "ana")
    assert (proposal.subject, proposal.pieces, proposal.reason.kind) == ("bwa", (_t("bwa/mem"),),
                                                                       "import")
    assert proposal.drafts["tool:bwa/mem"].items == {} and proposal.state is State.DRAFTING


def test_a_pegi3s_module_cannot_be_imported():
    with pytest.raises((Refused, KeyError)):
        proposals.open_import("pegi3s", "fastqc", "ana")


def test_an_update_opens_seeded_from_the_registry_as_its_proposals():
    change = Update(changes=(ModuleChange(module="star/align", held="a" * 40,
                                          upstream="b" * 40),))
    proposal = proposals.open_update(Open(tool="star", change=change))
    items = proposal.drafts["tool:star/align"].items
    assert items and all(i.status is Status.PROPOSED and i.current.actor is Actor.REGISTRY
                         for i in items.values())
    assert proposal.reason == change


def test_a_persons_bad_value_is_refused_with_its_code():
    proposal_id = _drafted_recreate()
    values = proposals.registry_values("star/align")
    output = next(v for k, v in values.items() if k.startswith("contract:output:"))
    with pytest.raises(Refused, match="MF0508"):
        proposals.change(proposal_id, "tool:star/align", Command(
            move=Move.WRITE, actor=Actor.PERSON, item="contract:output:nothing",
            value={**output, "name": "nothing"}, by="ana"))


def test_assembling_undecided_values_writes_the_layer_and_records_the_digest():
    proposal_id = _drafted_recreate()
    assembled = proposals.assemble(proposal_id)
    assert assembled.failure is None, assembled.failure
    assert assembled.assembly and assembled.drafts["tool:star/align"].unresolved()
    assert (proposals.draft_dir(proposal_id) / "tools/nf-core/star/align/contract.yml").is_file()


def test_a_failed_proof_records_the_failure_and_reopens_the_blamed_piece():
    proposal_id = _drafted_recreate()
    process = proposals.registry_values("star/align")["contract:process"]
    proposal = proposals.change(proposal_id, "tool:star/align", Command(
        move=Move.REVISE, actor=Actor.AI, item="contract:process",
        value={**process, "nf_process": "NOT_A_PROCESS"}, expected=1))
    assert proposal.drafts["tool:star/align"].items["contract:process"].current.n == 2
    assembled = proposals.assemble(proposal_id)
    assert assembled.assembly is None and assembled.failure


def test_the_digest_ignores_only_provenance(tmp_path):
    proposal_id = _drafted_recreate()
    proposal = proposals.assemble(proposal_id)
    stamped_dir = tmp_path / "stamped"
    proposals.write(proposal, stamped_dir, stamped=True)
    assert proposals.assembly_digest(stamped_dir) == proposal.assembly
    contract = stamped_dir / "tools/nf-core/star/align/contract.yml"
    contract.write_text(contract.read_text().replace("star", "STAR", 1))
    assert proposals.assembly_digest(stamped_dir) != proposal.assembly


def test_an_assembly_of_values_that_changed_meanwhile_is_not_recorded(monkeypatch):
    """Final review, issue 5: assembly read the values, wrote the layer, then recorded its digest
    on whatever the proposal had become; a change in between left a stale assembly standing."""
    proposal_id = _drafted_recreate()
    real = proposals.write_tools

    def write_then_change(proposal, out, *, stamped=False):
        written = real(proposal, out, stamped=stamped)
        proposals.change(proposal_id, "tool:star/align", _ai("rules:rule:late", {"x": 1}))
        return written

    monkeypatch.setattr(proposals, "write_tools", write_then_change)
    assembled = proposals.assemble(proposal_id)
    assert assembled.assembly is None and "changed while" in assembled.failure
