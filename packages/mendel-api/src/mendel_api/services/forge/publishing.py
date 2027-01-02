"""Publishing a proposal and merging it (forge MVP 5; forge plan, slice 2a).

The API checks and queues; **the worker talks to GitHub**, because the worker alone holds the
token. Opening refuses a proposal its own `ready()` refuses, writes the layer again from the
decided values with the approver stamped, checks that it is what the tests passed on (the
assembly digest leaves the stamp out), and runs the registry's own checks on a fresh `main`
before a byte is pushed. Merging reads the checks again and merges exactly the commit it read.
A cron notices what happens on GitHub by hand.

**One forge pull request is open at a time** (`ix_forge_pull_request_one_open`): the next starts
after it merges, so nothing needs rebasing. A publish while another is open is refused, coded.
"""

import logging
import shutil
from datetime import UTC, datetime

import sqlalchemy as sa
from comeni_core.diagnostics import coded
from mendel_forge.proposals.draft import Actor, Refused, Status
from mendel_forge.proposals.proposal import Proposal, State
from mendel_forge.publishing import (
    Change,
    Decided,
    PublishUnavailable,
    Record,
    ToolFacts,
    check,
    describe,
    fragment,
    place,
    tool_id,
)
from sqlalchemy.exc import IntegrityError

from mendel_api import db, jobs
from mendel_api.identity import default_author
from mendel_api.models import ForgePullRequest
from mendel_api.services import catalogue
from mendel_api.services.forge import proposals, samples, store, testing
from mendel_api.services.forge.work import works_of
from mendel_api.services.github_publisher import publisher
from mendel_api.services.publishing_access import token_set as publishing_token_set

log = logging.getLogger(__name__)

NO_TOKEN = coded("MF0516", "no GitHub token is set to publish with: "
                           "add one in Settings › Registry › Publishing")


def _open_row(session, proposal_id: str | None = None) -> ForgePullRequest | None:
    query = sa.select(ForgePullRequest).where(ForgePullRequest.state == "open")
    if proposal_id is not None:
        query = query.where(ForgePullRequest.proposal == proposal_id)
    return session.scalar(query)


def _own_data(proposal_id: str, confirmed_by: str | None) -> None:
    """**A person confirms none of their own data is in the change** whenever the conversation
    read one of their files: the model was told not to copy it, but only a person can tell."""
    if not confirmed_by and samples.read_own(proposal_id):
        raise Refused(coded("MF0543", "the assistant read a file of your own: confirm that none "
                                      "of its data is in this change"))


async def start(proposal_id: str, confirmed_by: str | None = None) -> None:
    """Queue the opening of the pull request. `Refused` unless the proposal is ready, no other
    forge pull request is open, and, if the conversation read a person's own file, a person
    (`confirmed_by`) confirmed none of its data is in the change."""
    if not publishing_token_set():
        raise Refused(NO_TOKEN)
    proposal = store.load(proposal_id)
    stops = proposal.ready()
    if proposal.state is not State.REVIEWING or stops:
        raise Refused(coded("MF0536", "it cannot be published yet: "
                                      + ("; ".join(stops) or f"it is {proposal.state}")))
    _own_data(proposal_id, confirmed_by)
    with db.session_scope() as session:
        other = _open_row(session)
        if other is not None and other.proposal != proposal_id:
            raise Refused(coded("MF0506", f"pull request #{other.number} is open: the next "
                                          "starts after it merges"))
    await _queue("publish_forge_tool", proposal_id, *([confirmed_by] if confirmed_by else []))


async def _queue(job: str, proposal_id: str, *args: str) -> None:
    try:
        queued = await jobs.enqueue(job, proposal_id, *args, job_id=f"{job}:{proposal_id}")
    except Exception:  # noqa: BLE001 — said as a refusal the person can act on
        queued = False
    if not queued:
        raise Refused(coded("MF0506", "that could not be queued: try again"))


def _fail(proposal_id: str, said: str) -> None:
    """Record why on the proposal; it stays where a person can act."""
    with db.transaction() as session:
        store.lock(session, proposal_id)
        from mendel_api.models import ForgeProposal

        session.get(ForgeProposal, proposal_id).failure = said


