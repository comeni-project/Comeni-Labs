"""What can be done to a proposal: each use case loads it under its lock, calls one method of the
domain's `Proposal`, and saves what changed (`store.update`). No rule lives here.

**Modules come from nf-core**: it is the only source that ships a module to adapt (pegi3s lists
images, `MF0533`), so a tool proposal's pieces are nf-core paths as `tool:` refs
(`tool:star/align`).

**The assembly digest leaves out who approved** (plan ruling, slice 2a). A proposal is assembled
and tested on the AI's values before anyone decides; publishing stamps the contract's
`provenance` with the approver. The digest a test run records is taken with `provenance`
normalised, so a stamp is the only thing it may differ in.
"""

import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from comeni_core import yaml_strict
from comeni_core.declared.contract import Provenance
from comeni_core.diagnostics import coded
from comeni_vendor.ops import PREFIX, REPOS, SOURCE_LICENCE
from mendel_compiler.modulespec import ModuleSpec
from mendel_forge.pieces import KindName, PieceRef, kind_of
from mendel_forge.proposals.assemble import ModuleOrigin, prove, write_layer
from mendel_forge.proposals.draft import Actor, Command, ContractDraft, Move, Piece, Refused
from mendel_forge.proposals.policy import Open
from mendel_forge.proposals.proposal import Import, Proposal, Recreate, Update
from mendel_forge.proposals.validate import check_items, known, unproven
from mendel_forge.proposals.values import items_of, validate_value, value_problems
from mendel_forge.source import SHIPS_MODULE
from pydantic import JsonValue, ValidationError

from mendel_api.services import catalogue, registry
from mendel_api.services.forge import store
from mendel_api.settings import active_registry, settings

log = logging.getLogger(__name__)

SOURCE = "nf-core"
FROM_REGISTRY = "the registry's current contract"


def module_folder(path: str) -> Path:
    """The module's files in the catalogue's clone, at the last good sync's commit."""
    return settings.forge_cache / "nf-core-modules" / PREFIX[SOURCE] / path


def draft_dir(proposal_id: str) -> Path:
    return settings.forge_cache / "proposals" / proposal_id


def _now() -> datetime:
    return datetime.now(UTC)


def _new_id() -> str:
    return uuid.uuid4().hex


def _tool_of(path: str) -> str:
    return path.split("/", 1)[0]


def tool_ref(path: str) -> PieceRef:
    """The piece an nf-core module is: `tool:<path>`."""
    return PieceRef(kind=KindName.TOOL, id=path)


def module_paths(proposal: Proposal) -> tuple[str, ...]:
    """The nf-core module of each tool piece, in the proposal's order."""
    return tuple(p.id for p in proposal.pieces if kind_of(p.kind).work == "tool")


def draft_of(proposal: Proposal, path: str) -> ContractDraft:
    return proposal.drafts[str(tool_ref(path))]


def _held_contract(path: str):
    """The registry's contract for the nf-core module at `path`, or `None`."""
    key = f"{SOURCE}/{path}"
    return next((c for c in sorted(registry.stack().registry.all(), key=lambda c: c.id)
                 if c.id.split("@", 1)[0] == key), None)


def registry_values(path: str) -> dict[str, JsonValue]:
    """The registry's current contract for the module, as draft items; empty when it has none."""
    contract = _held_contract(path)
    return dict(sorted(items_of(contract).items())) if contract else {}


def _seeded(paths: tuple[str, ...]) -> dict[str, ContractDraft]:
    """Each module's draft, starting from the registry's contract as the registry's proposals."""
    drafts = {}
    for path in paths:
        draft = ContractDraft()
        for key, value in registry_values(path).items():
            draft = draft.apply(Command(move=Move.DRAFT, actor=Actor.REGISTRY, item=key,
                                        value=value, because=FROM_REGISTRY))
        drafts[str(tool_ref(path))] = draft
    return drafts


def _opened(proposal: Proposal, events) -> Proposal:
    store.save(None, proposal, events)
    return proposal


