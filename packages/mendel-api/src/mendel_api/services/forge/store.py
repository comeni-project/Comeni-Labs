"""Proposals in Postgres: rows in, a `Proposal` out, and back.

**Only what changed is written**: new revisions, items whose status or revision moved, the
proposal's own columns, and the events the domain returned. The unique `(proposal, ref, item,
n)` is the last word on a race: two decisions against one revision cannot both land; the loser
is refused (`MF0506`) and nothing it wrote is kept.
"""

from collections.abc import Callable
from datetime import UTC, datetime

import sqlalchemy as sa
from comeni_core.diagnostics import coded
from mendel_forge.pieces import PieceRef
from mendel_forge.proposals.draft import ContractDraft, Item, Refused, Revision
from mendel_forge.proposals.policy import OpenProposal
from mendel_forge.proposals.proposal import (
    OPEN,
    Proposal,
    ProposalEvent,
    TestOutcome,
    Update,
)
from pydantic import BaseModel, TypeAdapter
from sqlalchemy.exc import IntegrityError

from mendel_api import db
from mendel_api.models import (
    ForgeProposal,
    ForgeProposalDependency,
    ForgeProposalEvent,
    ForgeProposalItem,
    ForgeProposalPiece,
    ForgeProposalRevision,
    ForgePullRequest,
)

REASON: TypeAdapter = TypeAdapter(Proposal.model_fields["reason"].annotation)


class ProposalSummary(BaseModel):
    """One row of the dashboard."""

    id: str
    subject: str
    pieces: list[str]
    """Each piece's ref, `<kind>:<id>`."""
    reason: str
    state: str
    waiting: int
    """Items still waiting for a person, across the proposal's pieces."""
    tests: bool | None
    """Whether the current assembly's tests passed; `None` when there are none."""
    failure: str | None
    opened_at: datetime


def lock(session, proposal_id: str) -> ForgeProposal:
    found = session.execute(sa.select(ForgeProposal).where(ForgeProposal.id == proposal_id)
                            .with_for_update()).scalar_one_or_none()
    if found is None:
        raise KeyError(proposal_id)
    return found


def load(proposal_id: str) -> Proposal:
    with db.session_scope() as session:
        row = session.get(ForgeProposal, proposal_id)
        if row is None:
            raise KeyError(proposal_id)
        refs = [m.ref for m in session.scalars(
            sa.select(ForgeProposalPiece).where(ForgeProposalPiece.proposal == proposal_id)
            .order_by(ForgeProposalPiece.position))]
        items = session.scalars(sa.select(ForgeProposalItem)
                                .where(ForgeProposalItem.proposal == proposal_id)).all()
        revisions = session.scalars(
            sa.select(ForgeProposalRevision).where(ForgeProposalRevision.proposal == proposal_id)
            .order_by(ForgeProposalRevision.ref, ForgeProposalRevision.item,
                      ForgeProposalRevision.n)).all()
        by_item: dict[tuple[str, str], list[Revision]] = {}
        for r in revisions:
            by_item.setdefault((r.ref, r.item), []).append(Revision(
                n=r.n, move=r.move, actor=r.actor, value=r.value, because=r.because,
                invocation=r.invocation, by=r.by))
        pieces = tuple(PieceRef.parse(ref) for ref in refs)
        drafts = {str(p): ContractDraft(kind=p.kind.value, items={
            i.item: Item(key=i.item, piece=i.piece, status=i.status,
                         revisions=tuple(by_item.get((str(p), i.item), ())))
            for i in items if i.ref == str(p)}) for p in pieces}
        return Proposal(
            id=row.id, subject=row.subject, pieces=pieces, reason=REASON.validate_python(
                row.reason), state=row.state, drafts=drafts, assembly=row.assembly,
            tests=TestOutcome.model_validate(row.tests) if row.tests else None,
            failure=row.failure, pull_request=_pull_request(session, proposal_id),
            depends_on=_depends_on(session, proposal_id), opened_by=row.opened_by,
            opened_at=row.opened_at)


def _pull_request(session, proposal_id: str) -> int | None:
    """The proposal's pull request: its newest one not closed, from `forge_pull_request`, the one
    record of it. A closed one sent the proposal back to review."""
    return session.scalar(
        sa.select(ForgePullRequest.number)
        .where(ForgePullRequest.proposal == proposal_id, ForgePullRequest.state != "closed")
        .order_by(ForgePullRequest.opened_at.desc(), ForgePullRequest.id.desc()).limit(1))


def _depends_on(session, proposal_id: str) -> tuple[str, ...]:
    return tuple(session.scalars(
        sa.select(ForgeProposalDependency.depends_on)
        .where(ForgeProposalDependency.proposal == proposal_id)
        .order_by(ForgeProposalDependency.position)))


