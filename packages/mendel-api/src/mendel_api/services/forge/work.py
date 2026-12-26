"""**One work per kind** (forge plan for #524, slice 3): what assembling, testing and publishing
a proposal's pieces means for each kind, so the services ask the work and never branch on kind.

- `ToolWork`: an nf-core module's contract, written as a layer and proven over the registry,
  tested by runs on Wiener, placed under `tools/`.
- `MeasuringWork`: a codec, format or code measurer, its folder written from its items over the
  registry piece's own fixtures, checked like the registry's lint, proven on its golden examples in
  the inspection's sandboxed process, and placed under `measurers/`, its patch version bumped when
  its files changed.
"""

import logging
import re
import shutil
from pathlib import Path, PurePosixPath
from typing import Protocol

from comeni_core import yaml_strict
from comeni_core.diagnostics import coded
from mendel_forge.pieces import KINDS, KindName, MeasuringKind, PieceRef, kind_of
from mendel_forge.pieces.checks import check
from mendel_forge.proposals.draft import Actor, Command, Move, Piece, Refused, Status
from mendel_forge.proposals.proposal import Proposal
from mendel_forge.publishing import fragment
from mendel_forge.workshop.proofs import PROOFS

from mendel_api.services.forge import proposals, store
from mendel_api.settings import active_registry

log = logging.getLogger(__name__)


class Work(Protocol):
    needs_wiener: bool

    def refs(self, proposal: Proposal) -> list[PieceRef]: ...

    def write(self, proposal: Proposal, out: Path, *, stamped: bool) -> None: ...

    def check_value(self, proposal: Proposal, ref: PieceRef, command: Command) -> None: ...

    def assemble(self, proposal: Proposal, out: Path) -> tuple[list[str], Piece | None]: ...

    def test(self, proposal_id: str) -> None: ...

    def publish(self, proposal: Proposal, out: Path, checkout: Path,
                verb: str) -> list[tuple[str, str]]: ...


class ToolWork:
    needs_wiener = True

    def refs(self, proposal: Proposal) -> list[PieceRef]:
        return [p for p in proposal.pieces if kind_of(p.kind).work == "tool"]

    def check_value(self, proposal: Proposal, ref: PieceRef, command: Command) -> None:
        """A person's value passes the checks the AI's does: its shape, then the module."""
        proposals.check_person_value(proposal, ref, command)

    def write(self, proposal: Proposal, out: Path, *, stamped: bool) -> None:
        if self.refs(proposal):
            proposals.write_tools(proposal, out, stamped=stamped)

    def assemble(self, proposal: Proposal, out: Path) -> tuple[list[str], Piece | None]:
        return proposals.assemble_tools(proposal, out) if self.refs(proposal) else ([], None)

    def test(self, proposal_id: str) -> None:
        from mendel_api.services.forge import testing

        testing.submit_tools(proposal_id)

    def publish(self, proposal: Proposal, out: Path, checkout: Path,
                verb: str) -> list[tuple[str, str]]:
        from mendel_api.services.forge import publishing

        return publishing.place_tools(proposal, out, checkout, verb)


_VERSION = re.compile(r"^version:\s*(\d+)\.(\d+)\.(\d+)\s*$", re.MULTILINE)


def _snapshot(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*"))
            if p.is_file() and not p.is_symlink() and "__pycache__" not in p.parts}


