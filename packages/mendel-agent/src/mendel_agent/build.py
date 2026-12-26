"""The builder agent's build tools (#463): resolve the decisions into the pipeline, which the
canvas then draws, and compile it to Nextflow. The engine routes, applies the rules and wires the
modules; the agent never writes pipeline code."""

from comeni_core.artifact.landed import not_applied
from comeni_core.artifact.questions import open_questions
from comeni_core.diagnostics import coded
from comeni_core.egress.agent import CompiledView, FiredLine, ResolvedView
from mendel_api.services import builds, decisions, drafts
from mendel_authoring.diff import diff_of

from mendel_agent import families
from mendel_agent.read import built, read_pipeline, what_is_needed
from mendel_agent.tools import Nothing, Tool, ToolContext


def _fired(blueprint) -> list[FiredLine]:
    fired = []
    for step in blueprint.pipeline.steps:
        site = blueprint.sites.get(step.id)
        if int(step.why.tier) == 3:
            fired.append(FiredLine(
                decides=f"which tool makes {site.type_id if site else step.id} ({step.id})",
                value=step.module.contract_id, reason=step.why.reason,
                cite=step.why.axis_reason))
        fired += [FiredLine(decides=f"{step.id}.{s.name}", value=s.value, reason=s.why.reason,
                            cite=s.why.axis_reason)
                  for s in step.settings if int(s.why.tier) == 3]
    return fired


def resolve(ctx: ToolContext, _: Nothing) -> ResolvedView:
    resolved_from = decisions.revision(ctx.draft_id)
    blueprint, unbuilt = built(ctx)
    if blueprint is None:
        return ResolvedView(unbuilt=unbuilt or "nothing is wanted yet",
                            needs=what_is_needed(ctx, Nothing()).needs)
    # What it replaces is what changed; the page draws the new one without resolving again.
    before = builds.current(ctx.draft_id)
    builds.put(ctx.draft_id, blueprint, resolved_from=resolved_from,
               profile=decisions.goal(ctx.draft_id).profile)
    pipeline = read_pipeline(ctx, Nothing())
    said = diff_of(before, blueprint).sentence() if before is not None else "built the pipeline"
    return ResolvedView(
        steps=list(pipeline.steps),
        # Every open question: a fact nobody knows too, which the agent then asks (P3).
        open_values=[f"{q.what}: {q.why_open}"[:300] for q in open_questions(blueprint.pipeline)],
        rules=_fired(blueprint),
        needs=what_is_needed(ctx, Nothing()).needs,
        not_applied=[left.said() for left in not_applied(blueprint)],
        changed=said,
    )


def compile_(ctx: ToolContext, _: Nothing) -> CompiledView:
    resolved_from = decisions.revision(ctx.draft_id)
    blueprint, unbuilt = built(ctx)
    if blueprint is None:
        raise ValueError(coded("MI0219", f"there is no pipeline to compile yet: {unbuilt}"))
    builds.put(ctx.draft_id, blueprint, resolved_from=resolved_from,
               profile=decisions.goal(ctx.draft_id).profile)
    # **With the draft's AI provenance**, as the build route keeps it: without it a value the
    # agent set (a tier-4 choice) met a build saying no model was there, and `MD0225` refused it.
    from mendel_api.services import session

    done = drafts.emitted(ctx.draft_id, ai=session.ai_for_draft(ctx.draft_id))
    processes = sorted({step.process for step in blueprint.pipeline.steps})
    return CompiledView(processes=processes, main_nf_lines=len(done.main_nf.splitlines()),
                        config_lines=len(done.config.splitlines()))


TOOLS = (
    Tool("resolve",
         "Build the pipeline from the decisions. Returns its steps, what changed, open values, "
         "fired rules and what is still needed. The canvas shows it.",
         
         Nothing, resolve,
         done='Built the pipeline', doing='Building the pipeline', family=families.BUILD),
    Tool("compile", "Compile to Nextflow; says it compiled and lists the processes.",
         Nothing, compile_,
         done='Compiled it to Nextflow', doing='Compiling it to Nextflow', family=families.COMPILE),
)
