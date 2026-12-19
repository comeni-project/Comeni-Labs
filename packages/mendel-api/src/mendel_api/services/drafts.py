"""Drafts: a graph somebody is still drawing, and the moment one stops being one.

**A draft is server state; a pipeline is an artifact.** `keep` is the boundary — it validates,
refuses anything illegal, and writes the `pipeline.yml`. Everything before that is a row.

**`_load` and `_output_root` are seams, not indirection.** These tests need Postgres and CI has
none, so the rule most worth defending in CI — that `keep` refuses an illegal graph — is tested
with the storage monkeypatched. A `keep` that reached straight into a session would be a rule
only a developer machine could check.
"""

import hashlib
import logging
import secrets
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from comeni_core.artifact.about import RegistryNote, about_of
from comeni_core.artifact.pipeline import AiChoice, AiProvenance, Pipeline, Why
from comeni_core.diagnostics import coded
from comeni_core.goal.asked import Goal
from comeni_core.plan.draft import (
    ChannelSettled,
    DraftGraph,
    DraftProvenance,
    NodeSettled,
    ParamSettled,
    Settled,
)
from comeni_core.plan.ir import ValueSource
from comeni_core.plan.tiers import Tier
from comeni_core.spell.marks import NodeId, PortName
from comeni_core.spell.routes import OMITTABLE
from mendel_authoring.canonical import canonical_json
from mendel_compiler import locate, pipeline_file, staging
from mendel_resolver.materialise import goal_of, ir_of
from pydantic import BaseModel, ConfigDict, Field

from mendel_api.db import session_scope
from mendel_api.models import PipelineAuthoringSession, PipelineDraft
from mendel_api.services import decisions, registry
from mendel_api.services import validate as validation
from mendel_api.settings import settings


class Provenance(BaseModel):
    """How much of one pipeline was settled without judgement — a proportion of one whole.

    **Read from the stored artifact, never from a re-resolve.** The 2026-08-19 audit found every
    registry-touching screen cost ~250ms warm and one function was responsible; a front door that
    rebuilt four pipelines to draw four bars would be that finding arriving again, this time on
    the page a person opens first.

    `settled` is tiers 1 and 2 — **tier 3 is deliberately not in it.** A rule matched measured
    data, which is the machinery working, and the premise behind the measurement still needs a
    person. `frontend/src/build/Provenance.tsx` says the same thing in the same words, and
    counting tier 3 as settled would turn the one element carrying the product's claim into the
    one element overstating it.
    """

    model_config = ConfigDict(extra="forbid")

    settled: int
    """Tiers 1 and 2 — no choice existed, or a documented convention decided it."""
    measured: int
    """Tier 3. A rule matched measured data."""
    open: int
    """Tier 4 that **nobody has answered**. This is what needs a person."""
    optional: int = 0
    """Tier 4 that nobody has answered **on a route that leaves the tool its own behaviour**
    (`OMITTABLE`, #384): flagged for review, but nothing waits on it."""

    by_person: int
    """Tier 4 that a person answered — `why.source: human`.

    **Found by running it, and it is a gap between the design and the data.** The artboard's bar
    has three bands and every pipeline it draws is one the *resolver* built, where steps exit at
    tiers 1–3 and this is zero. A **hand-drawn** pipeline is the opposite: every step is
    `tier: 4, source: human`, because a person chose it. Counting those as `open` reported *5
    open* on the canonical spine where exactly **one** value needs anybody — a five-fold
    overstatement, on the front door, on the element that carries the product's claim.

    Crying wolf is the same failure as hiding: invariant 6 flags tier 4 so that a flag means
    something, and a bar that flags four settled choices teaches people to ignore it.

    It is not folded into `settled`. That band is headlined *settled without judgement*, and a
    person's answer is judgement — the honest word for it is a different word.
    """
    by_model: int
    """Tier 4 that a model answered — `why.source: model`.

    **Separate from `by_person` on purpose**, and the schema was bumped 4→5 to make it possible:
    *a pipeline an agent assembled must not read as one a person drew by hand.* Merging them
    here would undo that at the last step, on the page most people read.
    """


class OpenValue(BaseModel):
    """One tier-4 value nobody has answered, named."""

    model_config = ConfigDict(extra="forbid")

    step: NodeId
    setting: PortName


