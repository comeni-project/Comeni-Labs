"""A measuring piece's real files (forge plan for #524, slice 4).

- **A public sample** (a test dataset, a file a person chose to publish) is kept by its fingerprint
  under `forge/samples/<proposal>/` and becomes a fixture of the piece.
- **A person's own file is read in place, never copied** (the operator's decision, 2026-12-13):
  recorded by its fingerprint and where it lies under a data root, which never leaves the server.
  Its start reaches the model only through the `forge_sample` door, and it is never a fixture.
"""

import hashlib
from datetime import UTC, datetime
from pathlib import Path

import sqlalchemy as sa
from comeni_core.diagnostics import coded
from mendel_forge.pieces import MeasuringKind, kind_of
from mendel_forge.pieces.files import Sample
from mendel_forge.proposals.draft import Refused
from pydantic import BaseModel

from mendel_api import db
from mendel_api.models import ForgeProposalSample
from mendel_api.services.data.roots import inside_roots
from mendel_api.services.forge import store
from mendel_api.settings import settings

HEAD_BYTES = 8 * 1024
HEAD_LINES = 200


class SampleView(BaseModel):
    """What a sample shows anyone: a public one by name, a person's by fingerprint only."""

    digest: str
    origin: str
    name: str | None = None
    case: str | None = None
    marked_by: str
    marked_at: datetime


def folder(proposal_id: str) -> Path:
    return settings.forge_cache / "samples" / proposal_id


def _measuring(proposal_id: str) -> None:
    proposal = store.load(proposal_id)
    if not any(isinstance(kind_of(p.kind), MeasuringKind) for p in proposal.pieces):
        raise Refused(coded("MF0542", "only a codec, format or code measurer is drafted from "
                                      "samples"))


def _record(row: ForgeProposalSample) -> SampleView:
    with db.transaction() as session:
        held = session.get(ForgeProposalSample, (row.proposal, row.digest))
        if held is None:
            session.add(row)
            held = row
        view = SampleView(digest=held.digest, origin=held.origin, name=held.name,
                          case=held.case, marked_by=held.marked_by, marked_at=held.marked_at)
    return view


MAX_PUBLIC = 16 * 2**20
"""The most a public sample may be: a fixture is a small file a test reads whole."""


def _public_host(host: str) -> None:
    """`Refused` (`MF0542`) unless every address `host` resolves to is a public one: the server
    never fetches from itself, its network or a cloud's metadata service."""
    import ipaddress
    import socket

    try:
        found = {info[4][0] for info in socket.getaddrinfo(host, 443)}
    except OSError:
        raise Refused(coded("MF0542", f"{host} could not be found")) from None
    for address in found:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
        if not ip.is_global:
            raise Refused(coded("MF0542", f"{host} is not a public address"))


def _download(url: str) -> bytes:
    """The bytes at `url`, no redirect followed, at most `MAX_PUBLIC`."""
    import httpx

    try:
        with httpx.Client(timeout=30, follow_redirects=False) as client, \
                client.stream("GET", url) as answer:
            if answer.is_redirect:
                raise Refused(coded("MF0542", "that address redirects: give the file's own "
                                              "address"))
            answer.raise_for_status()
            data = bytearray()
            for chunk in answer.iter_bytes():
                data += chunk
                if len(data) > MAX_PUBLIC:
                    raise Refused(coded("MF0542", "that file is larger than a sample may be "
                                                  "(16 MB)"))
    except httpx.HTTPError as error:
        raise Refused(coded("MF0542", f"it could not be fetched: {type(error).__name__}")) \
            from None
    return bytes(data)


def fetch(url: str) -> bytes:
    """A public file's bytes from its `https:` URL (nf-core's test-datasets, say). `Refused`
    (`MF0542`) for another scheme, a host that is not public, a redirect, a failed fetch or a
    file past `MAX_PUBLIC`."""
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise Refused(coded("MF0542", "a public sample is fetched from an https:// address"))
    _public_host(parts.hostname)
    return _download(url)


def add_public(proposal_id: str, name: str, data: bytes, by: str) -> SampleView:
    """A public file, kept by its fingerprint; it becomes a fixture case named for it."""
    _measuring(proposal_id)
    sample = Sample(name=Path(name).name, data=data, origin="public")
    digest = hashlib.sha256(data).hexdigest()
    target = folder(proposal_id) / digest
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return _record(ForgeProposalSample(
        proposal=proposal_id, digest=digest, origin="public", case=sample.case,
        name=sample.name, marked_by=by, marked_at=datetime.now(UTC)))


