"""Canvas frames from recorded artifacts, without resolving the goal or reading rows."""

from comeni_core.artifact.pipeline import Pipeline
from comeni_core.artifact.questions import open_questions
from dag_core import Edge, Graph, Node
from dag_core.layout import of as layout_of
from mendel_authoring.drawing import drawing_of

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


def frame_of(*, blueprint, graph, context, current, placement, layers) -> CanvasFrame | None:
    """The canvas of a draft's build; `None` before anything is built."""
    if blueprint is None:
        return None
    visible = {n.id for n in graph.nodes}
    drawn = graph.model_copy(update={"edges": [
        e for e in graph.edges if e.from_node in visible and e.to_node in visible]})
    made = drawing(blueprint.pipeline, layers, drawn,
                   {n: at for n, at in placement.items() if n in visible})
    return CanvasFrame(context=context, current=current, graph=made.graph, steps=made.steps,
                       channels=made.channels, placement=made.placement,
                       open_questions=len(open_questions(blueprint.pipeline)))