class DataSummary(BaseModel):
    """An analysis's data at a glance, for its card on Home (#511)."""

    samples: int
    checks: int
    scan: str
    folders: int


class DraftRow(BaseModel):
    """One pipeline on the front door's *by pipeline* table.

    **Readiness, not history** — `ov-work`. A run's outcome belongs to the *by run* view, and
    leaking `last run 2d ago · M. Silva` onto a pipeline card is the actual bug that made two
    blocks read as one list rendered twice.
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    data: DataSummary | None = None
    """What the analysis's data holds; `None` before any folder is ticked."""
    who: str
    """ATTRIBUTION, not authentication — `PipelineDraft.who`, from `identity.default_author()`.

    **Every row carries a person even though there is only one.** When accounts arrive there
    will be two overviews and the second must be a *filter* rather than a second page; a row
    that ships without a person is what turns that filter into a rewrite (`ov-scope`).
    """
    updated_at: datetime
    steps: int
    makes: list[str] = Field(default_factory=list)
    """What this pipeline produces — the goal's `want`, as type ids.

    **Type ids and not prose**, because there is no prose to be had: issue #78 records that
    `ModuleContract` has no description field, and `impl-reuse` on the canvas is explicit that
    the type signature is the description that ships today and the slot is to be left empty
    rather than filled with something invented. `counts.matrix` is true; *"counts from paired
    RNA-seq reads"* is a sentence somebody would have to write.

    Empty for a draft that has never been kept — there is no goal until there is an artifact.
    """

    kept: bool
    """Whether `keep` has ever written an artifact for this draft — `PipelineDraft.kept_at`."""
    session: str | None = None
    """The conversation this pipeline was built in, if any (#390): the newest authoring session
    on this draft. Home opens it there; a pipeline drawn by hand has none, and opens on the
    canvas."""
    changed_since_kept: bool = False
    """Whether the graph differs from the one that was kept (issue 277), compared by content, so
    the digest and outputs beside it describe an older state. Always false for an unkept draft."""
    digest: str | None = None
    """`Pipeline.content_digest()` of the kept artifact — **the join key to a run.**

    Wiener computes the same digest from the same file when the bundle is uploaded, so the
    browser can put runs beside pipelines **without either server learning the other exists**
    (`wiener.md` §12, and `useSubmit.ts`'s header). Content-addressed is what makes that work:
    neither half has to know the other's identifiers, only the bytes they both hold.

    `content_digest()` rather than `emitted.from_digest`: the recorded one is only present once
    a pipeline has been emitted, and a kept draft that has never been gated still deserves to be
    matched to its runs. The two agree by construction — `from_digest` records this value.

    `None` until the draft is kept.
    """

    provenance: Provenance | None = None
    """**Absent, not three zeroes**, for a draft that has never been kept.

    A bar of three empty segments claims a pipeline with nothing open, which is the opposite of
    *we have not looked*. Same rule as `ProcessRow.reported_resources`: a dash never means zero.
    """
    open_values: list[OpenValue] = Field(default_factory=list)
    """Which tier-4 values are unanswered, **named rather than counted**.

    `ov-settled`: *waiting on a person names the values — 'strandedness and fragment size', not
    '2 items'. A count is what you write when you have not looked.*
    """
    open_not_named: int = 0
    """How many more there are than `open_values` lists, so a cap never reads as the total."""


_NAMED_AT_MOST = 6
"""A sentence names a few things; past that it is a list wearing prose. The remainder is
carried as a number so the page can say *and four more* rather than silently truncating."""


log = logging.getLogger(__name__)

