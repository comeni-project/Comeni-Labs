"""The canvas's drawing of a build: its steps, the wires between them and the values the AI set.

**One way.** A drawing is made from a build and shows part of it; nothing makes a pipeline from one.
An edit on the canvas is compared with the drawing and read as a change to the decisions
(`intent.read_edit`).
"""

from comeni_core.artifact.build import Build
from comeni_core.plan.draft import DraftEdge, DraftGraph, DraftNode, DraftParam
from comeni_core.plan.tiers import ValueSource

ENGINE = "engine"
"""Who placed a step nobody chose."""


def drawn(build: Build, profile=None) -> DraftGraph:
    """`build` as the canvas draws it."""
    ids = set(build.order)
    steps = [build.step(node) for node in build.order]
    edges = []
    for consumer in steps:
        for wired in consumer.inputs:
            producer, _, port = (wired.source or "").partition(".")
            if producer in ids:
                edges.append(DraftEdge(from_node=producer, from_port=port,
                                       to_node=consumer.id, to_port=wired.port))
    return DraftGraph(
        **({"profile": profile} if profile is not None else {}),
        nodes=[DraftNode(id=step.id, contract_id=step.module.contract_id, params=[
            DraftParam(name=setting.name, value=setting.value, why=setting.why.reason)
            for setting in step.settings if setting.why.source is ValueSource.MODEL])
            for step in steps],
        edges=edges)
