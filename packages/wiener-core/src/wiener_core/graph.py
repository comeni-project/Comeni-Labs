"""Adapt a saved pipeline to ``dag-core`` and colour it with recorded run state.

Only pipeline steps become nodes; external input channels remain graph roots. The adapter uses
the saved artifact directly and the colouring reports folded task counts without inventing
durations or transfer rates.
"""

from comeni_core.artifact.wiring import wires
from dag_core import Edge, Graph, Node
from dag_core.layout import Layout
from pydantic import BaseModel, ConfigDict

from wiener_core.state import RunState


def graph_of(pipeline) -> Graph:
    """A `Pipeline`'s steps and their wiring, as a neutral graph.

    **Only steps are nodes.** A `Pipeline.channels` entry is an *entry* channel — a
    `params.input` the laboratory fills — so a step fed only by one is a root here, which is
    what it is on the canvas too.

    **Outputs are the wired ports**, because `pipeline.yml` records what a step *consumes* and
    not what its contract declares. That is the `_declared` fallback `dag-core` documents, and
    it is correct whenever the graph is fully wired — which an emitted pipeline is, by
    construction: it would not have emitted otherwise.
    """
    edges = [Edge(from_node=w.from_step, from_port=w.from_port, to_node=w.to_step,
                  to_port=w.to_port, type_id=w.from_port) for w in wires(pipeline)]
    produced: dict[str, list[str]] = {step.id: [] for step in pipeline.steps}
    for edge in edges:
        if edge.from_port not in produced[edge.from_node]:
            produced[edge.from_node].append(edge.from_port)

    return Graph(
        nodes=tuple(
            Node(
                id=step.id,
                inputs=tuple(wired.port for wired in step.inputs),
                outputs=tuple(produced[step.id]),
                tier=int(step.why.tier) if step.why else 0,
            )
            for step in pipeline.steps
        ),
        edges=tuple(edges),
    )


class NodeRun(BaseModel):
    """What a run did to one step of its pipeline. §9.1's table, and nothing more."""

    model_config = ConfigDict(frozen=True)

    id: str
    process: str
    done: int = 0
    failed: int = 0
    running: int = 0
    total: int = 0
    contract_id: str | None = None
    """The step's tool, from the pipeline the run used; none for a run drawn from its tasks. Home
    names a running step by it, as the canvas does (usability part 7)."""
    attempts: int = 1
    """The most any one task of this process needed. **A second ring means something
    retried** — §9.1 — and one ring is not an absence of information."""


class RunGraph(BaseModel):
    """A layout plus what happened on it. Both halves are derived; neither is stored."""

    model_config = ConfigDict(frozen=True)

    layout: Layout
    nodes: tuple[NodeRun, ...] = ()

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)


def coloured(pipeline, layout: Layout, state: RunState) -> RunGraph:
    """Join the fold onto the layout, by process name.

    **It computes no duration and no rate** — §9.2. A live edge means the consumer is running on
    what the producer wrote, which the event stream supports; anything implying MB/s would be a
    number nobody measured.
    """
    by_process: dict[str, list] = {}
    for task in state.tasks.values():
        by_process.setdefault(task.process, []).append(task)

    runs = []
    for step in pipeline.steps:
        tasks = by_process.get(step.process, [])
        runs.append(NodeRun(
            id=step.id,
            process=step.process,
            contract_id=step.module.contract_id if step.module else None,
            done=sum(1 for t in tasks if t.status in ("COMPLETED", "CACHED")),
            failed=sum(1 for t in tasks if t.status in ("FAILED", "ABORTED")),
            running=sum(1 for t in tasks if t.status in ("RUNNING", "SUBMITTED")),
            total=len(tasks),
            attempts=max((len(t.attempts) for t in tasks), default=1),
        ))
    return RunGraph(layout=layout, nodes=tuple(runs))


def recorded(state: RunState) -> tuple[Graph, tuple[NodeRun, ...]]:
    """A run whose artifact is gone, drawn from the tasks it recorded (#613, the operator's
    choice): one node per process, in the order its first task was seen, with the fold's counts.

    **Inferred, not declared**: the steps a run never reached are not known, and **there are no
    edges**, because no event says which task read another's output. A node's id is its
    process name, lowercased and without its workflow prefix (`NFCORE:STAR_ALIGN` →
    `star_align`), which is how the emitter names a step's process; two processes that fold to
    one id keep their full names.
    """
    by_process: dict[str, list] = {}
    for task in sorted(state.tasks.values(), key=lambda t: (t.first_seen_ms, t.task_id)):
        by_process.setdefault(task.process, []).append(task)

    short = [process.rsplit(":", 1)[-1].lower() for process in by_process]
    ids = [s if short.count(s) == 1 else p.lower() for s, p in zip(short, by_process, strict=True)]
    runs = [
        NodeRun(
            id=node_id, process=process,
            done=sum(1 for t in tasks if t.status in ("COMPLETED", "CACHED")),
            failed=sum(1 for t in tasks if t.status in ("FAILED", "ABORTED")),
            running=sum(1 for t in tasks if t.status in ("RUNNING", "SUBMITTED")),
            total=len(tasks),
            attempts=max((len(t.attempts) for t in tasks), default=1),
        )
        for node_id, (process, tasks) in zip(ids, by_process.items(), strict=True)
    ]
    graph = Graph(nodes=tuple(Node(id=run.id, inputs=(), outputs=(), tier=0) for run in runs),
                  edges=())
    return graph, tuple(runs)