def _provenance_of(pipeline: Pipeline) -> tuple[Provenance, list[OpenValue], int]:
    """Count tiers over every decision the artifact records — steps **and** settings.

    Both carry a tier and both can be tier 4. `services/build.py` makes the same argument at
    length: counting steps only reported *0 needing your decision* on a pipeline whose
    `seq_platform` exits at tier 4, understating on the one element that carries the claim.
    """
    tally = {"settled": 0, "measured": 0, "open": 0, "optional": 0, "by_person": 0, "by_model": 0}
    named: list[OpenValue] = []
    unnamed = 0

    def count(
        why: Why, step: str | None = None, setting: str | None = None, optional: bool = False
    ) -> None:
        nonlocal unnamed
        tier = int(why.tier)
        if tier in (1, 2):
            tally["settled"] += 1
            return
        if tier == 3:
            tally["measured"] += 1
            return
        # **Tier 4 is three different facts and only one of them needs a person.**
        # `why.source` is the discriminator the artifact already uses: `MD0220` says
        # `source: human` is what CLEARS a review, and it must be backed by a decision
        # recording the answer. Reading the tier alone reports every hand-drawn step as open.
        if why.source is ValueSource.HUMAN:
            tally["by_person"] += 1
            return
        if why.source is ValueSource.MODEL:
            tally["by_model"] += 1
            return
        if optional:
            tally["optional"] += 1
            return
        tally["open"] += 1
        if step is None or setting is None:
            return
        if len(named) < _NAMED_AT_MOST:
            named.append(OpenValue(step=step, setting=setting))
        else:
            unnamed += 1

    for step in pipeline.steps:
        # A tier-4 *step* is an unanswered module choice rather than an unanswered value, so it
        # is counted and never named — the page's sentence is about values, and naming a step
        # there would read as a value called nothing.
        count(step.why)
        for setting in step.settings:
            count(setting.why, step=step.id, setting=setting.name,
                  optional=setting.via in OMITTABLE)

    return Provenance(**tally), named, unnamed


LIMIT = 200
"""The most drafts one page lists, whatever is asked (#562)."""


@lru_cache(maxsize=512)
def _kept_summary(path: Path, digest: str) -> tuple:
    """What the list shows of a kept pipeline: its provenance, open values and what it makes.
    **Kept by the artifact's digest** (#562): a new keep moves it, so a summary is never older
    than its file; each list request parsed every kept `pipeline.yml` again (7 to 9 ms each)."""
    kept = pipeline_file.load(path)
    provenance, named, unnamed = _provenance_of(kept)
    return provenance, named, unnamed, list(kept.goal.want)


def list_drafts(*, after: int = 0, limit: int = 50) -> tuple[list[DraftRow], int]:
    """Every pipeline this laboratory has, newest edit first.

    **Nothing here resolves anything.** Provenance comes off the artifact `keep` already wrote;
    a draft that has never been kept has none, and says so by absence.

    Measured warm at **35.5ms** for 21 pipelines of which 12 were kept, against the ~250ms the
    2026-08-19 audit found every registry-touching screen costing. The cost is one YAML parse
    per *kept* artifact and is linear in that, not in the registry — so it grows with the
    laboratory's own work rather than with how much the product knows, which is the right thing
    for it to grow with. Audit A138 records where a number like this stops being true.
    """
    limit = max(1, min(limit, LIMIT))
    with session_scope() as session:
        total = session.query(PipelineDraft).count()
        rows = (
            session.query(PipelineDraft)
            .order_by(PipelineDraft.updated_at.desc(), PipelineDraft.id)
            .offset(after)
            .limit(limit)
            .all()
        )
        listed = [
            (row.id, row.name, row.who, row.updated_at, DraftGraph.model_validate(row.graph),
             row.kept_at is not None, row.kept_graph, row.kept_digest)
            for row in rows
        ]
        # Each listed analysis's data, without its file list (#511).
        from mendel_api.models import AnalysisData
        from mendel_api.services.data.rule import Fix, checks, to_check

        data = {
            draft_id: DataSummary(
                samples=sum(1 for s in samples or [] if not s.get("left_out")),
                checks=to_check(checks(list(samples or []), list(unfit or []),
                                       [Fix(**f) for f in fixes or []])),
                scan=(scan or {}).get("state", "idle"), folders=len(folders or []))
            for draft_id, samples, unfit, fixes, scan, folders in session.query(
                AnalysisData.draft_id, AnalysisData.samples, AnalysisData.unfit,
                AnalysisData.fixes, AnalysisData.scan, AnalysisData.folders)
            .filter(AnalysisData.draft_id.in_([row.id for row in rows])).all()
            if folders
        }
        # The newest conversation on each listed draft; later rows win.
        conversations = dict(
            session.query(PipelineAuthoringSession.draft_id, PipelineAuthoringSession.id)
            .filter(PipelineAuthoringSession.draft_id.in_([row.id for row in rows]))
            .order_by(PipelineAuthoringSession.created_at, PipelineAuthoringSession.id)
            .all()
        )

    out: list[DraftRow] = []
    for draft_id, name, who, updated_at, graph, was_kept, kept_graph, digest in listed:
        row = DraftRow(id=draft_id, name=name, who=who, updated_at=updated_at,
                       steps=len(graph.nodes), kept=False, session=conversations.get(draft_id),
                       data=data.get(draft_id))
        artifact = _output_root() / draft_id / "pipeline.yml"
        if was_kept and artifact.is_file():
            try:
                provenance, named, unnamed, makes = _kept_summary(artifact, digest or "")
            except ValueError as refused:
                # A file kept by an older Mendel (MD0207 after a schema bump): the analysis is
                # still listed, changed since it was kept, so keeping it again rewrites it. One
                # unreadable file emptied the whole list (walk 2026-11-18). Not kept by the
                # summary cache: `lru_cache` keeps no exception, so it is tried again.
                log.warning("draft %s: its kept pipeline.yml cannot be read: %s", draft_id,
                            str(refused).splitlines()[0])
                out.append(row.model_copy(update={"kept": True, "changed_since_kept": True,
                                                  "digest": digest}))
                continue
            row = row.model_copy(update={
                "kept": True,
                "changed_since_kept": fingerprint(graph) != kept_graph,
                "digest": digest,
                "provenance": provenance,
                "open_values": list(named),
                "open_not_named": unnamed,
                "makes": list(makes),
            })
        out.append(row)
    return out, total


