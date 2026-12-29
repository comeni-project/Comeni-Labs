"""The canvas as one coherent frame: the steps, their wires and where each sits."""

from comeni_core.plan.draft import DraftGraph
from pydantic import BaseModel, ConfigDict, Field, model_validator

from mendel_api.services.build import ChannelView, StepView


class OfferContext(BaseModel):
    """What the frame was drawn against, so a stale frame is recognisable."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    draft_revision: int = Field(ge=0)
    decision_revision: int = Field(ge=0)
    session_version: int = Field(ge=0)
    registry: str


class Drawing(BaseModel):
    """A pipeline as a page draws it: its steps, the wires between them, and where each sits. The
    same for one being built and for the file a run used."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    graph: DraftGraph
    steps: list[StepView]
    channels: list[ChannelView]
    placement: dict[str, dict[str, int]]

    @model_validator(mode="after")
    def _coherent(self):
        nodes = {n.id: n.contract_id for n in self.graph.nodes}
        steps = {s.id: s.contract_id for s in self.steps}
        if len(nodes) != len(self.graph.nodes) or len(steps) != len(self.steps) or nodes != steps:
            raise ValueError("frame nodes and step metadata must agree uniquely")
        if set(self.placement) != set(nodes):
            raise ValueError("every visible node needs a position")
        keys = [(e.from_node, e.from_port, e.to_node, e.to_port) for e in self.graph.edges]
        if len(keys) != len(set(keys)) or any(
            e.from_node not in nodes or e.to_node not in nodes for e in self.graph.edges
        ):
            raise ValueError("frame wires must be unique and visible")
        ports = {f"{s.id}.{p.name}" for s in self.steps for p in s.ports if p.side == "in"}
        if any(not c.ports or not set(c.ports) <= ports for c in self.channels):
            raise ValueError("channels must feed visible input ports")
        return self


class CanvasFrame(Drawing):
    """The drawing of a pipeline being built, and what it was drawn against."""

    context: OfferContext
    current: bool
    open_questions: int = Field(default=0, ge=0)
    """How many questions are still open in the build (`comeni_core.artifact.questions`): tools,
    settings, wiring ties and facts. Run stays locked while it is above zero; the header reads
    it rather than counting open settings, so a fact nobody knows locks Run too."""
