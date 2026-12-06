"""A review is of a step as it is: its fingerprint covers the step, its decisions and its
channels."""

import hashlib

from pydantic import BaseModel, ConfigDict, Field

from mendel_authoring.blueprint import Blueprint
from mendel_authoring.canonical import canonical_json
from mendel_authoring.decisions import ActorKind


class Reviewed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    node: str
    by: str
    actor_kind: ActorKind = ActorKind.PERSON
    contract: str
    fingerprint: str = Field(min_length=64, max_length=64)


def fingerprint(blueprint: Blueprint, node: str) -> str:
    step = blueprint.step(node)
    channels = {i.channel for i in step.inputs if i.channel is not None}
    # Producer decisions use a stable site key; other decisions belong to one node.
    decisions = [
        d.model_dump(mode="json")
        for d in blueprint.pipeline.decisions
        if d.key.startswith(f"{node}.")
        or (d.kind == "producer" and d.chosen == step.module.contract_id)
    ]
    payload = {
        "step": step.model_dump(mode="json"),
        "decisions": decisions,
        "channels": [
            c.model_dump(mode="json") for c in blueprint.pipeline.channels if c.name in channels
        ],
    }
    return hashlib.sha256(
        canonical_json(payload).encode()
    ).hexdigest()


def review(blueprint: Blueprint, node: str, by: str, *, actor_kind=ActorKind.PERSON) -> Reviewed:
    return Reviewed(
        node=node,
        by=by,
        actor_kind=actor_kind,
        contract=blueprint.step(node).module.contract_id,
        fingerprint=fingerprint(blueprint, node),
    )
