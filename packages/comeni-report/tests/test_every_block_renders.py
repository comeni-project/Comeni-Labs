"""Every report block and cell renders itself in both formats (audit 4, X15, P4-2 #6): the
Markdown renderer walked the kinds in a ladder with no Download branch, so the Markdown report
dropped the pipeline file's block without a word."""

import typing

import pytest
from comeni_report.render.html import HtmlRenderer
from comeni_report.render.markdown import MarkdownRenderer
from comeni_report.sections import base
from comeni_report.sections.base import (
    Badge,
    Code,
    Definitions,
    Download,
    Figure,
    Items,
    Link,
    Paragraph,
    SectionModel,
    Subheading,
    Table,
    Text,
)

TEMPLATES = base.__file__.replace("sections/base.py", "templates")
CELLS = [Text(text="t"), Link(text="l", href="https://x"), Code(text="c"),
         Badge(text="ai", tone="ai")]
BLOCKS = [Paragraph(text="p"), Subheading(text="s"), Items(items=[CELLS]),
          Table(number=1, caption="c", head=["a", "b", "c", "d"], rows=[CELLS]),
          Figure(number=1, caption="f", svg="<svg></svg>"), Definitions(terms=[("t", "m")]),
          Download(label="Pipeline file", filename="pipeline.yml", mime="text/yaml", text="x")]


def _members(union) -> list[type]:
    return list(typing.get_args(typing.get_args(union)[0]))


@pytest.mark.parametrize("member", [*_members(base.Block), *_members(base.Cell)])
def test_every_member_renders(member):
    from pathlib import Path

    kind = member.model_fields["kind"].default
    assert "markdown" in member.__dict__, f"{member.__name__} does not say its own Markdown"
    folder = "blocks" if member in _members(base.Block) else "cells"
    assert (Path(TEMPLATES) / folder / f"{kind}.html.j2").is_file()
    instance = next(x for x in [*BLOCKS, *CELLS] if isinstance(x, member))
    assert instance.markdown()
    section = SectionModel(key="k", heading="H", blocks=[
        instance if member in _members(base.Block) else Items(items=[[instance]])])
    assert HtmlRenderer().render("T", "m", [section]).count("<section") == 1


def test_the_download_block_is_kept_in_markdown():
    section = SectionModel(key="k", heading="H", blocks=[BLOCKS[-1]])
    assert "pipeline.yml" in MarkdownRenderer().render("T", "m", [section])