def artifact_path(draft_id: str) -> Path | None:
    """Where `keep` wrote this draft's `pipeline.yml`, or `None` if it never has.

    **Returned, never accepted** — the same direction `Kept.path` travels. A server saying where
    it put something is the opposite of a client naming a file, which is what invariant 15
    refuses.
    """
    path = _output_root() / draft_id / "pipeline.yml"
    return path if path.is_file() else None



_HAND = "changed in the builder by a person"


def _by_hand(axis: str) -> Settled:
    """The stamp a server puts on something a person just changed.

    **Written explicitly rather than left to `ir_of`'s fallback**, and the difference matters on
    exactly the pipelines this whole task is about. Dropping the entry would let the fallback
    decide, and the fallback follows the whole-draft `by` — so a person editing one step of a
    Spawn draft that is later kept with `by=<model>` would have their edit recorded as the
    model's. An explicit stamp cannot be reinterpreted by whoever calls `keep`.
    """
    return Settled(source=ValueSource.HUMAN, tier=Tier.AMBIGUOUS, reason=_HAND, axis_reason=axis)


def _restamped(new: DraftGraph, old: DraftGraph, prior: DraftProvenance) -> DraftProvenance:
    """The sidecar after an edit: unchanged decisions keep their author, changed ones become the
    person's, and anything no longer in the graph is dropped.

    **Per decision, not per node.** Replacing a step's contract changes *which contract fills
    this step* and changes nothing about *whether this step exists* — so the selection is
    restamped and the presence is retained. Collapsing the two would relabel a resolver's
    structural reasoning as a person's the moment somebody swapped an aligner.

    **A position move is not an edit here, and cannot be.** `DraftGraph` carries no coordinates —
    layout is `dag-core`'s, computed from the graph — so moving a node produces a byte-identical
    graph and this function is never even reached with a difference to find.
    """
    was_node = {n.id: n for n in old.nodes}
    nodes: list[NodeSettled] = []
    for node in new.nodes:
        before = was_node.get(node.id)
        kept = prior.node(node.id)
        if before is not None and before.contract_id == node.contract_id:
            if kept is not None:
                nodes.append(kept)
            continue
        nodes.append(
            NodeSettled(
                node=node.id,
                selection=_by_hand("which contract fills this step"),
                # A replaced step still exists for whatever reason it existed; only a *new* one
                # is here because a person put it here.
                presence=(
                    kept.presence
                    if before is not None and kept is not None and kept.presence is not None
                    else _by_hand("whether this step exists at all")
                ),
            )
        )

    was_param = {
        f"{n.id}.{param.name}": param for n in old.nodes for param in n.params
    }
    params: list[ParamSettled] = []
    for node in new.nodes:
        for param in node.params:
            key = f"{node.id}.{param.name}"
            before = was_param.get(key)
            kept = prior.param(key)
            if before is not None and before.value == param.value and before.why == param.why:
                if kept is not None:
                    params.append(ParamSettled(key=key, settled=kept))
                continue
            params.append(ParamSettled(key=key, settled=_by_hand("a declared setting")))

    was_channel = {tuple(sorted(c.ports)): c for c in old.channels}
    channels: list[ChannelSettled] = []
    for channel in new.channels:
        ports = tuple(sorted(channel.ports))
        before = was_channel.get(ports)
        kept = prior.channel(ports)
        if before is not None and before.grain == channel.grain and before.why == channel.why:
            if kept is not None:
                channels.append(ChannelSettled(ports=ports, settled=kept))
            continue
        channels.append(
            ChannelSettled(ports=ports, settled=_by_hand("how many times this channel delivers"))
        )

    return DraftProvenance(nodes=nodes, params=params, channels=channels)


