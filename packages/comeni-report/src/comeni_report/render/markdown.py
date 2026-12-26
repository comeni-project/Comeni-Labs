"""The same report as Markdown, for pasting. The attached pipeline file stays in the HTML page,
and is named here. Each block says its own Markdown (`sections.base`)."""

from comeni_report.sections.base import SectionModel
from comeni_report.text import escape


class MarkdownRenderer:
    def render(self, title: str, meta: str, sections: list[SectionModel]) -> str:
        out = [f"# {escape(title)}", "", f"_{escape(meta)}_", ""]
        for section in sections:
            out += [f"## {section.heading}", ""]
            for block in section.blocks:
                out += block.markdown()
        return "\n".join(out).rstrip("\n") + "\n"
