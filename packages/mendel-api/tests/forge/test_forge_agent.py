"""The forge's agent drafts a proposal (forge plan, slice 3): its choices land as the AI's
proposals with their reasons, the drafting turn ends with the proposal waiting on a person, and
nothing it is given reaches past the `forge_agent` door."""

import shutil

import pytest
import sqlalchemy as sa
from comeni_ai.agent import AgentReply, ScriptedAgentTransport, ToolCall
from fakeredis import FakeRedis
from mendel_agent import conversation, forge
from mendel_agent import forge_drafting as drafting
from mendel_api.db import session_scope
from mendel_api.models import AiInvocation
from mendel_api.services import agent_record as record
from mendel_api.services import catalogue
from mendel_api.services.forge import proposals, store
from mendel_api.settings import settings
from mendel_api_tests.catalogue import FakeSource
from mendel_api_tests.database import reachable
from mendel_forge.proposals.draft import Actor, Status
from mendel_forge.proposals.proposal import State
from support.paths import REGISTRY

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")


@pytest.fixture
def opened(tmp_path, monkeypatch) -> str:
    with session_scope() as db:
        for table in ("forge_pull_request", "forge_test_run",
                      "forge_proposal_event", "forge_proposal_revision", "forge_proposal_item",
                      "forge_proposal_sample",
                      "forge_proposal_piece", "forge_proposal", "agent_event", "agent_turn",
                      "catalogue_module", "catalogue_sync"):
            db.execute(sa.text(f"DELETE FROM {table}"))
    cache = tmp_path / "forge"
    shutil.copytree(REGISTRY / "tools/nf-core/star/align/module",
                    cache / "nf-core-modules/modules/nf-core/star/align")
    monkeypatch.setattr(settings, "forge_cache", cache)
    monkeypatch.setattr(conversation, "model_access", lambda kind: object())
    monkeypatch.setattr(record, "redis", lambda: FakeRedis(decode_responses=True))
    catalogue.run_sync(FakeSource(["star/align"]))
    return proposals.open_import("nf-core", "star/align", "ana").id


def test_a_drafting_turn_proposes_as_the_ai_and_leaves_it_for_a_person(opened):
    talk, seq = drafting.start(opened)
    script = ScriptedAgentTransport([
        AgentReply(calls=[ToolCall(id="m", name="read_module",
                                   arguments={"module": "star/align"})]),
        AgentReply(calls=[ToolCall(id="p", name="propose_items", arguments={
            "module": "star/align", "items": [
                {"key": "rules:none", "value": {"because": "nothing new"},
                 "because": "STAR needs no rule of its own"}]})]),
        AgentReply(text="I proposed one item; the contract still needs you.")])
    assert conversation.run_turn(talk, seq, transport=script) == "answered"
    proposal = store.load(opened)
    item = proposal.drafts["tool:star/align"].items["rules:none"]
    assert (item.status, item.current.actor, item.current.because) == (
        Status.PROPOSED, Actor.AI, "STAR needs no rule of its own")
    assert proposal.state is State.REVIEWING
    with session_scope() as db:  # the AI's revision names the model call that asked for it
        asked = db.scalars(sa.select(AiInvocation)
                           .where(AiInvocation.conversation_id == talk)).all()
    assert item.current.invocation == next(i.id for i in asked if "propose_items" in i.response)
    results = [e for e in record.events(talk) if e["kind"] == "tool_result"]
    assert [r["name"] for r in results] == ["read_module", "propose_items"]
    assert all(r["ok"] for r in results)
    files = results[0]["view"]["files"]
    assert any(f["path"] == "main.nf" for f in files)


def test_every_recorded_turn_passes_the_forge_door(opened):
    talk, seq = drafting.start(opened)
    conversation.run_turn(talk, seq, transport=ScriptedAgentTransport([
        AgentReply(calls=[ToolCall(id="r", name="read_proposal", arguments={})]),
        AgentReply(text="Read it.")]))
    request = forge.request_of(record.typed(talk))
    assert request.turns and request.results[0].view.kind == "proposal"


def test_the_model_is_never_given_a_persons_verb():
    names = {tool.name for tool in forge.FORGE.toolset}
    assert names.isdisjoint({"accept", "approve", "change", "reject", "publish", "merge", "close"})
    assert {t.name for t in forge.FORGE.toolset if t.writes} == {"propose_items", "assemble",
                                                                "run_tests"}


def test_queuing_tests_from_a_tool_uses_its_own_connection(opened, monkeypatch):
    """Final review, issue 3: the tool ran `asyncio.run` on the async enqueue, whose cached pool
    belongs to another event loop; later queueing failed quietly. It queues with a blocking call
    on its own connection instead."""
    from mendel_api import jobs
    from mendel_api.services.forge import testing

    queued = []
    monkeypatch.setattr(settings, "wiener_url", "http://wiener:8001")
    monkeypatch.setattr(jobs, "enqueue_blocking",
                        lambda name, *args, **kw: queued.append((name, args)) or True)
    proposals.assemble(opened)
    store.update(opened, lambda p: p.assembled("d1", []))
    forge.run_tests(forge.ForgeContext(proposal_id=opened, who="forge-agent"), forge.Nothing())
    assert queued == [("run_forge_tests", (opened,))]
    assert testing  # imported for the module under test


