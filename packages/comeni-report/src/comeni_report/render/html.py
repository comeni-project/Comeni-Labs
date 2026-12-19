"""One self-contained HTML page: styles and the copy button inline, no network, prints cleanly."""

import base64
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from comeni_report.sections.base import SectionModel

_TEMPLATES = Path(__file__).parent.parent / "templates"


def _b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


class HtmlRenderer:
    def __init__(self) -> None:
        self._env = Environment(loader=FileSystemLoader(_TEMPLATES), undefined=StrictUndefined,
                                autoescape=True, trim_blocks=True, lstrip_blocks=True,
                                keep_trailing_newline=True)
        self._env.filters["b64"] = _b64
        self._css = (_TEMPLATES / "report.css").read_text()

    def render(self, title: str, meta: str, sections: list[SectionModel]) -> str:
        return self._env.get_template("report.html.j2").render(
            title=title, meta=meta, css=self._css, sections=sections)
