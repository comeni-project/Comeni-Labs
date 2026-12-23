"""The builder agent's Data tools (#511): read the analysis's data by name and fact, change how
its files are read into samples, and apply what *Check these* offers. **What the agent changes is
marked AI, with its reason, until a person keeps it**; the data is read again at once, so the
agent sees what its change did."""

from typing import Literal

from comeni_core.diagnostics import coded
from comeni_core.egress.agent import DataCheckLine, DataView, TextView
from comeni_core.identity import Identity
from comeni_core.spell.marks import TypeId
from mendel_api.db import session_scope
from mendel_api.models import AnalysisData
from mendel_api.services import decisions
from mendel_api.services.data import rule, scan, stored
from mendel_api.services.data.rule import Fix, Rule
from pydantic import BaseModel, Field

from mendel_agent import families
from mendel_agent.tools import Nothing, Tool, ToolContext


def _row(db, draft_id: str) -> AnalysisData:
    row = db.get(AnalysisData, draft_id)
    if row is None:
        raise ValueError("no data yet: ask the person to tick folders in Data")
    return row


def read_data(ctx: ToolContext, _: Nothing) -> DataView:
    from mendel_api.services.data.references import candidates

    with session_scope() as db:
        row = db.get(AnalysisData, ctx.draft_id)
        if row is None:
            return DataView()
        data = stored.dataset(row)
        reading = stored.reading(row)
        unfit = list(row.unfit or [])
        fixes = stored.fixes(row.fixes)
        said = decisions.said(db, [ctx.draft_id]).get(ctx.draft_id)
        reference_files = candidates(row)
    found = rule.checks(data.samples, unfit, fixes, said)
    return DataView(
        samples=[s.name for s in data.samples],
        left_out=[s.name for s in data.samples if s.left_out],
        kinds=sorted({s.type_id for s in data.samples if s.type_id}),
        unfit=len(unfit), rule=reading.pattern, rule_by=reading.origin,
        rule_confirmed=reading.confirmed,  # a rule the AI set is AI until the person keeps it
        checks=[DataCheckLine(sample=c.name, kind=c.kind, measurement=c.measurement,
                              file=next((f.file for f in c.fixes if f.file), None))
                for c in found],
        references=sorted(r.type_id for r in data.references), reference_files=reference_files)


class ReferenceArgs(BaseModel):
    file_id: Identity
    type_id: TypeId
    because: str = Field(min_length=1, max_length=300)


def add_reference(ctx: ToolContext, args: ReferenceArgs) -> TextView:
    from mendel_api.services.data.references import choose

    name = choose(ctx.draft_id, args.file_id, args.type_id, args.because)
    from mendel_agent import chat

    chat.rebuild_for_data(ctx.draft_id, ctx.who)
    return TextView(text=f"selected {name} as {args.type_id}; set by the AI: {args.because}")


def _rescan(ctx: ToolContext, change) -> int:
    with session_scope() as db:
        row = _row(db, ctx.draft_id)
        change(row)
        row.revision = (row.revision or 0) + 1
        revision = row.revision
    scan.scan(ctx.draft_id, who=ctx.who, revision=revision)
    from mendel_agent import chat

    chat.rebuild_for_data(ctx.draft_id, ctx.who)
    return revision


class RuleArgs(BaseModel):
    pattern: str | None = Field(description="e.g. {sample}_R{read}.fastq.gz; null: by name")
    because: str = Field(min_length=1, max_length=300)


def set_reading_rule(ctx: ToolContext, a: RuleArgs) -> TextView:
    chosen = Rule(pattern=a.pattern, origin="ai", reason=a.because)
    if chosen.pattern is not None:
        rule.group([], chosen)  # a bad pattern is refused now, with MI0223
    _rescan(ctx, lambda row: setattr(row, "rule", chosen.model_dump()))
    with session_scope() as db:
        row = _row(db, ctx.draft_id)
        return TextView(text=f"read again: {len(row.samples or [])} samples, "
                             f"{len(row.unfit or [])} files did not fit; marked AI until kept")


class ApplyFixArgs(BaseModel):
    kind: Literal["use_file", "leave_out"]
    sample: str = Field(min_length=1, max_length=200)
    file: str | None = Field(default=None, max_length=256, description="for use_file")
    because: str = Field(min_length=1, max_length=300)


def apply_fix(ctx: ToolContext, a: ApplyFixArgs) -> TextView:
    from mendel_api.services.data import edits

    with session_scope() as db:
        chosen = next((s for s in stored.dataset(_row(db, ctx.draft_id)).samples
                       if s.name == a.sample), None)
    if chosen is None:
        raise ValueError(coded("MI0226", f"there is no sample {a.sample!r} in this data"))
    made = Fix(kind=a.kind, sample=chosen.identity, file=a.file, by="ai", reason=a.because)
    edits.change(ctx.draft_id, fix=made)
    from mendel_agent import chat

    chat.rebuild_for_data(ctx.draft_id, ctx.who)
    said = f"used {a.file} as {a.sample}'s mate" if a.kind == "use_file" else f"left {a.sample} out"
    return TextView(text=f"{said}; marked AI until kept")


TOOLS = (
    Tool("read_data", "The person's samples, how files were read, what to check.", Nothing,
         read_data,
         done="Read your data's files", doing="Reading your data's files", family=families.DATA),
    Tool("add_reference", "Choose a reference from read_data's reference_files.",
         ReferenceArgs, add_reference, writes=True,
         done='Added the reference {type_id}',
         doing='Adding the reference {type_id}', family=families.CHANGE),
    Tool("set_reading_rule", "Read files into samples by a pattern.", RuleArgs, set_reading_rule,
         writes=True,
         done='Set how your files are read',
         doing='Setting how your files are read', family=families.CHANGE),
    Tool("apply_fix", "Use a file as a sample's mate, or leave a sample out.", ApplyFixArgs,
         apply_fix, writes=True,
         done='Applied a fix to your data',
         doing='Applying a fix to your data', family=families.CHANGE),
)