class MeasuringWork:
    needs_wiener = False

    def refs(self, proposal: Proposal) -> list[PieceRef]:
        return [p for p in proposal.pieces if kind_of(p.kind).work == "measuring"]

    def check_value(self, proposal: Proposal, ref: PieceRef, command: Command) -> None:
        """A person's declaration must load as its kind's spec; code is held to the rules when
        the piece is assembled."""
        if command.item != "declaration" or command.value is None:
            return
        kind: MeasuringKind = kind_of(ref.kind)
        try:
            data = yaml_strict.loads(str(command.value)) or {}
            data.pop("declares", None)
            kind.spec_model.model_validate(data)
        except Exception as error:  # noqa: BLE001 — refused in the person's words
            raise Refused(coded("MF0507", f"the declaration does not load: "
                                          f"{str(error).splitlines()[0]}")) from None

    @staticmethod
    def _place(ref: PieceRef):
        return kind_of(ref.kind).place(ref)

    def write(self, proposal: Proposal, out: Path, *, stamped: bool) -> None:
        """Each piece's folder: the registry piece's files that are not items (its fixture
        samples), then its items' files over them."""
        for ref in self.refs(proposal):
            kind: MeasuringKind = kind_of(ref.kind)
            target = out / self._place(ref)
            held = active_registry() / self._place(ref)
            if held.is_dir():
                for relative, content in _snapshot(held).items():
                    if kind._key(PurePosixPath(relative)) is None:
                        (target / relative).parent.mkdir(parents=True, exist_ok=True)
                        (target / relative).write_bytes(content)
            for relative, content in kind.files(proposal.drafts[str(ref)].values()).items():
                (target / relative).parent.mkdir(parents=True, exist_ok=True)
                (target / relative).write_bytes(content)
            from mendel_api.services.forge import samples

            for row in samples.rows(proposal.id):
                if row.origin == "public":  # a person's own file is never written
                    fixture = target / "piece" / "fixtures" / row.case / row.name
                    fixture.parent.mkdir(parents=True, exist_ok=True)
                    fixture.write_bytes(samples.read(row))

    def assemble(self, proposal: Proposal, out: Path) -> tuple[list[str], Piece | None]:
        self.write(proposal, out, stamped=False)
        problems = []
        for ref in self.refs(proposal):
            place = self._place(ref)
            files = {f"{place}/{rel}": content
                     for rel, content in _snapshot(out / place).items()}
            problems += [f"{ref}: {p.where.removeprefix(f'{place}/')}: {p.says}"
                         for p in check(ref, files, strict=True)]
        return problems, None

    def test(self, proposal_id: str) -> None:
        """Its golden examples, here and now: the proof runs in the inspection's own sandboxed
        process, so nothing needs Wiener."""
        proposal = store.load(proposal_id)
        out = proposals.draft_dir(proposal_id)
        digest = proposals.assembly_digest(out)
        unread = self.unreviewed(proposal)
        if unread:
            says = ("a person must approve its code before it runs: " + ", ".join(unread))
            store.update(proposal_id, lambda p: p.tested(digest, passed=False, says=says))
            return
        from mendel_api.services.forge import samples

        problems = [p for ref in self.refs(proposal)
                    for p in PROOFS[ref.kind].prove(ref, out / self._place(ref), active_registry())]
        for row in samples.rows(proposal_id):
            if row.origin != "person":
                continue
            label = f"your file {row.digest[:12]}"
            try:
                data = samples.read(row, samples.PROOF_BYTES)
            except Refused as error:  # its own words never name the file
                problems.append(_said(str(error)))
                continue
            problems += [p for ref in self.refs(proposal)
                         for p in PROOFS[ref.kind].prove_on(ref, out / self._place(ref),
                                                            active_registry(), label, data)]
        says = "; ".join(p.says for p in problems) or None
        store.update(proposal_id, lambda p: p.tested(digest, passed=not problems, says=says))

    def unreviewed(self, proposal: Proposal) -> list[str]:
        """Code items no person has approved and the registry does not already hold: **never run
        on the server**. The registry's own code was reviewed when it merged."""
        found = []
        for ref in self.refs(proposal):
            held = proposals.held_values(ref)
            for key, item in sorted(proposal.drafts[str(ref)].items.items()):
                if key.startswith("code:") and item.status is not Status.APPROVED \
                        and item.value != held.get(key):
                    found.append(f"{ref} {key}")
        return found

    def publish(self, proposal: Proposal, out: Path, checkout: Path,
                verb: str) -> list[tuple[str, str]]:
        placed = []
        for ref in self.refs(proposal):
            kind: MeasuringKind = kind_of(ref.kind)
            source, target = out / self._place(ref), checkout / self._place(ref)
            before = _snapshot(target) if target.is_dir() else None
            based = active_registry() / self._place(ref)
            if before is not None and before != (_snapshot(based) if based.is_dir() else None):
                raise ValueError(coded("MF0517", f"the registry changed {ref} since it was "
                                                 "drafted: draft it again from the registry"))
            shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
            declaration = target / f"{kind.declares}.yml"
            text = declaration.read_text()
            found = _VERSION.search(text)
            if found is None:
                raise ValueError(coded("MF0517", f"{ref}: its declaration has no version"))
            version = ".".join(found.groups())
            if before is not None and before != _snapshot(target):
                held = _VERSION.search(before.get(f"{kind.declares}.yml", b"").decode())
                if held is not None and held.groups() == found.groups():
                    major, minor, patch = found.groups()
                    version = f"{major}.{minor}.{int(patch) + 1}"
                    declaration.write_text(_VERSION.sub(f"version: {version}", text, count=1))
                elif held is not None and tuple(map(int, found.groups())) < tuple(
                        map(int, held.groups())):
                    raise ValueError(coded("MF0517", f"{ref} would go back from "
                                                     f"{'.'.join(held.groups())} to {version}"))
            fragment(checkout, f"measurers/{kind.folder}/{ref.id}", version,
                     f"{verb}, forged in Comeni.")
            placed.append((str(ref), version))
        return placed


def _said(says: str):
    from mendel_forge.pieces.checks import _problem

    return _problem("", says, code="MF0540")


def record(proposal_id: str) -> Proposal:
    """Each public case with no expected report gets one, from a run of the assembled piece:
    proposed as the registry's, for a person to read. Unreviewed code is never run."""
    proposal = store.load(proposal_id)
    if proposal.assembly is None:
        raise Refused(coded("MF0506", "assemble it first: a report is recorded from the "
                                      "assembled piece"))
    unread = MEASURING.unreviewed(proposal)
    if unread:
        raise Refused(coded("MF0506", "a person must approve its code before it runs: "
                                      + ", ".join(unread)))
    out = proposals.draft_dir(proposal_id)
    for ref in MEASURING.refs(proposal):
        folder = out / MeasuringWork._place(ref)
        written, refused = PROOFS[ref.kind].record_missing(ref, folder, active_registry())
        if refused:
            raise Refused(coded("MF0540", "; ".join(p.says for p in refused)))
        for path in written:
            case = Path(path).parent.name
            proposals.change(proposal_id, str(ref), Command(
                move=Move.DRAFT, actor=Actor.REGISTRY, item=f"expected:{case}",
                value=(folder / path).read_text(), because=RECORDED))
    return store.load(proposal_id)


RECORDED = "recorded from a run: check it says what the file holds"


TOOL = ToolWork()
MEASURING = MeasuringWork()
WORK: dict[KindName, Work] = {name: {"tool": TOOL, "measuring": MEASURING}[kind.work]
                              for name, kind in KINDS.items()}
"""Each kind's work, from what the kind says it takes (`PieceKind.work`)."""


def works_of(proposal: Proposal) -> list[Work]:
    """Each distinct work the proposal's pieces need, in a fixed order."""
    found: list[Work] = []
    for ref in sorted(proposal.pieces, key=lambda p: (p.kind.value, p.id)):
        work = WORK.get(ref.kind)
        if work is None:
            raise ValueError(coded("MF0538", f"the forge has no work for {ref.kind.value}s yet"))
        if work not in found:
            found.append(work)
    return found
