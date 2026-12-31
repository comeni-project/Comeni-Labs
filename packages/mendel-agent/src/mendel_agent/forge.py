"""The forge's agent (forge plan, slice 3): a proposal's conversation, on the same core and
service as the builder's.

**The agent drafts; a person decides.** Its writes are proposals (the AI's, each with its reason),
an assembly and a test run. Accepting, changing, publishing, merging and closing are a person's
verbs: no tool here does them, and none is served over MCP. The model reads untrusted upstream
text (`main.nf`, commit messages), so nothing it is given can push to GitHub.

Every view a tool returns is declared at the `forge_agent` door (`comeni_core.egress.forge`): public
module files and diffs, the proposal's own items, the engine's checks. No lab data.
"""

import contextlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from comeni_ai.agent.describe import AgentDescription
from comeni_ai.agent.events import Compacted, Event, Said, Text, ToolReturned, TurnEnd
from comeni_ai.agent.tools import Tool, Toolset
from comeni_core.diagnostics import coded
from comeni_core.egress.forge import (
    AuthoringRole,
    ChecksView,
    DraftView,
    ForgeAgentRequest,
    ForgeFile,
    ForgeFinding,
    ForgeItemLine,
    ForgeSampleRequest,
    ForgeSampleToolResult,
    ForgeSampleView,
    ForgeToolResult,
    ForgeTurn,
    ModuleDiffView,
    ModuleFilesView,
    ProposalStateView,
    SampleHeadView,
)
from comeni_core.spell.marks import Mark as DataMark
from comeni_core.spell.marks import kinds_carrying
from mendel_api.authoring.types import AgentName
from mendel_api.db import session_scope
from mendel_api.models import ForgeProposal
from mendel_api.services import registry
from mendel_api.services.forge import proposals, store
from mendel_api.settings import settings
from mendel_compiler.modulespec import ModuleSpec
from mendel_forge.nfcore.history import NfCoreHistory
from mendel_forge.pieces import KINDS, KindName, PieceRef, kind_of
from mendel_forge.pieces.checks import check as piece_check
from mendel_forge.proposals.draft import Actor, Command, Move
from mendel_forge.proposals.proposal import Proposal
from mendel_forge.proposals.validate import check_items, known, unproven
from mendel_forge.source import SourceUnavailable
from pydantic import BaseModel, ConfigDict, Field, JsonValue
from sqlalchemy import select

from mendel_agent import families
from mendel_agent.kinds import AgentKind, Mark, register

WHO = "forge-agent"


@dataclass
class ForgeContext:
    proposal_id: str
    who: str
    call: Callable[[], str | None] = field(default=lambda: None, compare=False, repr=False)
    """The model call that asked for the tool running now, when a model did (`Subject`)."""


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Nothing(_Input):
    pass


class OneModule(_Input):
    module: str = Field(description="The piece: a tool's nf-core path (`star/align`) or a "
                                    "measuring piece's registry path "
                                    "(`measurers/formats/fasta`). Omit for all.", default="")


class ASample(_Input):
    digest: str = Field(description="The sample's fingerprint, or its first 12 characters or "
                                    "more. An unknown one is refused with the samples it has.")


class AModule(_Input):
    module: str = Field(description="The module's nf-core path, `star/align`.")


class Drafted(_Input):
    key: str = Field(description="The item key: `<piece>:<kind>[:<name>]`, e.g. "
                                 "`contract:input:reads`.")
    value: JsonValue = Field(description="The item's value, as its piece declares it.")
    because: str = Field(description="Why: what in the module or the registry says so.")


class ProposeItems(_Input):
    module: str = Field(description="The piece: a tool's nf-core path (`star/align`) or a "
                                    "measuring piece's registry path (`measurers/formats/fasta`).")
    items: list[Drafted] = Field(description="Every item to propose, in one call.")


def _json(value: JsonValue) -> str:
    """A value as the model reads it: text (a piece's code, its declaration) as itself, anything
    else as JSON."""
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, indent=1) if value is not None else ""


def _state(proposal: Proposal) -> ProposalStateView:
    return ProposalStateView(tool=proposal.subject, reason=proposal.reason.kind,
                             state=proposal.state.value,
                             modules=[_label(p) for p in proposal.pieces],
                             ready=proposal.ready(), failure=proposal.failure or "")


def _ref(module: str) -> PieceRef:
    """A tool's nf-core path, a measuring piece's registry path (`measurers/formats/fasta`) or
    any piece's ref (`format:fasta`), as a ref."""
    head = module.partition(":")[0]
    if ":" in module and head in KindName.__members__.values():
        return PieceRef.parse(module)
    parts = module.split("/")
    if len(parts) == 3 and parts[0] == "measurers":
        for kind in KINDS.values():
            if getattr(kind, "folder", None) == parts[1]:
                return PieceRef(kind=kind.name, id=parts[2])
    return proposals.tool_ref(module)