def publish(proposal_id: str, confirmed_by: str | None = None) -> None:
    """Open (or replace) the proposal's pull request. Any failure is recorded on it."""
    try:
        _publish(proposal_id, confirmed_by)
    except (ValueError, KeyError, OSError, PublishUnavailable) as error:
        log.warning("publishing %s failed: %s", proposal_id, error)
        _fail(proposal_id, f"Nothing was published. {error}")


def stamped_dir(proposal_id: str):
    return proposals.draft_dir(proposal_id).with_name(f"{proposal_id}.published")


def _publish(proposal_id: str, confirmed_by: str | None) -> None:
    proposal = store.load(proposal_id)
    if proposal.state not in (State.REVIEWING, State.IN_REVIEW):
        # Closed or merged since it was queued (final review): nothing is pushed.
        log.info("publishing %s skipped: it is %s", proposal_id, proposal.state)
        return
    stops = proposal.ready()
    if stops:
        raise ValueError(coded("MF0536", "it cannot be published yet: " + "; ".join(stops)))
    _own_data(proposal_id, confirmed_by)  # the conversation may have read one since it queued
    github = publisher()
    if github is None:
        raise ValueError(NO_TOKEN)
    out = stamped_dir(proposal_id)
    if out.exists():
        shutil.rmtree(out)
    proposals.write(proposal, out, stamped=True)
    if proposals.assembly_digest(out) != proposal.assembly:
        raise ValueError(coded("MF0517", "what would be published is not what the tests passed "
                                         "on: assemble and test again"))
    with db.session_scope() as session:
        stale = _open_row(session, proposal_id)
        stale_number = stale.number if stale else None
    if stale_number is not None:
        github.close(stale_number)
        with db.session_scope() as session:
            _open_row(session, proposal_id).state = "closed"
    checkout = github.checkout()
    verb = "added" if proposal.reason.kind == "import" else "updated"
    placed: list[tuple[str, str]] = []
    for work in works_of(proposal):
        placed += work.publish(proposal, out, checkout, verb)
    refused = check(checkout)
    if refused:
        raise ValueError(coded("MF0517", "\n".join(refused)))
    opened_by = default_author()
    title_module = (f"{placed[0][0]}@{placed[0][1]}" if len(placed) == 1
                    else f"{proposal.subject} ({len(placed)} pieces)")
    change = Change(branch=f"forge/{proposal.subject}-{proposal_id[:8]}",
                    title=f"{verb.capitalize()} {title_module}",
                    body=describe(_record(proposal, placed, opened_by, confirmed_by)),
                    author=opened_by)
    pull = github.open_pull_request(change)
    try:
        with db.transaction() as session:
            session.add(ForgePullRequest(
                proposal=proposal_id, number=pull.number, url=pull.url, branch=pull.branch,
                state="open", checks="pending", head="", digest=proposal.assembly or "",
                opened_by=opened_by, opened_at=datetime.now(UTC)))
    except IntegrityError:  # another proposal's opened first
        github.close(pull.number)
        raise ValueError(coded("MF0506", "another pull request opened first: try after it "
                                         "merges")) from None
    try:
        store.update(proposal_id, lambda p: p.published(pull.number, by=opened_by))
    except Refused as error:  # it changed meanwhile: the pull request waits to be replaced
        _fail(proposal_id, f"Pull request #{pull.number} opened, but the proposal changed "
                           f"meanwhile ({error}): publishing again replaces it.")


def place_tools(proposal: Proposal, out, checkout, verb: str) -> list[tuple[str, str]]:
    """Each module of a tool proposal placed in the checkout: its label and version."""
    placed = []
    for path in proposals.module_paths(proposal):
        module_id = f"{proposals.SOURCE}/{path}"
        version = catalogue.read_module(proposals.SOURCE, path).row.tool_version
        place(out, checkout, module_id, _facts(path, module_id))
        fragment(checkout, module_id, version, f"{verb}, forged in Comeni.")
        placed.append((module_id, version))
    return placed


