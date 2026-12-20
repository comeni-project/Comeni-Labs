"""Whether every choice made reached the pipeline (audit 1, 2026-12-19).

A person's value was dropped on its way to the file, and nothing said so. Here each kind of choice
looks for itself in the finished build, so a choice with no effect is always named, whatever lost
it: a step it was for that is not needed any more, or a fault of ours.

**A new kind of choice is one class in `CHOICES`**; `test_landed.py` fails until each field of
`Constraints` has one, or a reason not to.
"""

from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from comeni_core.artifact.build import Build
from comeni_core.diagnostics import coded
from comeni_core.goal.asked import Author


class NotApplied(BaseModel):
    """A choice the pipeline does not show, and why."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    choice: str
    """The choice, as a person would say it."""
    why: str
    by: Author = Author.PERSON

    def said(self) -> str:
        return coded("MD0349", f"{self.choice} is not in this pipeline: {self.why}")


class Choice(ABC):
    """One kind of choice, and how to find it in a build."""

    field: ClassVar[str]
    """The field of `Constraints` that holds it."""

    @abstractmethod
    def missing(self, build: Build) -> Iterator[NotApplied]:
        """Those of this kind the build does not show."""


def _tools(build: Build) -> set[str]:
    return {step.module.contract_id for step in build.pipeline.steps}


class Value(Choice):
    field = "params"

    def missing(self, build: Build) -> Iterator[NotApplied]:
        for chosen in build.pipeline.intent.constraints.params:
            said = f"{chosen.name} = {chosen.value}"
            held = [s.value for step in build.pipeline.steps for s in step.settings
                    if s.name == chosen.name]
            if not held:
                yield NotApplied(choice=said, by=chosen.by,
                                 why="no step in it has that setting")
            elif chosen.value not in held:
                yield NotApplied(choice=said, by=chosen.by,
                                 why=f"its steps have {', '.join(map(str, held))}")


class Tool(Choice):
    field = "producers"

    def missing(self, build: Build) -> Iterator[NotApplied]:
        for pin in build.pipeline.intent.constraints.producers:
            at = [build.step(node).module.contract_id for node, site in sorted(build.sites.items())
                  if site == pin.site]
            if pin.contract not in (at or _tools(build)):
                yield NotApplied(
                    choice=f"{pin.contract} for {pin.site.type_id}", by=pin.by,
                    why=f"{at[0]} makes it" if at else "no step in it makes that")


class Excluded(Choice):
    field = "exclusions"

    def missing(self, build: Build) -> Iterator[NotApplied]:
        for left_out in build.pipeline.intent.constraints.exclusions:
            if any(site == left_out.site and build.step(node).module.contract_id ==
                   left_out.contract for node, site in build.sites.items()):
                yield NotApplied(choice=f"leaving {left_out.contract} out", why="it is still used")


class Source(Choice):
    field = "sources"

    def missing(self, build: Build) -> Iterator[NotApplied]:
        made_by = {step.id: step.module.contract_id for step in build.pipeline.steps}
        for wire in build.pipeline.intent.constraints.sources:
            fed = {made_by.get(source.partition(".")[0])
                   for step in build.pipeline.steps if step.module.contract_id == wire.consumer
                   for given in step.inputs if given.port == wire.port
                   for source in (given.source or "", *given.mixed)}
            if wire.producer not in fed:
                yield NotApplied(
                    choice=f"{wire.producer} feeding {wire.consumer}'s {wire.port}",
                    why="that tool is not in it" if wire.consumer not in made_by.values()
                    else "another step feeds it")


class OptionalInput(Choice):
    field = "inputs"

    def missing(self, build: Build) -> Iterator[NotApplied]:
        for wanted in build.pipeline.intent.constraints.inputs:
            held = [r.state for step in build.pipeline.steps
                    if step.module.contract_id == wanted.contract
                    for r in step.input_states if r.port == wanted.port]
            if wanted.state not in held:
                yield NotApplied(
                    choice=f"{wanted.contract}'s {wanted.port} {wanted.state.value}",
                    why=f"it is {held[0].value}" if held else "that tool is not in it")


class WholeTool(Choice):
    field = "whole"

    def missing(self, build: Build) -> Iterator[NotApplied]:
        for contract in build.pipeline.intent.constraints.whole:
            steps = [s for s in build.pipeline.steps if s.module.contract_id == contract]
            if not steps:
                yield NotApplied(choice=f"keeping {contract} whole", why="that tool is not in it")
            elif any(s.parts is not None and s.parts.on for s in steps):
                yield NotApplied(choice=f"keeping {contract} whole", why="it runs on parts")


CHOICES: tuple[Choice, ...] = (Value(), Tool(), Excluded(), Source(), OptionalInput(), WholeTool())

NOT_LOOKED_FOR = {
    "required_states": "what is wanted, which the engine refuses to build without",
    "absent_roles": "refused by the engine when the pipeline needs the role (MD0319)",
    "varies": "a fact about the data, not a choice",
    "units": "how the data is laid out, not a choice",
    "tables": "how the data is laid out, not a choice",
}
"""The fields of `Constraints` no class looks for, each with the reason."""


def not_applied(build: Build) -> list[NotApplied]:
    """Every choice this build does not show, in the order the choices are listed."""
    return [found for kind in CHOICES for found in kind.missing(build)]