def create(graph: DraftGraph, name: str, who: str) -> str:
    """`token_hex(16)` rather than a serial: `routes/build.py` records that the API may not
    accept a path, and a guessable id is the next-worst thing."""
    draft_id = secrets.token_hex(16)
    with session_scope() as session:
        session.add(
            PipelineDraft(
                id=draft_id,
                who=who,
                name=name,
                graph=graph.model_dump(mode="json"),
                updated_at=datetime.now(UTC),
            )
        )
    return draft_id


class Stored(NamedTuple):
    """A draft as the server holds it: what the client drew, and what only the server knows.

    **One read, one seam.** `_load` returned a bare `DraftGraph` until 2026-09-09, and adding a
    second storage call beside it for provenance broke eight tests that stub the seam — correctly,
    because two reads means two authorities on whether a draft exists, and only one of them is
    stubbed. The server-owned columns travel with the graph or they are a second source of truth.
    """

    graph: DraftGraph
    provenance: DraftProvenance | None
    goal: Goal | None
    projection_current: bool = True


def _record_kept(draft_id: str, graph: str, digest: str) -> None:
    """The storage seam `keep` writes through, beside `_load`: what was kept, and when."""
    with session_scope() as session:
        row = session.get(PipelineDraft, draft_id)
        if row is None:
            raise KeyError(draft_id)
        row.kept_at = datetime.now(UTC)
        row.kept_graph = graph
        row.kept_digest = digest


def _load(draft_id: str) -> Stored:
    """The storage seam. Raises `KeyError` for an unknown draft; the route maps it to 404.

    `provenance` and `goal` are `None` for every draft written before those columns existed, and
    every path downstream reads `None` as *carry on exactly as before*.
    """
    with session_scope() as session:
        row = session.get(PipelineDraft, draft_id)
        if row is None:
            raise KeyError(draft_id)
        return Stored(
            graph=DraftGraph.model_validate(row.graph),
            provenance=DraftProvenance.model_validate(row.provenance) if row.provenance else None,
            goal=decisions.confirmed_goal(draft_id),
            projection_current=row.projection_current,
        )


def _output_root() -> Path:
    """The destination seam. Server-chosen, never client-supplied — invariant 15."""
    return settings.draft_root


def read(draft_id: str) -> PipelineDraft:
    with session_scope() as session:
        row = session.get(PipelineDraft, draft_id)
        if row is None:
            raise KeyError(draft_id)
        return row


def update(draft_id: str, graph: DraftGraph, *, name: str | None = None,
           expected_revision: int | None = None) -> str:
    """Internal saves share the revision owner; HTTP requires an expected revision."""
    from mendel_api.services import draft_mutations

    return draft_mutations.save(draft_id, graph=graph, name=name,
                                expected_revision=expected_revision).name



