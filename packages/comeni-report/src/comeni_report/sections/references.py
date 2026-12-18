"""References: the tools in this pipeline that the registry cites, then Comeni and the registry.

`citations` is shared with the methods paragraph, so the two always number the same sources.
"""

from comeni_core.artifact.about import ToolNote, tool_of

from comeni_report.facts import ReportFacts, StepFact
from comeni_report.sections.base import Cell, Items, Link, Numbering, SectionModel, Text

COMENI = "https://github.com/comeni-project/Comeni-Labs"
REGISTRY = "https://github.com/comeni-project/Comeni-Registry/releases/tag/"


def _doi(cite: str) -> tuple[str, str]:
    bare = cite.removeprefix("doi:")
    return cite, f"https://doi.org/{bare}"


def note_of(facts: ReportFacts, step: StepFact) -> ToolNote | None:
    """The registry's note on a step's tool, found by the tool's id, not its display name."""
    return next((t for t in facts.tools if t.id == tool_of(step.module)), None)


def citations(facts: ReportFacts) -> list[tuple[str, list[Cell]]]:
    """`(key, entry)` in citation order: cited tools by first step, Comeni, the registry."""
    out: list[tuple[str, list[Cell]]] = []
    for step in facts.steps:
        note = note_of(facts, step)
        if note is None or any(key == note.name for key, _ in out):
            continue
        entry: list[Cell] = [Text(text=f"{note.name}.")]
        if note.cite:
            text, href = _doi(note.cite) if note.cite.startswith("doi:") else (note.cite, "")
            entry.append(Link(text=text, href=href) if href else Text(text=text))
        if note.homepage:
            entry.append(Link(text=note.homepage, href=note.homepage))
        out.append((note.name, entry))
    out.append(("Comeni", [Text(text=f"Comeni, version {facts.comeni_version} (software)."),
                           Link(text=COMENI, href=COMENI)]))
    if facts.registry and facts.registry.release:
        release = facts.registry.release
        out.append(("registry", [Text(text=f"Comeni registry, release {release} (data)."),
                                 Link(text=REGISTRY + release, href=REGISTRY + release)]))
    return out


class References:
    key = "references"
    heading = "References"

    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel | None:
        return SectionModel(key=self.key, heading=self.heading, blocks=[
            Items(numbered=True, items=[entry for _, entry in citations(facts)])])
