"""The canvas's drawing of a build: its steps, the wires between them and the values the AI set.

**One way.** A drawing is made from a build and shows part of it; nothing makes a pipeline from one.
An edit on the canvas is compared with the drawing and read as a change to the decisions
(`intent.read_edit`).
"""

from collections.abc import Sequence

from comeni_core.artifact.build import Build
from comeni_core.artifact.pipeline import Pipeline
from comeni_core.artifact.wiring import wires
from comeni_core.plan.draft import DraftEdge, DraftGraph, DraftNode, DraftParam
from comeni_core.plan.tiers import ValueSource

ENGINE = "engine"
"""Who placed a step nobody chose."""


def drawn(build: Build, profile=None) -> DraftGraph:
    """`build` as the canvas draws it."""
    return drawing_of(build.pipeline, build.order, profile)


def drawing_of(pipeline: Pipeline, order: Sequence[str] | None = None,
               profile=None) -> DraftGraph:
    """Any pipeline as the canvas draws it: one being built, or the file a run used."""
    by_id = {step.id: step for step in pipeline.steps}
    order = list(by_id) if order is None else order
    steps = [by_id[node] for node in order]
    at = {node: n for n, node in enumerate(order)}
    edges = [DraftEdge(from_node=w.from_step, from_port=w.from_port, to_node=w.to_step,
                       to_port=w.to_port)
             for w in sorted(wires(pipeline, at), key=lambda w: at[w.to_step])]
    return DraftGraph(
        **({"profile": profile} if profile is not None else {}),
        nodes=[DraftNode(id=step.id, contract_id=step.module.contract_id, params=[
            DraftParam(name=setting.name, value=setting.value, why=setting.why.reason)
            for setting in step.settings if setting.why.source is ValueSource.MODEL])
            for step in steps],
        edges=edges)