def keep(draft_id: str, *, by: str = "", ai: AiProvenance | None = None) -> Path:
    """Validate, refuse anything illegal, write the artifact.

    **`validate` reports and this refuses.** That split is the spec's, and it is the whole of
    why `validate` answers 200 on a broken graph: a person mid-gesture wants three problems at
    once, and a person pressing *keep* wants one answer.

    An `unmet` port is **not** refused. A half-drawn graph is a legal thing to hold, and the
    emitted Nextflow will simply have an input nothing fills — which the gates catch, loudly,
    at the point where that actually costs something.
    """
    stored = _load(draft_id)
    graph = stored.graph
    verdict = validation.of(graph)
    if verdict.illegal:
        first = verdict.illegal[0]
        raise ValueError(
            coded(
                first.code,
                f"this graph cannot be kept: {first.message}. "
                f"{len(verdict.illegal)} illegal finding(s) in total.",
            )
        )

    stack = registry.stack()
    out = _output_root() / draft_id
    out.mkdir(parents=True, exist_ok=True)
    pipeline = _materialised(draft_id, stored, stack, by=by, ai=ai)
    # The compiler's writer, not a second one: `mendel build` writes through this and a
    # kept draft must produce the same file, or `mendel emit` is only true of pipelines
    # the resolver wrote.
    pipeline_file.write(out, pipeline)

    # **MD0210 found this.** `mendel build` copies the vendored modules beside the artifact and
    # `keep` did not, so every `include` in the emitted workflow pointed at nothing and
    # `mendel emit` refused the file this had just written. A kept draft that cannot be emitted
    # is not a pipeline, whatever the header says.
    #
    # `nf_include` is where a module lands in the GENERATED pipeline; the layer is where the
    # source lives. Deliberately not the same path, and since Plan 5A the layer carries both —
    # so `staging.stage` is one implementation shared with `mendel build` rather than a second
    # `copytree` that can go missing again.
    from mendel_resolver.measure_steps import steps_for

    staging.stage(pipeline, stack.modules, out,
                  measuring=steps_for(stack.inspection, stack.registry))
    _record_kept(draft_id, fingerprint(graph), pipeline.content_digest())
    return out / "pipeline.yml"


def up_to_date(draft_id: str) -> bool:
    """Whether what `keep` wrote is this draft as it stands, and can still be read. Raises
    `KeyError` for an unknown draft."""
    with session_scope() as session:
        row = session.get(PipelineDraft, draft_id)
        if row is None:
            raise KeyError(draft_id)
        kept, graph = row.kept_graph, DraftGraph.model_validate(row.graph)
    artifact = artifact_path(draft_id)
    if artifact is None or kept != fingerprint(graph):
        return False
    try:
        pipeline_file.load(artifact)
    except ValueError:
        return False  # kept by an older Mendel (MD0207): keeping it again rewrites it
    return True


def fingerprint(graph: DraftGraph) -> str:
    """The graph's content, as a digest: what *changed since kept* compares (issue 277)."""
    canonical = canonical_json(graph.model_dump(mode="json"))
    return "sha256:" + hashlib.sha256(canonical.encode()).hexdigest()


class Preview(NamedTuple):
    """What the draft would say as `pipeline.yml`, or a declared reason it cannot say anything.

    **Never fake YAML.** A partial graph that is illegal, or that cannot be materialised, answers
    with a state and the coded findings — a preview that serialised half a pipeline would be a
    document that looks kept and is not.
    """

    revision: int
    state: str
    """`ready`, `empty`, `illegal` or `unavailable`."""
    text: str
    findings: list[str]
    """Coded sentences, for `illegal` and `unavailable`. Empty otherwise."""


def preview(draft_id: str, *, ai: AiProvenance | None = None) -> Preview:
    """The draft as `pipeline.yml` would read, materialised in memory. Writes nothing. §1.10.

    **The same materialisation `keep` uses, called from the same function**, so the preview a
    person watches grow and the artifact they keep cannot disagree about anything but the fields
    keeping stamps. A second path to the text — however similar — is a second answer to *what
    will this pipeline say*, which is the question the preview exists to answer honestly.

    Returns the draft's revision beside the text, so a client animating changed lines knows which
    picture the text belongs to. An empty draft is an empty string rather than a refusal: a
    session that has accepted nothing yet has nothing to show, and that is not an error.
    """
    revision, state, pipeline, findings = _previewed(draft_id, ai=ai)
    if pipeline is None:
        return Preview(revision, state, "", findings)
    return Preview(revision, state, pipeline_file.dump(pipeline), findings)


