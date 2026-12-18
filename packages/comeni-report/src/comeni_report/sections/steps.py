"""What we did: the steps as a diagram, then what each one does in the registry's words."""

from html import escape

from comeni_report.facts import Diagram, ReportFacts
from comeni_report.sections.base import (
    Figure,
    Items,
    Numbering,
    Paragraph,
    SectionModel,
    Text,
    plural,
)

NO_DESCRIPTION = "No description is recorded for this tool."
_PAD = 12


def svg_of(diagram: Diagram) -> str:
    """Boxes and square wires, in whole numbers; labels escaped. No script, no external file."""
    width, height = diagram.width + 2 * _PAD, diagram.height + 2 * _PAD
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
             f'role="img" aria-label="The pipeline\'s steps, left to right" '
             f'style="width:100%;height:auto;font-family:Arial,sans-serif;font-size:11px">']
    for line in diagram.lines:
        points = " ".join(f"{x + _PAD},{y + _PAD}" for x, y in line)
        parts.append(f'<polyline points="{points}" fill="none" stroke="#777" stroke-width="1.5"/>')
    for box in diagram.boxes:
        x, y = box.x + _PAD, box.y + _PAD
        parts.append(f'<rect x="{x}" y="{y}" width="{box.width}" height="{box.height}" rx="6" '
                     f'fill="#fff" stroke="#1A4F7A" stroke-width="1.5"/>')
        parts.append(f'<text x="{x + box.width // 2}" y="{y + box.height // 2 + 4}" '
                     f'text-anchor="middle" fill="#141414">{escape(box.label)}</text>')
    parts.append("</svg>")
    return "".join(parts)


class Steps:
    key = "steps"
    heading = "What we did"

    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel | None:
        if not facts.steps:
            return None
        figure = numbers.figure()
        goal = "; ".join(g.rstrip(".") for g in facts.goal) or "its results"
        blocks = [
            Paragraph(text=f"The pipeline produces {goal}. It runs "
                           f"{plural(len(facts.steps), 'step', 'steps')}, shown in Figure {figure} "
                           "and described below."),
            Figure(number=figure, caption="The steps, left to right; a line is data passed on.",
                   svg=svg_of(facts.diagram)),
            Items(numbered=True, items=[
                [Text(text=f"{s.tool}: {s.description or NO_DESCRIPTION}")] for s in facts.steps]),
        ]
        return SectionModel(key=self.key, heading=self.heading, blocks=blocks)
