"""The report from its inputs: facts, then sections, then one renderer."""

from typing import Literal

from comeni_report.facts import ReportInputs, facts_of
from comeni_report.render.html import HtmlRenderer
from comeni_report.render.markdown import MarkdownRenderer
from comeni_report.sections import build_sections

_RENDERERS = {"html": HtmlRenderer, "md": MarkdownRenderer}


def build_report(inputs: ReportInputs, fmt: Literal["html", "md"] = "html") -> str:
    facts = facts_of(inputs)
    meta = ["Pipeline report"]
    if facts.made_on is not None:
        meta.append(f"made {facts.made_on.day} {facts.made_on:%B %Y}")
    meta.append(f"Comeni {facts.comeni_version}")
    meta.append("includes a run" if facts.run is not None else "before any run")
    return _RENDERERS[fmt]().render(facts.name, " · ".join(meta), build_sections(facts))