def open_import(source: str, path: str, by: str) -> Proposal:
    """A module the registry does not hold yet, to draft from nothing."""
    catalogue.read_module(source, path)  # KeyError → MF0503 at the route
    if source not in SHIPS_MODULE:
        raise Refused(coded("MF0533", f"{source} ships no Nextflow module to adapt"))
    return _opened(*Proposal.open(_new_id(), _tool_of(path), (tool_ref(path),), Import(), by=by,
                                  at=_now()))


def open_recreate(path: str, by: str) -> Proposal:
    """A module the registry holds, drafted again from its current contract."""
    if _held_contract(path) is None:
        raise KeyError(path)
    return _opened(*Proposal.open(_new_id(), _tool_of(path), (tool_ref(path),), Recreate(), by=by,
                                  at=_now(), drafts=_seeded((path,))))


def _measuring(ref: PieceRef):
    from mendel_forge.pieces import MeasuringKind

    kind = kind_of(ref.kind)
    if not isinstance(kind, MeasuringKind):
        raise Refused(coded("MF0538", f"a {ref.kind.value} is not a measuring piece"))
    return kind


def piece_folder(ref: PieceRef) -> Path:
    """The registry's own folder for a measuring piece."""
    return active_registry() / _measuring(ref).place(ref)


def piece_values(ref: PieceRef) -> dict[str, JsonValue]:
    """The registry's current files of a measuring piece, as its items; empty when it has none."""
    folder = piece_folder(ref)
    if not folder.is_dir():
        return {}
    files = {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*"))
             if p.is_file() and not p.is_symlink() and "__pycache__" not in p.parts}
    return dict(sorted(_measuring(ref).items(files).items()))


def held_values(ref: PieceRef) -> dict[str, JsonValue]:
    """What the registry holds for a piece, as items: a tool's contract, a measuring piece's
    files."""
    return registry_values(ref.id) if kind_of(ref.kind).work == "tool" else piece_values(ref)


def open_recreate_piece(ref: PieceRef, by: str) -> Proposal:
    """A measuring piece the registry holds, drafted again from its own files."""
    values = piece_values(ref)
    if not values:
        raise KeyError(str(ref))
    draft = ContractDraft(kind=ref.kind.value)
    for key, value in values.items():
        draft = draft.apply(Command(move=Move.DRAFT, actor=Actor.REGISTRY, item=key,
                                    value=value, because=FROM_REGISTRY))
    return _opened(*Proposal.open(_new_id(), ref.id, (ref,), Recreate(), by=by, at=_now(),
                                  drafts={str(ref): draft}))


SCAFFOLDED = "generated from the declaration: write its TODO slots"


def open_new_piece(ref: PieceRef, by: str, *, spec: dict | None = None,
                   items: dict[str, str] | None = None, as_person: bool = False) -> Proposal:
    """A measuring piece the registry does not hold, from its spec (the scaffold's files, the
    declaration the person's and the rest proposed) or from its files (`items`, all written by
    the person: `comeni-forge propose`). Only `as_person` writes as a person: from anyone else
    (an MCP client) the declaration and files are proposed as the AI's, for a person to decide.
    `Refused` (`MF0506`) when the registry holds it."""
    kind = _measuring(ref)
    if piece_values(ref):
        raise Refused(coded("MF0506", f"the registry holds {ref}: draft it again instead"))
    draft = ContractDraft(kind=ref.kind.value)
    if items is not None:
        for key, value in sorted(items.items()):
            draft = draft.apply(
                Command(move=Move.WRITE, actor=Actor.PERSON, item=key, value=value, by=by)
                if as_person else Command(move=Move.DRAFT, actor=Actor.AI, item=key,
                                          value=value, because=f"opened by {by}"))
    else:
        try:
            model = kind.spec_model.model_validate(
                {"entry": f"piece/{ref.id}.py", **(spec or {}), "id": ref.id})
        except (ValidationError, ValueError) as error:
            raise Refused(coded("MF0539", f"the spec does not load: {error}")) from None
        root = str(kind.place(ref))
        files = {str(PurePosixPath(p).relative_to(root)): c
                 for p, c in kind.scaffold(model).items()}
        for key, value in sorted(kind.items(files).items()):
            person = key == "declaration" and as_person
            if key == "declaration" and not as_person:
                draft = draft.apply(Command(move=Move.DRAFT, actor=Actor.AI, item=key,
                                            value=value, because=f"the spec {by} gave"))
                continue
            draft = draft.apply(Command(
                move=Move.WRITE if person else Move.DRAFT,
                actor=Actor.PERSON if person else Actor.REGISTRY, item=key, value=value,
                because=None if person else SCAFFOLDED, by=by if person else None))
    return _opened(*Proposal.open(_new_id(), ref.id, (ref,), Import(), by=by, at=_now(),
                                  drafts={str(ref): draft}))