def save(before: Proposal | None, after: Proposal, events: list[ProposalEvent]) -> None:
    """Write what `after` changed since `before` (`None`: it is new). `Refused` (`MF0506`) when
    another change landed on the same revision first."""
    try:
        with db.session_scope() as session:
            _write(session, before, after, events)
    except IntegrityError as error:
        # A missing proposal it waits for is not a race: said as itself.
        if "forge_proposal_dependency" in str(error.orig):
            raise Refused(coded("MF0544", "it waits for a proposal that does not exist: "
                                          + ", ".join(after.depends_on))) from error
        raise Refused(coded("MF0506", "the proposal changed while you decided: reload and "
                                      "decide again")) from error


def _write(session, before: Proposal | None, after: Proposal,
           events: list[ProposalEvent]) -> None:
    now = datetime.now(UTC)
    columns = {"subject": after.subject, "reason": after.reason.model_dump(mode="json"),
               "state": after.state.value, "assembly": after.assembly,
               "tests": after.tests.model_dump(mode="json") if after.tests else None,
               "failure": after.failure}
    if before is None:
        session.add(ForgeProposal(id=after.id, opened_by=after.opened_by,
                                  opened_at=after.opened_at, row_version=1, **columns))
        session.flush()
        for position, piece in enumerate(after.pieces):
            session.add(ForgeProposalPiece(proposal=after.id, ref=str(piece), position=position))
        for position, other in enumerate(after.depends_on):
            session.add(ForgeProposalDependency(proposal=after.id, depends_on=other,
                                                position=position))
    else:
        row = session.get(ForgeProposal, after.id)
        for key, value in columns.items():
            setattr(row, key, value)
        row.row_version += 1
    for ref, draft in after.drafts.items():
        old = before.drafts.get(ref, ContractDraft()) if before else ContractDraft()
        for key, item in sorted(draft.items.items()):
            was = old.items.get(key)
            known_n = was.current.n if was else 0
            for revision in item.revisions:
                if revision.n > known_n:
                    session.add(ForgeProposalRevision(
                        proposal=after.id, ref=ref, item=key, n=revision.n,
                        piece=item.piece, move=revision.move, actor=revision.actor,
                        value=revision.value, because=revision.because,
                        invocation=revision.invocation, by=revision.by, at=now))
            if was is None or was.status is not item.status or known_n != item.current.n:
                session.merge(ForgeProposalItem(proposal=after.id, ref=ref, item=key,
                                                piece=item.piece, status=item.status,
                                                current_n=item.current.n))
    if events:
        last = session.scalar(sa.select(sa.func.max(ForgeProposalEvent.seq))
                              .where(ForgeProposalEvent.proposal == after.id))
        seq = -1 if last is None else last
        for event in events:
            seq += 1
            session.add(ForgeProposalEvent(proposal=after.id, seq=seq, kind=event.kind.value,
                                           data=event.data, by=event.by, at=now))
    session.flush()


def update(proposal_id: str,
           step: Callable[[Proposal], tuple[Proposal, list[ProposalEvent]]]) -> Proposal:
    """One method of the proposal, under its row's lock: loaded, moved, saved."""
    try:
        with db.transaction() as session:
            lock(session, proposal_id)
            before = load(proposal_id)
            after, events = step(before)
            _write(session, before, after, events)
    except IntegrityError as error:
        raise Refused(coded("MF0506", "the proposal changed while you decided: reload and "
                                      "decide again")) from error
    return after


def events(proposal_id: str) -> list[ProposalEvent]:
    with db.session_scope() as session:
        return [ProposalEvent(kind=r.kind, data=r.data or {}, by=r.by) for r in session.scalars(
            sa.select(ForgeProposalEvent).where(ForgeProposalEvent.proposal == proposal_id)
            .order_by(ForgeProposalEvent.seq))]


def summaries() -> list[ProposalSummary]:
    """Every proposal, newest first, as the dashboard lists them."""
    with db.session_scope() as session:
        ids = session.scalars(sa.select(ForgeProposal.id)
                              .order_by(ForgeProposal.opened_at.desc(), ForgeProposal.id)).all()
    out = []
    for proposal_id in ids:
        p = load(proposal_id)
        out.append(ProposalSummary(
            id=p.id, subject=p.subject, pieces=[str(x) for x in p.pieces],
            reason=p.reason.kind, state=p.state,
            waiting=sum(len(d.unresolved()) for d in p.drafts.values()),
            tests=p.tests.passed if p.tests and p.tests.digest == p.assembly else None,
            failure=p.failure, opened_at=p.opened_at))
    return out


def open_proposals() -> list[OpenProposal]:
    """The proposals the update policy counts: open ones, with the changes each carries."""
    with db.session_scope() as session:
        rows = session.scalars(sa.select(ForgeProposal).where(
            ForgeProposal.state.in_([s.value for s in OPEN]))
            .order_by(ForgeProposal.id)).all()
        found = [(r.id, r.subject, r.state, r.reason) for r in rows]
    return [OpenProposal(id=i, tool=t, state=s, changes=(
        REASON.validate_python(reason).changes
        if isinstance(REASON.validate_python(reason), Update) else ()))
        for i, t, s, reason in found]