def mark_own(proposal_id: str, path: str, by: str) -> SampleView:
    """A person's own file, chosen by them: fingerprinted where it lies, never copied.
    `Refused` (`MF0542`) outside the configured data roots."""
    _measuring(proposal_id)
    try:
        resolved = inside_roots(path, settings.data_roots)
    except ValueError:
        raise Refused(coded("MF0542", "a file of your own is read where it lies, under a data "
                                      "folder this installation reads")) from None
    if not resolved.is_file():
        raise Refused(coded("MF0542", "that is not a file"))
    root = next(r.resolve() for r in settings.data_roots
                if resolved.is_relative_to(r.resolve()))
    try:
        digest = _digest(resolved)
    except OSError:
        raise Refused(coded("MF0542", "that file could not be read")) from None
    return _record(ForgeProposalSample(
        proposal=proposal_id, digest=digest, origin="person", root=str(root),
        relative=str(resolved.relative_to(root)), marked_by=by, marked_at=datetime.now(UTC)))


def rows(proposal_id: str) -> list[ForgeProposalSample]:
    with db.session_scope() as session:
        found = session.scalars(sa.select(ForgeProposalSample)
                                .where(ForgeProposalSample.proposal == proposal_id)
                                .order_by(ForgeProposalSample.marked_at,
                                          ForgeProposalSample.digest)).all()
        session.expunge_all()
    return list(found)


def listed(proposal_id: str) -> list[SampleView]:
    return [SampleView(digest=r.digest, origin=r.origin, name=r.name, case=r.case,
                       marked_by=r.marked_by, marked_at=r.marked_at) for r in rows(proposal_id)]


def read_own(proposal_id: str) -> bool:
    """Whether the proposal's conversation read the start of a person's own file. The model can
    copy what it read into an item, so publishing asks a person to confirm none of it is there.
    A read whose sample is no longer held counts as one: it cannot be shown to be public."""
    from mendel_api.agent import record
    from mendel_api.models import ForgeProposal

    with db.session_scope() as session:
        talk = session.scalar(sa.select(ForgeProposal.conversation_id)
                              .where(ForgeProposal.id == proposal_id))
    if talk is None:
        return False
    events = record.events(talk)
    read = {e["call_id"] for e in events
            if e["kind"] == "tool_result" and e["name"] == "read_sample" and e["ok"]}
    asked = [str(e["arguments"].get("digest", "")).removeprefix("sha256:").lower()
             for e in events if e["kind"] == "tool_call" and e["call_id"] in read]
    public = [r.digest for r in rows(proposal_id) if r.origin == "public"]
    return any(not any(d.startswith(a) for d in public) for a in asked if a)


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


PROOF_BYTES = 16 * 2**20
"""How much of a person's file its proof reads: its start, as the server inspects an upload's."""


def _own(row: ForgeProposalSample) -> Path:
    """Where a person's file lies, checked again under the data roots and against its
    fingerprint. **Its path is never said**: it may hold a sample's name."""
    gone = Refused(coded("MF0542", f"your file {row.digest[:12]} is no longer where you chose "
                                   "it: choose it again, and remove this one"))
    try:
        path = inside_roots(Path(row.root) / row.relative, settings.data_roots)
        digest = _digest(path)
    except (ValueError, OSError):
        raise gone from None
    if digest != row.digest:
        raise Refused(coded("MF0542", f"your file {row.digest[:12]} changed since you chose it: "
                                      "choose it again, and remove this one"))
    return path


def read(row: ForgeProposalSample, limit: int | None = None) -> bytes:
    """Its bytes (at most `limit`): a public one from where it is kept, a person's from where it
    lies, never read whole into memory beyond `limit`."""
    if row.origin == "public":
        return (folder(row.proposal) / row.digest).read_bytes()[:limit]
    with _own(row).open("rb") as stream:
        return stream.read(limit if limit is not None else -1)


def head(row: ForgeProposalSample) -> tuple[str, int]:
    """Its start as text, the first 8 KB or 200 lines, whichever is smaller, and its line count
    (counted streaming)."""
    start = read(row, HEAD_BYTES)
    lines = 0
    path = folder(row.proposal) / row.digest if row.origin == "public" else _own(row)
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            lines += block.count(b"\n")
    text = start.decode(errors="replace")
    return "".join(text.splitlines(True)[:HEAD_LINES]), lines


def remove(proposal_id: str, digest: str) -> None:
    """A sample taken off the proposal (a stale or wrong one). A public one's kept bytes go too;
    a person's file is untouched where it lies."""
    with db.transaction() as session:
        row = session.get(ForgeProposalSample, (proposal_id, digest))
        if row is None:
            raise KeyError(digest)
        public = row.origin == "public"
        session.delete(row)
    if public:
        (folder(proposal_id) / digest).unlink(missing_ok=True)
