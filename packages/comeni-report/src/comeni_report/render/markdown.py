"""The same report as Markdown, for pasting. The attached pipeline file stays in the HTML page."""

import re

from comeni_report.sections.base import Cell, SectionModel


def _escape(text: str) -> str:
    """No raw HTML in the output: `<` and `>` as entities; newlines folded."""
    return re.sub(r"\s*\n\s*", " ", text.replace("<", "&lt;").replace(">", "&gt;"))


def _cell(cell: Cell) -> str:
    text = _escape(cell.text)
    if cell.kind == "link":
        return f"[{text}]({cell.href})"
    if cell.kind == "code":
        return f"`{text}`"
    return text


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(c.replace("|", r"\|") for c in cells) + " |"


class MarkdownRenderer:
    def render(self, title: str, meta: str, sections: list[SectionModel]) -> str:
        out = [f"# {_escape(title)}", "", f"_{_escape(meta)}_", ""]
        for section in sections:
            out += [f"## {section.heading}", ""]
            for b in section.blocks:
                if b.kind == "paragraph":
                    out += [_escape(b.text), ""]
                elif b.kind == "subheading":
                    out += [f"### {_escape(b.text)}", ""]
                elif b.kind == "items":
                    marker = "1." if b.numbered else "-"
                    out += [f"{marker} " + " ".join(_cell(c) for c in item) for item in b.items]
                    out.append("")
                elif b.kind == "table":
                    out += [f"**Table {b.number}.** {_escape(b.caption)}", "", _row(b.head),
                            _row(["---"] * len(b.head)),
                            *[_row([_cell(c) for c in row]) for row in b.rows], ""]
                elif b.kind == "figure":
                    out += [f"**Figure {b.number}.** {_escape(b.caption)} "
                            "(The diagram is in the HTML report.)", ""]
                elif b.kind == "definitions":
                    out += [f"- **{_escape(t)}**: {_escape(m)}" for t, m in b.terms]
                    out.append("")
        return "\n".join(out).rstrip("\n") + "\n"
