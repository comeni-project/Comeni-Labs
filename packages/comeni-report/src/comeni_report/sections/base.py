"""What a section hands a renderer: format-free blocks, already in plain words.

A section is a class with a `key`, a `heading` and `build(facts, numbers)`. It returns `None`
when it has nothing to say, so an empty heading never appears and numbering skips it. Tables and
figures take their numbers from one `Numbering`, in the order the sections are built.
"""

from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from comeni_report.facts import ReportFacts

_FROZEN = ConfigDict(extra="forbid", frozen=True)


class Text(BaseModel):
    model_config = _FROZEN
    kind: Literal["text"] = "text"
    text: str


class Link(BaseModel):
    model_config = _FROZEN
    kind: Literal["link"] = "link"
    text: str
    href: str


class Code(BaseModel):
    model_config = _FROZEN
    kind: Literal["code"] = "code"
    text: str


class Badge(BaseModel):
    """A short marker beside a value: `ai`, `undecided`, `checked` or `you`."""

    model_config = _FROZEN
    kind: Literal["badge"] = "badge"
    text: str
    tone: str


Cell = Annotated[Text | Link | Code | Badge, Field(discriminator="kind")]


class Paragraph(BaseModel):
    model_config = _FROZEN
    kind: Literal["paragraph"] = "paragraph"
    text: str
    copyable: bool = False
    """Offer a copy button (the methods paragraph)."""


class Subheading(BaseModel):
    model_config = _FROZEN
    kind: Literal["subheading"] = "subheading"
    text: str


class Items(BaseModel):
    model_config = _FROZEN
    kind: Literal["items"] = "items"
    items: list[list[Cell]]
    numbered: bool = False


class Table(BaseModel):
    model_config = _FROZEN
    kind: Literal["table"] = "table"
    number: int
    caption: str
    head: list[str]
    rows: list[list[Cell]]


class Figure(BaseModel):
    model_config = _FROZEN
    kind: Literal["figure"] = "figure"
    number: int
    caption: str
    svg: str
    """Inline SVG, built by the section from plain numbers and escaped labels."""


class Definitions(BaseModel):
    """Terms defined where they first appear."""

    model_config = _FROZEN
    kind: Literal["definitions"] = "definitions"
    terms: list[tuple[str, str]]


class Download(BaseModel):
    model_config = _FROZEN
    kind: Literal["download"] = "download"
    label: str
    filename: str
    mime: str
    text: str


Block = Annotated[Paragraph | Subheading | Items | Table | Figure | Definitions | Download,
                  Field(discriminator="kind")]


class SectionModel(BaseModel):
    model_config = _FROZEN

    key: str
    heading: str
    blocks: list[Block]


class Numbering:
    """Table and figure numbers in order of appearance, from 1."""

    def __init__(self) -> None:
        self._tables = 0
        self._figures = 0

    def table(self) -> int:
        self._tables += 1
        return self._tables

    def figure(self) -> int:
        self._figures += 1
        return self._figures


class Section(Protocol):
    key: str
    heading: str

    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel | None: ...


def plural(n: int, one: str, many: str) -> str:
    """`1 choice was` / `2 choices were`: the count and its words."""
    return f"{n} {one if n == 1 else many}"
