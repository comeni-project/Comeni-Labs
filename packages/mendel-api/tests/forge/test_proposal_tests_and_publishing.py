"""A proposal's tests and its pull request (forge plan, slice 2a): green counts only for the
assembly it ran on, nothing undecided or untested is published, and what happens on GitHub
moves the proposal. A fake Wiener and a fake GitHub."""

import shutil
from pathlib import Path

import pytest
import sqlalchemy as sa
from mendel_api.db import session_scope
from mendel_api.services import catalogue
from mendel_api.services.forge import proposals, publishing, store, testing
from mendel_api.settings import settings
from mendel_api_tests.catalogue import FakeSource
from mendel_api_tests.database import reachable
from mendel_forge.proposals.draft import Actor, Command, Move, Refused
from mendel_forge.proposals.proposal import State
from mendel_forge.publishing import PullRequest, PullRequestState
from mendel_forge.runner import RunnerUnavailable
from support.paths import REGISTRY

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")

TEST = {"inputs": {"reads": ["genomics/a.fq"], "index": ["genomics/star"],
                   "gtf": ["genomics/a.gtf"]},
        "params": {"seq_platform": "ILLUMINA"},
        "expect": [{"port": "bam", "pattern": "*.bam"}]}


class FakeRunner:
    def __init__(self):
        self.phase, self.files, self.submitted = "succeeded", ["star_align/s.bam"], []
        self.refuse_submit = False

    def submit(self, bundle, name, params):
        if self.refuse_submit:
            raise RunnerUnavailable("Wiener refused POST /api/runs: 401")
        self.submitted.append(params)
        return f"run{len(self.submitted)}"

    def state(self, run_id):
        return self.phase

    def results(self, run_id):
        return self.files

    def measured(self, run_id):
        return []


class FakePublisher:
    def __init__(self, root):
        self.root, self.opened, self.merged, self.closed = root, [], [], []
        self.now = PullRequestState(state="open", head="abc", checks="pending", says="queued")

    def checkout(self):
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.copytree(REGISTRY, self.root, ignore=shutil.ignore_patterns(".git"))
        return self.root

    def open_pull_request(self, change):
        self.opened.append(change)
        n = len(self.opened)
        return PullRequest(number=n, url=f"https://github.com/x/y/pull/{n}", branch=change.branch)

    def state(self, number):
        return self.now

    def merge(self, number, head):
        self.merged.append((number, head))

    def close(self, number):
        self.closed.append(number)


@pytest.fixture
def fakes(tmp_path, monkeypatch):
    with session_scope() as db:
        for table in ("forge_pull_request", "forge_test_run", "forge_proposal_event",
                      "forge_proposal_revision", "forge_proposal_item", "forge_proposal_sample",
                      "forge_proposal_piece",
                      "forge_proposal", "catalogue_module", "catalogue_sync"):
            db.execute(sa.text(f"DELETE FROM {table}"))
    root = tmp_path / "forge"
    shutil.copytree(REGISTRY / "tools/nf-core/star/align/module",
                    root / "nf-core-modules/modules/nf-core/star/align")
    monkeypatch.setattr(settings, "forge_cache", root)
    monkeypatch.setattr(settings, "wiener_url", "http://wiener:8001")
    monkeypatch.setenv("COMENI_FORGE_GITHUB_TOKEN_SET", "set")
    catalogue.run_sync(FakeSource(["star/align"]))
    runner, github = FakeRunner(), FakePublisher(tmp_path / "checkout")
    monkeypatch.setattr(testing, "runner", lambda: runner)
    monkeypatch.setattr(publishing, "publisher", lambda: github)

    async def queued(*args, **kwargs):
        return True

    monkeypatch.setattr(testing.jobs, "enqueue", queued)
    monkeypatch.setattr(publishing.jobs, "enqueue", queued)
    return runner, github


def _assembled() -> str:
    """star/align drafted again, everything the AI's or the registry's, nothing decided."""
    proposal = proposals.open_recreate("star/align", "ana")
    for key, value in (("vocabulary:none", {"because": "nothing new"}),
                       ("rules:none", {"because": "nothing new"}), ("tests:test:small", TEST),
                       ("measurers:none", {"because": "nothing to measure"})):
        if key not in proposal.drafts["tool:star/align"].items:
            proposals.change(proposal.id, "tool:star/align", Command(
                move=Move.DRAFT, actor=Actor.AI, item=key, value=value, because="drafted"))
    assembled = proposals.assemble(proposal.id)
    assert assembled.assembly, assembled.failure
    return proposal.id