def _previewed(draft_id: str, *, ai: AiProvenance | None
               ) -> tuple[int, str, Pipeline | None, list[str]]:
    """The preview before it is written out: its revision, its state, the materialised pipeline
    when it is `ready`, and the findings. `preview` dumps the pipeline and `emitted` emits it:
    one materialisation for both (#547), so what is compiled is what the file shows."""
    stored = _load(draft_id)
    with session_scope() as session:
        revision = session.get(PipelineDraft, draft_id).revision
    if not stored.projection_current:
        return revision, "outdated", None, [coded("MI0201",
            "the selected facts changed; resolve the corrected pipeline before keeping it")]
    if not stored.graph.nodes:
        return revision, "empty", None, []
    verdict = validation.of(stored.graph)
    if verdict.illegal:
        return revision, "illegal", None, [f"{f.code}: {f.message}" for f in verdict.illegal[:5]]
    try:
        pipeline = _materialised(draft_id, stored, registry.stack(), by="", ai=ai)
    except ValueError as refused:
        return revision, "unavailable", None, [str(refused).splitlines()[0]]
    # What the file cannot do on its own is said beside it (review #3 of Plan B).
    return revision, "ready", pipeline, locate.findings(pipeline.registry.layers)


class Emitted(NamedTuple):
    """The draft's Nextflow, as *Compile it* shows it (one builder plan 5)."""

    revision: int
    main_nf: str
    config: str


def emitted(draft_id: str, *, ai: AiProvenance | None = None) -> Emitted:
    """`main.nf` and `nextflow.config` for the draft as it previews. Writes nothing.

    **The preview's materialisation and the bundle's emission**, so what is compiled is what the
    file shows and what a run would ship. A draft whose preview is not ready has no pipeline to
    emit, and says why (`MI0219`) rather than answering with an empty workflow."""
    from mendel_compiler.emit import emit, emit_config

    revision, state, pipeline, findings = _previewed(draft_id, ai=ai)
    if pipeline is None:
        why = findings[0] if findings else state
        raise ValueError(coded("MI0219", f"there is no pipeline to compile yet: {why}"))
    return Emitted(revision, emit(pipeline), emit_config(pipeline))


def _materialised(draft_id: str, stored: "Stored", stack, *, by: str,
                  ai: AiProvenance | None) -> Pipeline:
    """A stored draft as a `Pipeline`, for `keep` and `preview` alike."""
    if not stored.projection_current:
        raise ValueError(coded("MI0201",
            "the selected facts changed; resolve the corrected pipeline before keeping it"))
    graph = stored.graph
    pipeline = Pipeline.of(
        ir_of(graph, stack, by=by, provenance=stored.provenance, goal=stored.goal),
        # **Stated by the caller, never derived from the sidecar.** `MD0225` refuses a setting
        # that claims a model settled it in a build recording that no AI point was available —
        # and deriving `available` from the very values it checks would make that circular: a
        # value claiming a model settled it would certify that a model was there to settle it.
        # So a Spawn draft kept without this is *refused*, which is the check working. Task 6's
        # authoring service is what knows the configuration and supplies it.
        stack.routing,
        stack.vocabulary,
        stack.measurements,
        stack.paths,
        # **The confirmed goal when there is one** — §1.9. A conversational draft was built from
        # what the researcher asked for; `goal_of` derives a goal from whichever nodes happen to
        # be on the canvas, which is narrower and drifts as the graph grows. An old or manual
        # draft has no stored goal and keeps deriving one, exactly as it always has.
        goal=stored.goal or goal_of(graph, stack),
        ai=ai,
        # Where each layer is fetched from (Plan B, spec §8.2): kept and previewed files say it.
        locators=locate.locators(stack.paths),
    )
    # **What the builder agent chose, and whether anyone reviewed it** (#463): recorded, never a
    # reason to refuse. Read here so the preview and the kept file say the same.
    from mendel_api.services import session as authoring_session

    chosen = authoring_session.ai_choices_for_draft(draft_id)
    pipeline = pipeline.model_copy(update={"ai_choices": [
        AiChoice(node=c["node"], what=c["what"], reviewed=c["reviewed"]) for c in chosen]}) \
        if chosen else pipeline
    # **What the report needs, recorded in the file** (the pipeline report): the tools as this
    # registry describes them and the release followed, so a later report needs no registry.
    return pipeline.model_copy(update={"about": about_of(
        pipeline, stack.tools, stack.vocabulary, _registry_note())})


def _registry_note() -> RegistryNote:
    """The release this server follows and what its signature showed; a checkout that is not
    a release has none to show."""
    from mendel_api.services import registry_releases

    followed = registry_releases.status()
    return RegistryNote(release=followed.using, signature=followed.signature or "not applicable")