def _label(ref: PieceRef) -> str:
    """How the model names a piece: a tool by its nf-core path, any other by its registry path
    (`measurers/formats/fasta`): both are module keys the forge door already carries."""
    return ref.id if ref.kind is KindName.TOOL else str(kind_of(ref.kind).place(ref))


def _pieces(proposal: Proposal, module: str) -> list[PieceRef]:
    if not module:
        return list(proposal.pieces)
    ref = _ref(module)
    if str(ref) not in proposal.drafts:
        raise ValueError(coded("MF0535", f"this proposal does not hold {module!r}"))
    return [ref]


def _modules(proposal: Proposal, module: str) -> list[str]:
    """The tool pieces asked for, by nf-core path: what the module-reading tools serve."""
    refs = [r for r in _pieces(proposal, module) if r.kind is KindName.TOOL]
    if module and not refs:
        raise ValueError(coded("MF0535", f"{module!r} is not an nf-core module: read its draft"))
    return [r.id for r in refs]


def read_proposal(ctx: ForgeContext, given: Nothing) -> ProposalStateView:
    return _state(store.load(ctx.proposal_id))


def read_draft(ctx: ForgeContext, given: OneModule) -> DraftView:
    proposal = store.load(ctx.proposal_id)
    lines = []
    for ref in _pieces(proposal, given.module):
        held = proposals.held_values(ref)
        for key, item in sorted(proposal.drafts[str(ref)].items.items()):
            proposer = next((r for r in reversed(item.revisions) if r.actor is not Actor.PERSON),
                            item.current)
            lines.append(ForgeItemLine(module=_label(ref), key=key, status=item.status.value,
                                       value=_json(item.value), registry=_json(held.get(key)),
                                       because=proposer.because or ""))
    return DraftView(items=lines)


def _files(path: str, commit: str | None) -> list[ForgeFile]:
    if commit:
        history = NfCoreHistory(settings.forge_cache / "nf-core-modules")
        files = history.files_at(path, commit)
    else:
        folder = proposals.module_folder(path)
        files = {p.relative_to(folder).as_posix(): p.read_text(errors="replace")
                 for p in sorted(folder.rglob("*")) if p.is_file()}
    return [ForgeFile(path=name, text=text) for name, text in sorted(files.items())]


def read_module(ctx: ForgeContext, given: AModule) -> ModuleFilesView:
    """The module's files as upstream has them now (an update's newer commit)."""
    proposal = store.load(ctx.proposal_id)
    _modules(proposal, given.module)
    change = next((c for c in getattr(proposal.reason, "changes", ())
                   if c.module == given.module), None)
    try:
        files = _files(given.module, change.upstream if change else None)
    except SourceUnavailable:
        files = _files(given.module, None)
    return ModuleFilesView(module=given.module, files=files)


def read_diff(ctx: ForgeContext, given: AModule) -> ModuleDiffView:
    """What changed upstream in the module since the registry's commit: an update's only."""
    proposal = store.load(ctx.proposal_id)
    change = next((c for c in getattr(proposal.reason, "changes", ())
                   if c.module == given.module), None)
    if change is None:
        raise ValueError(coded("MF0535", f"{given.module!r} is not an update of this proposal"))
    diff = NfCoreHistory(settings.forge_cache / "nf-core-modules").diff(
        change.module, change.held, change.upstream)
    return ModuleDiffView(module=diff.module,
                          commits=[f"{c.sha[:8]} {c.subject}" for c in diff.commits],
                          files=[ForgeFile(path=f.path, text=f.unified) for f in diff.files])


def read_checks(ctx: ForgeContext, given: OneModule) -> ChecksView:
    """What the engine says about the draft's values now: the same checks a person's value
    passes, and what assembly would refuse."""
    proposal = store.load(ctx.proposal_id)
    findings = []
    seen = known(registry.stack())
    for ref in _pieces(proposal, given.module):
        values = proposal.drafts[str(ref)].values()
        if ref.kind is not KindName.TOOL:
            kind = kind_of(ref.kind)
            place = kind.place(ref)
            files = {f"{place}/{rel}": c for rel, c in kind.files(values).items()}
            findings += [ForgeFinding(item=_label(ref), code=p.code,
                                      says=f"{p.where.removeprefix(f'{place}/')}: {p.says}")
                         for p in piece_check(ref, files, strict=True)]
            continue
        spec = ModuleSpec.parse(proposals.module_folder(ref.id) / "main.nf")
        findings += [ForgeFinding(item=ref.id, code=p.code, says=p.says)
                     for p in [*check_items(values, seen, spec), *unproven(values)]]
    return ChecksView(findings=findings)