def _decide_all(proposal_id: str) -> None:
    proposal = store.load(proposal_id)
    for key, item in proposal.drafts["tool:star/align"].items.items():
        if item.status.value in ("proposed", "reopened"):
            proposals.change(proposal_id, "tool:star/align", Command(
                move=Move.APPROVE, actor=Actor.PERSON, item=key, expected=item.current.n,
                by="ana"))


def _tested(proposal_id: str) -> None:
    testing.submit_all(proposal_id)
    testing.poll()


def test_each_test_runs_against_the_assembly_and_green_reaches_the_proposal(fakes):
    runner, _ = fakes
    proposal_id = _assembled()
    _tested(proposal_id)
    proposal = store.load(proposal_id)
    assert runner.submitted and proposal.tests.passed and proposal.tests.digest == proposal.assembly
    [run] = testing.latest(proposal_id)
    assert run.digest == proposal.assembly and run.name.endswith(":small")


def test_a_run_that_publishes_nothing_expected_fails_with_its_reason(fakes):
    runner, _ = fakes
    runner.files = ["star_align/s.log"]
    proposal_id = _assembled()
    _tested(proposal_id)
    proposal = store.load(proposal_id)
    assert proposal.tests.passed is False and "nothing published matches" in proposal.failure


def test_a_change_after_the_tests_makes_them_stale(fakes):
    proposal_id = _assembled()
    _tested(proposal_id)
    _decide_all(proposal_id)
    assert store.load(proposal_id).tests is None, "a decision changes no value, but it saves"
    proposals.assemble(proposal_id)
    _tested(proposal_id)
    assert store.load(proposal_id).ready() == []


def test_a_test_that_cannot_start_fails_at_once(fakes):
    runner, _ = fakes
    runner.refuse_submit = True
    proposal_id = _assembled()
    testing.submit_all(proposal_id)
    proposal = store.load(proposal_id)
    assert proposal.tests.passed is False and "401" in proposal.failure


@pytest.mark.asyncio
async def test_publishing_is_refused_while_anything_waits_for_a_person(fakes):
    proposal_id = _assembled()
    _tested(proposal_id)
    store.update(proposal_id, lambda p: p.drafted())
    with pytest.raises(Refused, match="MF0536"):
        await publishing.start(proposal_id)


@pytest.mark.asyncio
async def test_a_ready_proposal_opens_its_pull_request_stamped_and_merges(fakes):
    _, github = fakes
    proposal_id = _assembled()
    store.update(proposal_id, lambda p: p.drafted())
    _decide_all(proposal_id)
    proposals.assemble(proposal_id)
    _tested(proposal_id)
    await publishing.start(proposal_id)
    publishing.publish(proposal_id)
    proposal = store.load(proposal_id)
    assert proposal.state is State.IN_REVIEW and proposal.pull_request == 1, proposal.failure
    contract = (publishing.stamped_dir(proposal_id) / "tools/nf-core/star/align/contract.yml")
    assert "approved_by: ana" in contract.read_text()
    assert "contract:process" in github.opened[0].body
    github.now = PullRequestState(state="open", head="abc", checks="green")
    publishing.poll()
    await publishing.approve(proposal_id, "ana")
    publishing.merge(proposal_id, "ana")
    assert github.merged == [(1, "abc")] and store.load(proposal_id).state is State.MERGED


@pytest.mark.asyncio
async def test_a_pull_request_closed_on_github_sends_it_back_to_review(fakes):
    _, github = fakes
    proposal_id = _assembled()
    store.update(proposal_id, lambda p: p.drafted())
    _decide_all(proposal_id)
    proposals.assemble(proposal_id)
    _tested(proposal_id)
    publishing.publish(proposal_id)
    github.now = PullRequestState(state="closed", head="abc", checks="pending")
    publishing.poll()
    proposal = store.load(proposal_id)
    assert proposal.state is State.REVIEWING and "closed without merging" in proposal.failure


def test_a_proposal_closed_after_publishing_was_queued_opens_nothing(fakes):
    _, github = fakes
    proposal_id = _assembled()
    store.update(proposal_id, lambda p: p.drafted())
    _decide_all(proposal_id)
    proposals.assemble(proposal_id)
    _tested(proposal_id)
    proposals.close(proposal_id, "changed my mind", "ana")
    publishing.publish(proposal_id)
    assert github.opened == [] and store.load(proposal_id).state is State.CLOSED


