"""Every kind of registry piece behind one interface (forge plan for #524).

**Strategy, plus a registry of kinds**: a kind is a class and an entry in `KINDS`, as places to
run are; nothing branches on kind elsewhere. A piece is named by `PieceRef` (`tool:star/align`),
how it is stored and how a proposal keys its drafts. What a kind consumes and produces is its
`Signature`, so pieces chain by matching ports, as measurers already do by record shape.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Literal, Protocol

from comeni_core.declared.inspection import RecordShape
from comeni_core.diagnostics import coded
from pydantic import BaseModel, ConfigDict, JsonValue

from mendel_forge.proposals.draft import Refused


class KindName(StrEnum):
    TOOL = "tool"
    CODEC = "codec"
    FORMAT = "format"
    CODE_MEASURER = "code_measurer"
    TOOL_MEASURER = "tool_measurer"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class PieceRef(_Frozen):
    kind: KindName
    id: str

    def __str__(self) -> str:
        return f"{self.kind.value}:{self.id}"

    @classmethod
    def parse(cls, text: str) -> "PieceRef":
        """`kind:id`, split on the first `:` (an id may hold `/` and `:`)."""
        kind, _, ident = text.partition(":")
        if kind not in KindName.__members__.values() or not ident:
            raise Refused(coded("MF0538", f"{text!r} names no kind of piece and id "
                                          "(`<kind>:<id>`)"))
        return cls(kind=KindName(kind), id=ident)


class Bytes(_Frozen):
    port: Literal["bytes"] = "bytes"


class Records(_Frozen):
    port: Literal["records"] = "records"
    shape: RecordShape


class ToolOutput(_Frozen):
    port: Literal["tool_output"] = "tool_output"
    contract: str
    output: str


class Measurement(_Frozen):
    port: Literal["measurement"] = "measurement"
    id: str


class FileType(_Frozen):
    port: Literal["file_type"] = "file_type"
    type_id: str


Port = Bytes | Records | ToolOutput | Measurement | FileType


class Signature(_Frozen):
    consumes: tuple[Port, ...] = ()
    produces: tuple[Port, ...] = ()


@dataclass(frozen=True)
class Grammar:
    """A kind's item keys: their pattern, its pieces, and which re-open which."""

    key: re.Pattern
    pieces: frozenset[str]
    depends: dict[str, frozenset[str]]


class PieceKind(Protocol):
    name: KindName
    grammar: Grammar
    work: str
    """What it takes to make one: `tool` or `measuring` (`mendel_api.services.forge.work`)."""
    pairs_with: frozenset[KindName]
    """The kinds a piece of it connects to without a shared port: a codec opens every format."""

    def matches(self, declaration: dict) -> bool:
        """Whether a declaration in its file is one of its pieces (a `measurer.yml` holds a code
        measurer only when it is `by: code`)."""
        ...

    def signature(self, values: dict[str, JsonValue]) -> Signature: ...

    def place(self, ref: PieceRef) -> PurePosixPath: ...


KINDS: dict[KindName, PieceKind] = {}


def register(kind: PieceKind) -> PieceKind:
    KINDS[kind.name] = kind
    return kind


def kind_of(name: KindName | str) -> PieceKind:
    found = KINDS.get(KindName(name)) if name in KindName.__members__.values() else None
    if found is None:
        raise Refused(coded("MF0538", f"the forge has no kind {name!r} of piece yet"))
    return found
