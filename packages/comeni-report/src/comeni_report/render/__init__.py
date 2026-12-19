"""Renderers lay section models out; they compute nothing and decide no words."""

from typing import Protocol

from comeni_report.sections.base import SectionModel


class Renderer(Protocol):
    def render(self, title: str, meta: str, sections: list[SectionModel]) -> str: ...