def test_the_agent_reads_checks_and_revises_a_formats_code(opened):
    """A measuring piece's draft through the same tools (forge plan for #524, slice 3): code
    reads as text, the checks name what the piece breaks, and a revision is the AI's."""
    from mendel_forge.pieces import PieceRef

    fasta = proposals.open_recreate_piece(PieceRef(kind="format", id="fasta"), "ana").id
    code = store.load(fasta).drafts["format:fasta"].items["code:fasta.py"].value
    talk, seq = drafting.start(fasta)
    script = ScriptedAgentTransport([
        AgentReply(calls=[ToolCall(id="d", name="read_draft",
                                   arguments={"module": "measurers/formats/fasta"})]),
        AgentReply(calls=[ToolCall(id="p", name="propose_items", arguments={
            "module": "format:fasta", "items": [
                {"key": "code:fasta.py", "value": "import os\n" + code,
                 "because": "a broken change, to see the checks"}]})]),
        AgentReply(calls=[ToolCall(id="c", name="read_checks",
                                   arguments={"module": "format:fasta"})]),
        AgentReply(text="Checked.")])
    assert conversation.run_turn(talk, seq, transport=script) == "answered"
    results = {e["name"]: e for e in record.events(talk) if e["kind"] == "tool_result"}
    assert all(r["ok"] for r in results.values()), results
    item = store.load(fasta).drafts["format:fasta"].items["code:fasta.py"]
    assert (item.status, item.current.actor) == (Status.PROPOSED, Actor.AI)
    request = forge.request_of(record.typed(talk))
    draft = next(r.view for r in request.results if r.view.kind == "draft")
    line = next(i for i in draft.items if i.key == "code:fasta.py")
    assert line.module == "measurers/formats/fasta" and line.value.startswith('"""FASTA')
    [checks] = [r.view for r in request.results if r.view.kind == "checks"]
    assert any("os" in f.says for f in checks.findings)


def test_a_new_formats_opening_names_its_slots(opened):
    from mendel_forge.pieces import PieceRef

    spec = {"version": "0.1.0", "reads": ["regions.bed"], "extensions": [".bed"],
            "record": "contig"}
    proposal = proposals.open_new_piece(PieceRef(kind="format", id="bed"), "ana", spec=spec)
    said = drafting.opening(proposal)
    assert "measurers/formats/bed" in said and "code:bed.py" in said


def test_the_agent_reads_a_persons_sample_through_the_forge_sample_door(opened, tmp_path,
                                                                        monkeypatch):
    """#524, slice 4: a person's own file's start reaches the model only through `forge_sample`,
    by its fingerprint, never its name."""
    from comeni_core.egress.forge import ForgeAgentRequest, ForgeSampleRequest
    from mendel_api.services.forge import samples
    from mendel_forge.pieces import PieceRef

    data = tmp_path / "data"
    data.mkdir()
    (data / "patient_17.tsv").write_bytes(b"c1\tACGT\nc2\tGG\n")
    monkeypatch.setattr(settings, "data_roots", [data])
    bed = proposals.open_new_piece(PieceRef(kind="format", id="seqtab"), "ana", spec={
        "version": "0.1.0", "reads": ["assembly.seqtab"], "extensions": [".tsv"],
        "record": "contig"}, as_person=True).id
    own = samples.mark_own(bed, str(data / "patient_17.tsv"), "ana")
    talk, seq = drafting.start(bed)
    assert conversation.run_turn(talk, seq, transport=ScriptedAgentTransport([
        AgentReply(calls=[ToolCall(id="u", name="read_sample", arguments={"digest": "f" * 12})]),
        AgentReply(calls=[ToolCall(id="s", name="read_sample",
                                   arguments={"digest": own.digest[:12]})]),
        AgentReply(text="Read it.")])) == "answered"
    unknown = next(e for e in record.events(talk) if e["kind"] == "tool_result")
    assert not unknown["ok"] and own.digest[:12] in unknown["refusal"]
    stored = [e for e in record.events(talk) if e["kind"] == "tool_result" and e["ok"]]
    assert stored and all(e["view"] is None for e in stored), "a file's start is never logged"
    events = record.typed(talk)
    head = forge.read_sample(forge.ForgeContext(proposal_id=bed, who="ana"),
                             forge.ASample(digest=own.digest)).model_dump(mode="json")
    live = [e.model_copy(update={"view": head}) if getattr(e, "name", "") == "read_sample"
            and getattr(e, "ok", False) else e for e in events]
    request = forge.request_of(live)
    assert isinstance(request, ForgeSampleRequest)
    [view] = [r.view for r in request.results if r.view and r.view.kind == "sample"]
    assert view.head == "c1\tACGT\nc2\tGG\n" and view.lines == 2
    assert "patient" not in request.model_dump_json()
    assert isinstance(forge.request_of(events), ForgeAgentRequest)


def test_read_sample_refuses_a_proposal_without_that_sample(opened):
    talk, seq = drafting.start(opened)
    conversation.run_turn(talk, seq, transport=ScriptedAgentTransport([
        AgentReply(calls=[ToolCall(id="s", name="read_sample", arguments={"digest": "a" * 64})]),
        AgentReply(text="None.")]))
    [result] = [e for e in record.events(talk) if e["kind"] == "tool_result"]
    assert not result["ok"]