# --- A measuring piece's proposal (forge plan for #524, slice 3) -------------------------------

FASTA = "format:fasta"


def _fasta() -> str:
    """The registry's FASTA reader drafted again: its files as items, the registry's proposals."""
    from mendel_forge.pieces import PieceRef

    proposal = proposals.open_recreate_piece(PieceRef(kind="format", id="fasta"), "ana")
    assert "code:fasta.py" in proposal.drafts[FASTA].items
    assembled = proposals.assemble(proposal.id)
    assert assembled.assembly, assembled.failure
    return proposal.id


def _change_code(proposal_id: str, edit) -> None:
    item = store.load(proposal_id).drafts[FASTA].items["code:fasta.py"]
    proposals.change(proposal_id, FASTA, Command(
        move=Move.CHANGE, actor=Actor.PERSON, item="code:fasta.py", value=edit(item.value),
        expected=item.current.n, by="ana"))


def test_a_recreated_fasta_assembles_and_proves(fakes):
    proposal_id = _fasta()
    _tested(proposal_id)
    proposal = store.load(proposal_id)
    assert proposal.tests and proposal.tests.passed, proposal.failure


def test_a_broken_code_change_fails_its_tests(fakes):
    proposal_id = _fasta()
    signature = "def confirms(first: bytes) -> bool:"
    _change_code(proposal_id, lambda code: code.replace(signature, f"{signature}\n    return True"))
    assert proposals.assemble(proposal_id).assembly
    _tested(proposal_id)
    proposal = store.load(proposal_id)
    assert proposal.tests and not proposal.tests.passed and "decoy" in proposal.tests.says


@pytest.mark.asyncio
async def test_publishing_places_the_folder_with_its_version_bumped(fakes):
    _, github = fakes
    proposal_id = _fasta()
    _change_code(proposal_id, lambda code: code + "\n# read by the forge\n")
    proposal = store.load(proposal_id)
    for key, item in proposal.drafts[FASTA].items.items():
        if item.status.value in ("proposed", "reopened"):
            proposals.change(proposal_id, FASTA, Command(
                move=Move.APPROVE, actor=Actor.PERSON, item=key, expected=item.current.n,
                by="ana"))
    proposals.assemble(proposal_id)
    _tested(proposal_id)
    publishing.publish(proposal_id)
    proposal = store.load(proposal_id)
    assert proposal.state is State.IN_REVIEW, proposal.failure
    placed = github.root / "measurers" / "formats" / "fasta"
    assert (placed / "piece" / "fasta.py").read_text().endswith("# read by the forge\n")
    held = (REGISTRY / "measurers/formats/fasta/format.yml").read_text()
    major, minor, patch = next(line for line in held.splitlines()
                               if line.startswith("version:")).split()[1].split(".")
    assert f"version: {major}.{minor}.{int(patch) + 1}" in (placed / "format.yml").read_text()
    assert "format:fasta" in github.opened[0].title


def test_an_ai_drafted_code_is_not_run_until_a_person_approves_it(fakes):
    """Final review (slice 3): unreviewed code is never run on the server."""
    proposal_id = _fasta()
    item = store.load(proposal_id).drafts[FASTA].items["code:fasta.py"]
    proposals.change(proposal_id, FASTA, Command(
        move=Move.REVISE, actor=Actor.AI, item="code:fasta.py", value=item.value + "\n# ai\n",
        because="a revision", expected=item.current.n))
    assert proposals.assemble(proposal_id).assembly
    _tested(proposal_id)
    proposal = store.load(proposal_id)
    assert not proposal.tests.passed and "approve" in proposal.tests.says


@pytest.mark.asyncio
async def test_publishing_refuses_when_the_registry_changed_the_piece_since(fakes, monkeypatch):
    """Final review (slice 3): a newer piece on main is never silently overwritten."""
    _, github = fakes
    proposal_id = _fasta()
    _change_code(proposal_id, lambda code: code + "\n# read by the forge\n")
    proposal = store.load(proposal_id)
    for key, item in proposal.drafts[FASTA].items.items():
        if item.status.value in ("proposed", "reopened"):
            proposals.change(proposal_id, FASTA, Command(
                move=Move.APPROVE, actor=Actor.PERSON, item=key, expected=item.current.n,
                by="ana"))
    proposals.assemble(proposal_id)
    _tested(proposal_id)
    fresh = github.checkout

    def moved_on():
        root = fresh()
        held = root / "measurers/formats/fasta/piece/fasta.py"
        held.write_text(held.read_text() + "\n# changed on main\n")
        return root

    monkeypatch.setattr(github, "checkout", moved_on)
    publishing.publish(proposal_id)
    proposal = store.load(proposal_id)
    assert proposal.state is State.REVIEWING and "changed" in (proposal.failure or "")
    assert github.opened == []


