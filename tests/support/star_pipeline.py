"""A small samplesheet pipeline, built from the shipped registry, for tests of what it emits."""

from comeni_core.artifact.pipeline import Pipeline
from comeni_core.plan.draft import DraftChannel, DraftEdge, DraftGraph, DraftNode
from mendel_resolver.materialise import goal_of, ir_of

STAR = "nf-core/star/align@2.7.11b"
GENOME = "nf-core/star/genomegenerate@2.7.11b"


def _graph(with_index: bool) -> DraftGraph:
    """STAR with a per-sample GTF, so the pipeline takes a samplesheet. Built with its index,
    every input has a public example; given a prebuilt index, `genome.index.star` has none."""
    nodes = [DraftNode(id="align", contract_id=STAR)]
    edges = []
    if with_index:
        nodes.insert(0, DraftNode(id="index", contract_id=GENOME))
        edges = [DraftEdge(from_node="index", from_port="index", to_node="align",
                           to_port="index")]
    return DraftGraph(nodes=nodes, edges=edges, channels=[
        DraftChannel(ports=("align.gtf",), grain="sample", why="each sample has its own GTF")])


def star_pipeline(stack, *, with_index: bool) -> Pipeline:
    graph = _graph(with_index)
    return Pipeline.of(ir_of(graph, stack), stack.registry, stack.vocabulary,
                       stack.measurements, stack.paths, goal=goal_of(graph, stack))
