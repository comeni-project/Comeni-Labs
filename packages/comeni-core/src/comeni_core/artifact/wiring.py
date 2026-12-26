"""Which step reads what another made: **the one reading of a pipeline's wires** (audit 1, P8).

A step that takes each sample from whichever of several tools made it has one wire from each
(`StepInput.source`, then `mixed`). Only the emitter read the second part, so every drawing showed
such a step fed by one tool and the others ending nowhere.
"""

from collections.abc import Container
from typing import NamedTuple

from comeni_core.artifact.pipeline import Pipeline


class Wire(NamedTuple):
    """An output read by an input."""

    from_step: str
    from_port: str
    to_step: str
    to_port: str


def sources(wired) -> list[tuple[str, str]]:
    """Each output one input reads, as (step, port): none for a file the run is given."""
    read = [wired.source, *wired.mixed] if wired.source else []
    return [(step, port) for step, _, port in (ref.partition(".") for ref in read)]


def wires(pipeline: Pipeline, among: Container[str] | None = None) -> list[Wire]:
    """Every wire between a pipeline's steps, in the order its steps read them. `among` are the
    steps drawn, when not all of them are."""
    here = among if among is not None else {step.id for step in pipeline.steps}
    return [Wire(maker, port, step.id, wired.port)
            for step in pipeline.steps if step.id in here
            for wired in step.inputs
            for maker, port in sources(wired) if maker in here]


def last_steps(pipeline: Pipeline) -> list[str]:
    """Steps nothing reads from, in order: where a pipeline ends."""
    read = {wire.from_step for wire in wires(pipeline)}
    return [step.id for step in pipeline.steps if step.id not in read]