def _facts(path: str, module_id: str) -> ToolFacts:
    detail = catalogue.read_module(proposals.SOURCE, path)
    tools = detail.module.tools
    first = tools[0] if tools else None
    name = path.split("/")[0]
    return ToolFacts(id=tool_id(module_id), name=first.name if first else name,
                     description=(first.description if first else None) or detail.row.name,
                     homepage=first.homepage if first else None)


def _record(proposal: Proposal, placed: list[tuple[str, str]], opened_by: str,
            confirmed_by: str | None = None) -> Record:
    many = len(proposal.pieces) > 1
    decided = [
        Decided(item=f"{ref}:{item.key}" if many else item.key,
                drafted_by=item.revisions[0].actor.value,
                decided_by=next((r.by for r in reversed(item.revisions)
                                 if r.actor is Actor.PERSON and r.by), "—"))
        for ref in proposal.pieces
        for item in proposal.drafts[str(ref)].items.values()
        if item.status is Status.APPROVED]
    tests = [(r.name, r.run_id or "") for r in testing.latest(proposal.id)]
    label, version = placed[0]
    return Record(module_id=label, version=version, digest=proposal.assembly or "",
                  opened_by=opened_by, decided=decided, tests=tests,
                  own_data_checked_by=confirmed_by)


async def approve(proposal_id: str, by: str) -> None:
    """A person's click to merge: refused unless CI read green, then the worker merges."""
    with db.transaction() as session:
        pull = _open_row(session, proposal_id)
        if store.load(proposal_id).state is not State.IN_REVIEW or pull is None:
            raise Refused(coded("MF0506", "no pull request of this proposal is waiting"))
        if pull.checks != "green":
            raise Refused(coded("MF0518", pull.says or f"registry CI is {pull.checks}"))
        pull.approved_by = by
    await _queue("merge_forge_tool", proposal_id, by)


def merge(proposal_id: str, by: str) -> None:
    """Read the checks again and merge exactly that head. A refusal says why and stays in
    review."""
    with db.session_scope() as session:
        pull = _open_row(session, proposal_id)
        number = pull.number if pull else None
    if number is None:
        return
    try:
        github = publisher()
        if github is None:
            raise PublishUnavailable(NO_TOKEN)
        now = github.state(number)
        if now.state != "open" or now.checks != "green":
            raise PublishUnavailable(coded("MF0518", now.says or f"registry CI is {now.checks}"))
        github.merge(number, now.head)
    except PublishUnavailable as error:
        with db.session_scope() as session:
            _open_row(session, proposal_id).approved_by = None
        _fail(proposal_id, f"Not merged. {error}")
        return
    _ended(proposal_id, "merged", by)


def _ended(proposal_id: str, state: str, by: str = "github") -> None:
    """A pull request stopped being open: record it, and move the proposal if still in review."""
    with db.transaction() as session:
        pull = _open_row(session, proposal_id)
        if pull is None:  # the cron and a merge saw the same end
            return
        pull.state = state
        pull.merged_at = datetime.now(UTC) if state == "merged" else None
        number = pull.number
    try:
        if state == "merged":
            store.update(proposal_id, lambda p: p.merged(by=by))
        else:
            store.update(proposal_id, lambda p: p.unpublished(
                f"Pull request #{number} was closed without merging."))
    except Refused as error:  # it already moved on
        log.info("pull request #%s of %s ended after it moved: %s", number, proposal_id, error)


def poll() -> int:
    """Read every open pull request. Returns how many ended."""
    github = publisher()
    if github is None:
        return 0
    with db.session_scope() as session:
        rows = session.scalars(sa.select(ForgePullRequest).where(
            ForgePullRequest.state == "open")).all()
        session.expunge_all()
    ended = 0
    for row in rows:
        try:
            now = github.state(row.number)
        except PublishUnavailable as error:
            log.warning("could not read pull request #%s: %s", row.number, error)
            continue
        with db.session_scope() as session:
            stored = session.get(ForgePullRequest, row.id)
            stored.checks, stored.head, stored.says = now.checks, now.head, now.says
        if now.state != "open":
            _ended(row.proposal, now.state)
            ended += 1
    return ended