# --- Samples (forge plan for #524, slice 4) ----------------------------------------------------

SEQTAB = (Path(__file__).parent / "fixtures" / "seqtab_piece.txt").read_text()
"""The tab-separated contig reader from slice 2's walk, written by a person."""


def _seqtab() -> str:
    """A new tab-separated contig format, its code written by a person."""
    from mendel_forge.pieces import PieceRef

    proposal = proposals.open_new_piece(PieceRef(kind="format", id="seqtab"), "ana", spec={
        "version": "0.1.0", "reads": ["assembly.seqtab"], "extensions": [".tsv"],
        "record": "contig"}, as_person=True)
    item = proposal.drafts["format:seqtab"].items["code:seqtab.py"]
    proposals.change(proposal.id, "format:seqtab", Command(
        move=Move.CHANGE, actor=Actor.PERSON, item="code:seqtab.py", value=SEQTAB,
        expected=item.current.n, by="ana"))
    return proposal.id


def _approve_all(proposal_id: str, ref: str) -> None:
    for key, item in store.load(proposal_id).drafts[ref].items.items():
        if item.status.value in ("proposed", "reopened"):
            proposals.change(proposal_id, ref, Command(
                move=Move.APPROVE, actor=Actor.PERSON, item=key, expected=item.current.n,
                by="ana"))


def test_a_public_sample_is_recorded_approved_and_proven(fakes):
    from mendel_api.services.forge import samples

    proposal_id = _seqtab()
    samples.add_public(proposal_id, "a.tsv", b"c1\tACGTACGTAC\nc2\tGGGCCCAAATTT\nc3\tACGT\n", "ana")
    assembled = proposals.assemble(proposal_id)
    assert assembled.assembly, assembled.failure
    folder = proposals.draft_dir(proposal_id) / "measurers/formats/seqtab/piece/fixtures/a"
    assert (folder / "a.tsv").is_file()
    _tested(proposal_id)
    assert "no expected.json" in store.load(proposal_id).tests.says
    recorded = proposals.record(proposal_id)
    expected = recorded.drafts["format:seqtab"].items["expected:a"]
    assert expected.status.value == "proposed" and '"n50"' in expected.value
    _approve_all(proposal_id, "format:seqtab")
    proposals.assemble(proposal_id)
    _tested(proposal_id)
    proposal = store.load(proposal_id)
    assert proposal.tests.passed, proposal.tests.says


def test_a_persons_file_the_format_refuses_fails_by_its_fingerprint(fakes, tmp_path, monkeypatch):
    from mendel_api.services.forge import samples

    data = tmp_path / "data"
    data.mkdir()
    (data / "patient_17.tsv").write_bytes(b"this is not a contig table at all\n")
    monkeypatch.setattr(settings, "data_roots", [data])
    proposal_id = _seqtab()
    samples.add_public(proposal_id, "a.tsv", b"c1\tACGT\n", "ana")
    own = samples.mark_own(proposal_id, str(data / "patient_17.tsv"), "ana")
    proposals.assemble(proposal_id)
    proposals.record(proposal_id)
    _approve_all(proposal_id, "format:seqtab")
    proposals.assemble(proposal_id)
    assert not any("patient" in p.name for p in proposals.draft_dir(proposal_id).rglob("*"))
    _tested(proposal_id)
    proposal = store.load(proposal_id)
    assert not proposal.tests.passed
    assert own.digest[:12] in proposal.tests.says and "patient" not in proposal.tests.says


def test_a_moved_own_file_says_so_without_its_path(fakes, tmp_path, monkeypatch):
    """Final review (slice 4): a path under the data roots may hold a sample's name."""
    from mendel_api.services.forge import samples

    data = tmp_path / "data"
    (data / "patient_17").mkdir(parents=True)
    own = data / "patient_17" / "s.tsv"
    own.write_bytes(b"c1\tACGT\n")
    monkeypatch.setattr(settings, "data_roots", [data])
    proposal_id = _seqtab()
    samples.mark_own(proposal_id, str(own), "ana")
    own.unlink()
    _approve_all(proposal_id, "format:seqtab")
    proposals.assemble(proposal_id)
    _tested(proposal_id)
    proposal = store.load(proposal_id)
    assert not proposal.tests.passed and "patient" not in (proposal.failure or "")
    assert "no longer where you chose it" in proposal.failure


