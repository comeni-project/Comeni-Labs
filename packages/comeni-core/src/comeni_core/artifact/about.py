"""What a reader needs from the registry, recorded in `pipeline.yml` (the pipeline report).

**Descriptive only.** The compiler and the gates never read `about`; it changes nothing that is
emitted. It is a snapshot taken when the pipeline is built, like the layer digests beside it, so
the saved pipeline alone is enough to explain itself: a report built later, by a service with no
registry (Wiener), reads the tools the pipeline was built with, not whatever registry exists then.
"""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from comeni_core.declared.tools import ToolCatalogue
from comeni_core.declared.vocabulary import Vocabulary
from comeni_core.spell.marks import Line, ModuleKey, ReleaseTag, Text

if TYPE_CHECKING:
    from comeni_core.artifact.pipeline import Pipeline


class ToolNote(BaseModel):
    """One tool the pipeline uses, as its registry `tool.yml` describes it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: ModuleKey
    name: Line
    description: Text
    homepage: Line | None = None
    cite: Line | None = None


class RegistryNote(BaseModel):
    """Which registry release the pipeline was built from, and what its signature showed."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    release: ReleaseTag | None = Field(default=None, exclude_if=lambda release: release is None)
    """The release tag in use; `None` for a registry checkout that is not a release."""
    signature: Line = "not applicable"
    """`verified`, `unsigned`, `untrusted: <why>`, or `not applicable` when there is no release."""


class About(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tools: list[ToolNote]
    """Every tool a step uses that the registry describes, sorted by id."""
    registry: RegistryNote
    goal: list[Text]
    """What was asked for, in words: one entry per wanted type, in the order asked."""
    inputs: list[Text] = Field(default_factory=list, exclude_if=lambda inputs: not inputs)
    """What the data is, in words: one entry per input type, in the order given."""


def tool_of(contract_id: str) -> str:
    """`nf-core/star/align@2.7.11b` → `nf-core/star`: the key `tool.yml` is declared under."""
    return "/".join(contract_id.split("@", 1)[0].split("/")[:2])


def _goal_words(type_id: str, vocab: Vocabulary) -> str:
    name = vocab.names.get(type_id) or type_id
    explain = vocab.explains.get(type_id)
    return f"{name}: {explain}" if explain else name


def about_of(pipeline: "Pipeline", tools: ToolCatalogue, vocab: Vocabulary,
             registry: RegistryNote) -> About:
    """The `about` block for a built pipeline. A step whose tool has no `tool.yml` is left out."""
    used = sorted({tool_of(step.module.contract_id) for step in pipeline.steps})
    notes = [
        ToolNote(id=tool.id, name=tool.name, description=tool.description,
                 homepage=tool.homepage, cite=tool.cite)
        for key in used if (tool := tools.tools.get(key)) is not None
    ]
    return About(tools=notes, registry=registry,
                 goal=[_goal_words(t, vocab) for t in pipeline.intent.want],
                 inputs=[vocab.names.get(i.type_id) or i.type_id for i in pipeline.facts.inputs])
