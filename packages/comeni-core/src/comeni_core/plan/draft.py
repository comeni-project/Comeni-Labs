"""User-authored pipeline graph before validation, routing, or materialisation.

A draft records nodes, four-endpoint wires, optional channel groupings, labels, and typed values.
Resolver-derived types, states, tiers, and reasons belong to :mod:`comeni_core.plan.ir` instead.
"""

from pydantic import BaseModel, ConfigDict, Field

from comeni_core.goal.profile import DataProfile
from comeni_core.plan.tiers import Grain
from comeni_core.spell.marks import (
    ContractId,
    HumanParamValue,
    Line,
    NfIdentifier,
    NodeId,
    PortName,
    SocketKey,
)

__all__ = [
    "DraftChannel",
    "DraftEdge",
    "DraftGraph",
    "DraftLabel",
    "DraftNode",
    "DraftParam",
]


class DraftParam(BaseModel):
    """A safe parameter value and optional reason entered in the builder.

    The client does not assign provenance or tier; materialisation derives those trusted fields.
    """

    model_config = ConfigDict(extra="forbid")

    name: NfIdentifier
    value: HumanParamValue = None
    why: Line = ""
    """User-supplied reason; an empty value means no reason was supplied."""


class DraftEdge(BaseModel):
    """One wire: where it starts, where it ends. Nothing derived."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    from_node: NodeId
    from_port: PortName
    to_node: NodeId
    to_port: PortName


class DraftLabel(BaseModel):
    """Private canvas label for one socket.

    Labels never rename channel keys, parameters, samplesheet columns, or Nextflow variables and
    do not reach the materialised IR or published artifact.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    key: SocketKey
    """Input channel name or `<node>.<port>` output socket shown by the canvas."""

    label: Line = ""


class DraftChannel(BaseModel):
    """Sockets explicitly grouped into one input channel.

    Unlisted ports retain the default one-channel-per-type behavior.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    grain: Grain | None = None
    """Optional `study` or `sample` override; `None` keeps the type's declared grain."""

    why: Line = ""
    """Reason for the grain override; ignored when no override is present."""

    ports: tuple[SocketKey, ...]
    """Frozen tuple of `<node>.<port>` sockets fed by this channel."""


class DraftNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: NodeId
    contract_id: ContractId
    params: list[DraftParam] = Field(default_factory=list)


class DraftGraph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nodes: list[DraftNode] = Field(default_factory=list)
    edges: list[DraftEdge] = Field(default_factory=list)
    channels: list[DraftChannel] = Field(default_factory=list)
    """Explicit channel groups; empty means one channel per type."""
    labels: list[DraftLabel] = Field(default_factory=list)
    """Private canvas labels that do not affect materialisation."""
    profile: DataProfile = Field(default_factory=DataProfile)
    """Known measurements used when validating advisory rule premises."""