def open_any(reason: str, piece: str, by: str, *, path: str | None = None,
             source: str = "nf-core", id: str | None = None, spec: dict | None = None,
             items: dict[str, str] | None = None, as_person: bool = False) -> Proposal:
    """**One way in**, for the route and MCP alike: a tool by its nf-core `path`, any other kind
    by its `id` (and its `spec` or `items` when new). `Refused` (`MF0538`) for a kind the forge
    does not draft."""
    kind = kind_of(piece)
    if kind.work == "tool":
        if not path:
            raise Refused(coded("MF0506", "a tool is opened by its nf-core path: star/align"))
        return open_recreate(path, by) if reason == "recreate" else open_import(source, path,
                                                                               by)
    if not id:
        raise Refused(coded("MF0506", f"a {piece} is opened by its id"))
    ref = PieceRef(kind=kind.name, id=id)
    kind.place(ref)  # an id that is not a folder name is refused before anything reads it
    if reason == "recreate":
        return open_recreate_piece(ref, by)
    return open_new_piece(ref, by, spec=spec, items=items, as_person=as_person)


def record(proposal_id: str) -> Proposal:
    """A measuring piece's public cases with no expected report get one, to be read."""
    from mendel_api.services.forge.work import record as recorded

    return recorded(proposal_id)


def open_update(found: Open, by: str = "forge") -> Proposal:
    """What the update policy opened: every changed module of one tool, seeded from the
    registry; the agent revises only what the upstream change affects."""
    paths = tuple(c.module for c in found.change.changes)
    return _opened(*Proposal.open(_new_id(), found.tool, tuple(map(tool_ref, paths)),
                                  found.change, by=by, at=_now(), drafts=_seeded(paths)))


def check_person_value(proposal: Proposal, piece: PieceRef, command: Command) -> None:
    """A value a person writes passes the same checks as the AI's: its shape, then the module."""
    try:
        validate_value(command.item, command.value)
    except (ValidationError, KeyError) as error:
        raise Refused(coded("MF0507", "; ".join(value_problems(command.item, error)))) \
            from None
    if command.item.endswith(":none"):
        return
    values = {**proposal.drafts[str(piece)].values(), command.item: command.value}
    problems = check_items(values, known(registry.stack()), _spec(piece.id))
    if problems:
        raise Refused(coded(problems[0].code, problems[0].says))


def _spec(path: str) -> ModuleSpec:
    return ModuleSpec.parse(module_folder(path) / "main.nf")


def change(proposal_id: str, piece: str, command: Command) -> Proposal:
    """An item proposed (the AI's) or decided (a person's), in one piece (`tool:star/align`).
    `Refused` (`MF0538`) when `piece` names no kind of piece."""
    ref = PieceRef.parse(piece)
    kind_of(ref.kind)

    def step(proposal: Proposal):
        if command.actor is Actor.PERSON and command.move in {Move.WRITE, Move.CHANGE} \
                and str(ref) in proposal.drafts:
            from mendel_api.services.forge.work import WORK

            WORK[ref.kind].check_value(proposal, ref, command)
        return proposal.change(ref, command)

    return store.update(proposal_id, step)


