"""`Build`: what the engine made of an analysis's decisions, whole (audit 1, 2026-12-19).

**The one source of a pipeline.** The engine makes it once; the canvas, the preview, the saved file,
the compiled Nextflow, a download and a run all read it. A view is made from a build, and a build is
never made from a view.
"""

from typing import ClassVar

from comeni_core.artifact.pipeline import Pipeline, Step
from comeni_core.goal.asked import Site
from comeni_core.identity import Identified, Kind


class Build(Identified):
    """A resolved pipeline with everything the engine decided, and where its steps are drawn."""

    kind: ClassVar[Kind] = Kind.RECORD
    not_identity: ClassVar[dict[str, str]] = {
        "order": "the order steps are shown in, worked out from the pipeline",
        "placed": "where steps are drawn; moving a picture changes no pipeline",
        "sites": "where each tool was chosen, worked out with the pipeline from the same decisions",
        "registry": "the pipeline pins the layers it was built with; this tells whether they moved",
    }

    registry: str
    """The layer stack's digest when this was built: the tools a saved file must sit beside."""
    order: list[str]
    """Step ids by `(rank, order, id)` off the layout the canvas draws."""
    placed: dict[str, tuple[int, int]] = {}
    """Where each step sits, from `dag-core`."""
    pipeline: Pipeline
    sites: dict[str, Site] = {}
    """Where each step's tool was chosen: a step's alternatives are the router's candidates at its
    site, and a person's pin names it."""

    def step(self, node_id: str) -> Step:
        found = next((step for step in self.pipeline.steps if step.id == node_id), None)
        if found is None:
            raise KeyError(node_id)
        return found