def propose_items(ctx: ForgeContext, given: ProposeItems) -> DraftView:
    """Every item proposed as the AI's, each with its reason: new ones drafted, existing ones
    revised. A person decides each."""
    proposal = store.load(ctx.proposal_id)
    [ref] = _pieces(proposal, given.module)

    def step(current: Proposal):
        events = []
        for item in given.items:
            existing = current.drafts[str(ref)].items.get(item.key)
            move = Move.REVISE if existing else Move.DRAFT
            current, more = current.change(ref, Command(
                move=move, actor=Actor.AI, item=item.key, value=item.value,
                because=item.because, expected=existing.current.n if existing else None,
                invocation=ctx.call()))
            events += more
        return current, events

    after = store.update(ctx.proposal_id, step)
    touched = {i.key for i in given.items}
    held = proposals.held_values(ref)
    return DraftView(items=[
        ForgeItemLine(module=_label(ref), key=key, status=item.status.value,
                      value=_json(item.value), registry=_json(held.get(key)),
                      because=item.current.because or "")
        for key, item in sorted(after.drafts[str(ref)].items.items())
        if key in touched])


def read_sample(ctx: ForgeContext, given: ASample) -> SampleHeadView:
    """The start of one of the proposal's samples: a public file, or a person's own that they
    chose, read where it lies. Crosses only the `forge_sample` door."""
    from mendel_api.services.forge import samples

    digest = given.digest.removeprefix("sha256:").lower()
    held = samples.rows(ctx.proposal_id)
    found = [r for r in held if len(digest) >= 12 and r.digest.startswith(digest)]
    if len(found) != 1:
        listed = ", ".join(f"{r.digest[:12]} ({'yours' if r.origin == 'person' else 'public'})"
                           for r in held) or "none"
        raise ValueError(coded("MF0542", f"this proposal has no one sample {digest[:12]!r}; "
                                         f"its samples: {listed}"))
    [row] = found
    head, lines = samples.head(row)
    return SampleHeadView(digest=f"sha256:{row.digest}", origin=row.origin, lines=lines,
                          head=head)


def assemble(ctx: ForgeContext, given: Nothing) -> ProposalStateView:
    """Write the draft layer from the current values and prove it over the registry."""
    return _state(proposals.assemble(ctx.proposal_id))


def run_tests(ctx: ForgeContext, given: Nothing) -> ProposalStateView:
    """Queue the current assembly's tests in Wiener; their result arrives on the proposal."""
    from mendel_api.services.forge import testing

    testing.start_blocking(ctx.proposal_id)
    return _state(store.load(ctx.proposal_id))


TOOLS = [
    Tool("read_proposal", "Where the proposal stands: its tool, reason, state, modules, and "
                          "what still stops publishing.", Nothing, read_proposal,
         done='Read the proposal', doing='Reading the proposal', family=families.READ),
    Tool("read_draft", "The proposal's items, per module: each value, the registry's value, its "
                       "status and its reason.", OneModule, read_draft,
         done='Read the draft', doing='Reading the draft', family=families.READ),
    Tool("read_module", "A module's files (main.nf, meta.yml, tests) as upstream has them now.",
         AModule, read_module,
         done='Read the module', doing='Reading the module', family=families.READ),
    Tool("read_diff", "What changed upstream in a module since the registry's commit (an update "
                      "only): commits and a unified diff per file.", AModule, read_diff,
         done='Read the upstream change', doing='Reading the upstream change',
         family=families.READ),
    Tool("read_checks", "What the engine says about the draft's values: unknown types, ports "
                        "main.nf does not have, untested measurers.", OneModule, read_checks,
         done='Checked the draft', doing='Checking the draft', family=families.READ),
    Tool("propose_items", "Propose items for one module, all in one call, each with its reason: "
                          "a new item is drafted, an existing one revised. A person decides.",
         ProposeItems, propose_items, writes=True,
         done='Proposed {count} items', doing='Proposing {count} items', family=families.CHANGE),
    Tool("read_sample", "Read the start of one of the proposal's samples (the first 8 KB or 200 "
                        "lines), by its fingerprint.", ASample, read_sample,
         done='Read the start of a sample file',
         doing='Reading the start of a sample file', family=families.READ),
    Tool("assemble", "Write the draft layer from the current values and prove it loads over "
                     "the registry and conforms to main.nf.", Nothing, assemble, writes=True,
         done='Assembled', doing='Assembling', family=families.CHANGE),
    Tool("run_tests", "Queue the assembly's tests in Wiener; the result arrives on the "
                      "proposal.", Nothing, run_tests, writes=True,
         done='Queued the tests', doing='Queueing the tests', family=families.TESTS),
]