def drafted(proposal_id: str) -> Proposal:
    return store.update(proposal_id, lambda p: p.drafted())


def accept_unchanged(proposal_id: str, by: str) -> Proposal:
    def step(proposal: Proposal):
        return proposal.accept_unchanged({str(p): held_values(p) for p in proposal.pieces},
                                         by=by)

    return store.update(proposal_id, step)


def close(proposal_id: str, why: str, by: str) -> Proposal:
    return store.update(proposal_id, lambda p: p.close(why, by=by))


def rebase(proposal_id: str, change: Update) -> Proposal:
    """Upstream moved past an open update: each changed module's pieces re-open. Which pieces a
    change touches is not known from a commit alone, so every piece of a changed module
    re-opens, values kept; the agent then revises what the diff affects."""

    def step(proposal: Proposal):
        held = {c.module: c.upstream for c in getattr(proposal.reason, "changes", ())}
        touched = {str(tool_ref(c.module)): {p.value for p in Piece} for c in change.changes
                   if held.get(c.module) != c.upstream
                   and str(tool_ref(c.module)) in proposal.drafts}
        return proposal.rebase(change, touched)

    return store.update(proposal_id, step)


# --- Assembly ---------------------------------------------------------------------------------

def assembly_digest(folder: Path) -> str:
    """The draft layer's digest with each contract's `provenance` left out: sorted (path,
    sha256) pairs, as `forge_tests.digest`, but a contract is hashed without its stamp."""
    pairs = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        data = path.read_bytes()
        if path.name == "contract.yml":
            loaded = yaml_strict.loads(data.decode())
            loaded.pop("provenance", None)
            data = json.dumps(loaded, sort_keys=True).encode()
        pairs.append((str(path.relative_to(folder)), hashlib.sha256(data).hexdigest()))
    return hashlib.sha256(repr(pairs).encode()).hexdigest()


def _origin(path: str) -> ModuleOrigin:
    good = catalogue.last_good_sync()
    return ModuleOrigin(
        source_dir=module_folder(path), module_id=f"{SOURCE}/{path}", repo=REPOS[SOURCE],
        sha=good.commit if good and good.commit else "", licence=SOURCE_LICENCE[SOURCE],
        path=f"{PREFIX[SOURCE]}/{path}", data_commit=catalogue.test_data_commit() or "")


def _provenance(proposal: Proposal, stamped: bool) -> Provenance:
    """Who drafted and who approved. Unstamped (assembling to test) it names nobody yet."""
    deciders = sorted({r.by for d in proposal.drafts.values() for i in d.items.values()
                       for r in i.revisions if r.actor is Actor.PERSON and r.by})
    drafted_by = "ai" if any(r.actor is Actor.AI for d in proposal.drafts.values()
                             for i in d.items.values() for r in i.revisions) else "hand"
    return Provenance(source="forge", drafted_by=drafted_by,
                      approved_by=", ".join(deciders) if stamped and deciders else "pending",
                      approved_at=_now().date().isoformat() if stamped else "pending")


def write(proposal: Proposal, out: Path, *, stamped: bool = False) -> None:
    """Every piece's draft written into one layer at `out`, each by its kind's work."""
    from mendel_api.services.forge.work import works_of

    for work in works_of(proposal):
        work.write(proposal, out, stamped=stamped)


def write_tools(proposal: Proposal, out: Path, *, stamped: bool = False) -> list[Path]:
    """Every module's draft written into one layer at `out`. `ValueError` (`MF0511`) when a
    module's values cannot be written as they would load."""
    written: list[Path] = []
    base = active_registry()
    paths = module_paths(proposal)
    for path in paths:
        version = catalogue.read_module(SOURCE, path).row.tool_version
        module_out = (out if len(paths) == 1
                      else out.parent / f"{out.name}.{path.replace('/', '__')}")
        written += write_layer(draft_of(proposal, path).values(), f"{SOURCE}/{path}@{version}",
                               _provenance(proposal, stamped), _origin(path), base=base,
                               out=module_out)
        if module_out != out:
            _merge(module_out, out)
    return written


