"""Canvas frames from recorded artifacts, without resolving the goal or reading rows."""

from comeni_core.artifact.pipeline import Pipeline
from dag_core import Edge, Graph, Node
from dag_core.layout import of as layout_of
from mendel_authoring.drawing import drawing_of
from mendel_resolver.materialise import goal_of, ir_of

from mendel_api.authoring.canvas import CanvasFrame, Drawing
from mendel_api.services import build


def _placed(graph, steps):
    neutral = Graph(
        nodes=tuple(Node(s.id, tuple(p.name for p in s.ports if p.side == "in"),
                         tuple(p.name for p in s.ports if p.side == "out"), s.tier,
                         hangs=s.measures) for s in steps),
        edges=tuple(Edge(e.from_node, e.from_port, e.to_node, e.to_port) for e in graph.edges),
    )
    return {n.id: {"x": n.x, "y": n.y} for n in layout_of(neutral).nodes}


def drawing(pipeline: Pipeline, layers, graph=None, placement=None) -> Drawing:
    """`pipeline` drawn: one being built, or the file a run used, which no draft need still have.
    `graph` is the part of it on the canvas, when that is not all of it."""
    graph = graph if graph is not None else drawing_of(pipeline)
    placement = placement or {}
    ids = {n.id for n in graph.nodes}
    feeds = {channel.name: [] for channel in pipeline.channels}
    for step in pipeline.steps:
        if step.id not in ids:
            continue
        for item in step.inputs:
            if item.channel in feeds:
                feeds[item.channel].append(f"{step.id}.{item.port}")
    fed = {(e.to_node, e.to_port) for e in graph.edges}
    fed.update(tuple(port.split(".", 1)) for ports in feeds.values() for port in ports)
    steps = build.step_views(pipeline, layers, ids=[n.id for n in graph.nodes],
                             fed=fed, entered=set())
    states = {f"{s.id}.{p.name}": p.states for s in steps for p in s.ports if p.side == "in"}
    channels = [build.ChannelView(
        name=c.name, grain=c.grain.value, param=c.param, type_id=c.type_id,
        count=build.counted(pipeline) if c.grain.value == "sample" else None,
        states=states[feeds[c.name][0]], ports=feeds[c.name],
    ) for c in pipeline.channels if feeds[c.name]]
    if set(placement) != ids:
        placement = {**_placed(graph, steps), **placement}
    return Drawing(graph=graph, steps=steps, channels=channels, placement=placement)


def frame_of(*, blueprint, graph, provenance, context, current, placement,
             layers) -> CanvasFrame | None:
    if blueprint is None:
        # **Drawn by hand, nothing planned yet** (#395): the frame is the graph as drawn, until
        # its reading is confirmed and the engine plans it.
        if not graph.nodes:
            return None
        # A drawing can remove a step and leave its wires behind; an edge to nothing is not drawn.
        kept = {n.id for n in graph.nodes}
        graph = graph.model_copy(update={"edges": [
            e for e in graph.edges if e.from_node in kept and e.to_node in kept]})
        ir = ir_of(graph, layers, provenance=provenance)
        pipeline = Pipeline.of(ir, layers.routing, layers.vocabulary, layers.measurements,
                               layers.paths, goal=goal_of(graph, layers))
        shown = build._view(ir, pipeline, layers)
        return CanvasFrame(context=context, current=current, graph=graph,
                           steps=shown.steps, channels=[c for c in shown.channels if c.ports],
                           placement={n.id: {"x": n.x, "y": n.y} for n in shown.layout.nodes})
    visible = {n.id for n in graph.nodes}
    drawn = graph.model_copy(update={"edges": [
        e for e in graph.edges if e.from_node in visible and e.to_node in visible]})
    made = drawing(blueprint.pipeline, layers, drawn,
                   {n: at for n, at in placement.items() if n in visible})
    return CanvasFrame(context=context, current=current, graph=made.graph, steps=made.steps,
                       channels=made.channels, placement=made.placement)