def test_what_the_piece_says_about_a_persons_file_stays_out_of_the_failure(fakes, tmp_path,
                                                                            monkeypatch):
    from mendel_api.services.forge import samples

    data = tmp_path / "data"
    data.mkdir()
    (data / "s.tsv").write_bytes(b"SECRET_READ_NAME not a table\n")
    monkeypatch.setattr(settings, "data_roots", [data])
    proposal_id = _seqtab()
    samples.mark_own(proposal_id, str(data / "s.tsv"), "ana")
    item = store.load(proposal_id).drafts["format:seqtab"].items["code:seqtab.py"]
    leaky = item.value.replace("def confirms(first: bytes) -> bool:",
                               "def confirms(first: bytes) -> bool:\n"
                               "    raise ValueError(first[:40].decode())")
    proposals.change(proposal_id, "format:seqtab", Command(
        move=Move.CHANGE, actor=Actor.PERSON, item="code:seqtab.py", value=leaky,
        expected=item.current.n, by="ana"))
    _approve_all(proposal_id, "format:seqtab")
    proposals.assemble(proposal_id)
    _tested(proposal_id)
    assert "SECRET_READ_NAME" not in (store.load(proposal_id).failure or "")


def test_a_sample_can_be_removed(fakes):
    from mendel_api.services.forge import samples

    proposal_id = _seqtab()
    added = samples.add_public(proposal_id, "a.tsv", b"c1\tACGT\n", "ana")
    samples.remove(proposal_id, added.digest)
    assert samples.rows(proposal_id) == []


def _read_by_the_assistant(proposal_id: str, digest: str) -> None:
    """The conversation's record of a `read_sample` that returned a sample's start."""
    from comeni_ai.agent.events import ToolCalled, ToolReturned
    from mendel_agent import forge_drafting as drafting
    from mendel_api.services import agent_record as record

    talk = drafting.conversation_of(proposal_id)
    record.EventStore().append(talk, ToolCalled(turn=1, call_id="s", name="read_sample",
                                                arguments={"digest": digest[:12]}))
    record.EventStore().append(talk, ToolReturned(turn=1, call_id="s", name="read_sample",
                                                  ok=True))


@pytest.mark.asyncio
async def test_publishing_after_the_assistant_read_an_own_file_asks_a_person_to_confirm(fakes):
    """Final review (slice 4): the model may copy a line of a person's file into an item; only a
    person can tell, so publishing waits for them to say none of their data is in it."""
    _, github = fakes
    proposal_id = _assembled()
    store.update(proposal_id, lambda p: p.drafted())
    _decide_all(proposal_id)
    proposals.assemble(proposal_id)
    _tested(proposal_id)
    await publishing.start(proposal_id)  # nothing of a person's read yet: no question
    _read_by_the_assistant(proposal_id, "ab" * 32)
    with pytest.raises(Refused, match="MF0543"):
        await publishing.start(proposal_id)
    publishing.publish(proposal_id)  # queued before the read: the worker asks again
    assert github.opened == [] and "MF0543" in store.load(proposal_id).failure
    await publishing.start(proposal_id, "ana")
    publishing.publish(proposal_id, "ana")
    assert store.load(proposal_id).state is State.IN_REVIEW
    assert "ana confirmed none of its data is in this change" in github.opened[0].body


def test_reading_only_a_public_sample_asks_nothing(fakes, tmp_path, monkeypatch):
    from mendel_api.services.forge import samples

    data = tmp_path / "data"
    data.mkdir()
    (data / "s.tsv").write_bytes(b"c1\tACGT\n")
    monkeypatch.setattr(settings, "data_roots", [data])
    proposal_id = _seqtab()
    public = samples.add_public(proposal_id, "a.tsv", b"c1\tACGTACGTAC\n", "ana")
    own = samples.mark_own(proposal_id, str(data / "s.tsv"), "ana")
    _read_by_the_assistant(proposal_id, public.digest)
    assert not samples.read_own(proposal_id)
    _read_by_the_assistant(proposal_id, own.digest)
    assert samples.read_own(proposal_id)