def _merge(part: Path, out: Path) -> None:
    """One module's layer folded into the proposal's: each module's files are its own, and a
    shared vocabulary file is the same content from every module that writes it."""
    import shutil

    for file in sorted(p for p in part.rglob("*") if p.is_file()):
        target = out / file.relative_to(part)
        if target.exists() and target.read_bytes() != file.read_bytes():
            raise ValueError(coded("MF0511", f"two modules write {target.relative_to(out)} "
                                             "differently"))
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, target)
    shutil.rmtree(part)


def _below(proposal: Proposal) -> list[Path]:
    return [draft_dir(other) for other in proposal.depends_on if draft_dir(other).is_dir()]


def _assembly_key(proposal_id: str) -> int:
    import hashlib

    return int.from_bytes(hashlib.sha256(f"forge_assembly:{proposal_id}".encode()).digest()[:8],
                          "big") >> 1


def assemble(proposal_id: str) -> Proposal:
    """One assembly of a proposal at a time (final review): two would write the same folder."""
    import sqlalchemy as sa

    from mendel_api.db import engine

    with engine.connect() as connection:
        key = {"k": _assembly_key(proposal_id)}
        if not connection.execute(sa.text("SELECT pg_try_advisory_lock(:k)"), key).scalar():
            raise Refused(coded("MF0506", "it is being assembled already: wait for that one"))
        try:
            return _assemble(proposal_id)
        finally:
            connection.execute(sa.text("SELECT pg_advisory_unlock(:k)"), key)


def assemble_tools(proposal: Proposal, out: Path) -> tuple[list[str], Piece | None]:
    """A tool proposal's layer written and proven over the registry (and the drafts it depends
    on): its problems, and the piece the draft is to blame for, if any."""
    problems: list[str] = []
    for path in module_paths(proposal):
        problems += [f"{path}: {p.says}" for p in unproven(draft_of(proposal, path).values())]
    if problems:
        return problems, Piece.MEASURERS
    try:
        write_tools(proposal, out)
        proof = prove(active_registry(), _below(proposal), out)
    except ValidationError as error:  # a contract the registry's model refuses
        return [str(error)], Piece.CONTRACT
    if not (proof.loaded and proof.conforms):
        return ([f"{p.code}: {p.says}" for p in proof.problems],
                Piece(proof.blames.value) if proof.blames else None)
    return [], None


def _assemble(proposal_id: str) -> Proposal:
    """Write the draft layer from the current values and prove it over the registry (and the
    drafts it depends on). Its digest, or its problems, are recorded on the proposal; a failure
    the draft is to blame for re-opens that piece in every module, values kept."""
    import shutil

    from mendel_api.services.forge.work import works_of

    proposal = store.load(proposal_id)
    out = draft_dir(proposal_id)
    problems: list[str] = []
    blames: Piece | None = None
    if out.exists():
        shutil.rmtree(out)
    for work in works_of(proposal):
        try:
            found, blamed = work.assemble(proposal, out)
        except Exception as error:  # noqa: BLE001 — recorded on the proposal, not raised
            log.warning("assembling %s failed: %r", proposal_id, error)
            found, blamed = [str(error) or repr(error)], None
        problems += found
        blames = blames or blamed
    digest = None if problems else assembly_digest(out)

    def step(current: Proposal):
        if current.drafts != proposal.drafts:
            # A value changed while this assembled (final review): its layer is of the old ones.
            return current.assembled(None, ["the values changed while it was assembling: "
                                            "assemble again"])
        after, events = current.assembled(digest, problems)
        if blames is not None:
            drafts = {m: d.reopen(blames, itself=True) for m, d in after.drafts.items()}
            after = after.model_copy(update={"drafts": drafts})
        return after, events

    return store.update(proposal_id, step)