FORGE = AgentDescription(
    name="forge", who=WHO, door="forge_agent", purpose=("forge", "agent"),
    prompt_path=Path(__file__).with_name("forge_prompt.md"), prompt_id="forge.agent.v2",
    prompt_version="v2", toolset=Toolset(TOOLS))


# --- At the door --------------------------------------------------------------------------------

def request_of(events: Sequence[Event]) -> ForgeAgentRequest | ForgeSampleRequest:
    """The record as the door's declared payload: `forge_agent`'s, or `forge_sample`'s once a
    tool has returned a sample's start (which only `forge_sample` admits)."""
    turns: list[ForgeTurn] = []
    results: list[ForgeToolResult] = []
    summary = next((e for e in reversed(events) if isinstance(e, Compacted)), None)
    if summary is not None:
        turns.append(ForgeTurn(role=AuthoringRole.MODEL, content=summary.summary))
        events = [e for e in events if not isinstance(e, Compacted)
                  and not summary.first <= e.turn <= summary.last]
    for event in events:
        if isinstance(event, Said):
            turns.append(ForgeTurn(role=AuthoringRole.PERSON, content=event.text))
        elif isinstance(event, Text):
            turns.append(ForgeTurn(role=AuthoringRole.MODEL, content=event.text))
        elif isinstance(event, ToolReturned):
            results.append({"tool": event.name, "ok": event.ok, "view": event.view,
                            "refusal": event.refusal})
    if any(isinstance(r["view"], dict) and r["view"].get("kind") in SAMPLE_KINDS for r in results):
        return ForgeSampleRequest(turns=turns, results=[
            ForgeSampleToolResult.model_validate(r) for r in results])
    return ForgeAgentRequest(turns=turns, results=[
        ForgeToolResult.model_validate(r) for r in results])


SAMPLE_KINDS = kinds_carrying(DataMark.SAMPLE, ForgeSampleView)
"""The forge's tool views that can carry a person's data, found by their marks."""


def stored(event: Event) -> Event:
    """An event as the record keeps it. **A file's start is never logged**: a sample's view is
    kept as its tool and whether it worked; the live turn read it whole, through `forge_sample`."""
    if isinstance(event, ToolReturned) and event.view \
            and event.view.get("kind") in SAMPLE_KINDS:
        return event.model_copy(update={"view": None})
    return event


def admit(events: Sequence[Event]) -> None:
    request_of(events)


def person(said: Said) -> str:
    return said.text


# --- The subject --------------------------------------------------------------------------------

def proposal_of(conversation_id: str) -> str:
    with session_scope() as db:
        found = db.scalar(select(ForgeProposal.id).where(
            ForgeProposal.conversation_id == conversation_id))
    if found is None:
        raise KeyError(conversation_id)
    return found


class ProposalSubject:
    def __init__(self, proposal_id: str) -> None:
        self.proposal_id = proposal_id

    def revision(self) -> int:
        with session_scope() as db:
            return db.get(ForgeProposal, self.proposal_id).row_version

    def tool_context(self, who: str, call) -> ForgeContext:
        return ForgeContext(proposal_id=self.proposal_id, who=who, call=call)

    def annotate(self):
        def note(name: str, arguments: dict, result) -> dict:
            tool = FORGE.toolset.get(name)
            if tool is None:
                return {"label": name, "doing": name}
            given = {**arguments, "count": len(arguments.get("items") or [])}
            return {"label": tool.said(given), "doing": tool.said(given, now=True)}
        return note

    def before_turn(self) -> Mark:
        return Mark({"state": store.load(self.proposal_id).state.value})

    def after_turn(self, sink, seq: int, mark: Mark, ended: TurnEnd) -> None:
        """A drafting turn over, however it ended: the proposal waits on a person."""
        if mark.data["state"] == "drafting" and ended is not TurnEnd.WAITING:
            # It may have moved on meanwhile (closed by hand): nothing to mark then.
            with contextlib.suppress(ValueError):
                proposals.drafted(self.proposal_id)


FORGE_KIND = register(AgentKind(
    name=AgentName.FORGE, title="the forge", description=FORGE, kept=stored,
    admit=admit, person=person, request_of=request_of,
    subject=lambda conversation_id: ProposalSubject(proposal_of(conversation_id))))
"""The forge, as the conversation service sees it."""
