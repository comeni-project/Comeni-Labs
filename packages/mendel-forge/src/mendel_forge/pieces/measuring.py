"""The measuring kinds (forge plan for #524): codec, format and code measurer, each declared by
`comeni_core.declared.inspection`'s model, which is its spec. A tool measurer comes later."""

import re
from typing import ClassVar

from comeni_core.declared.inspection import CodecPiece, FormatPiece, Measurer
from pydantic import BaseModel, JsonValue

from mendel_forge.pieces.files import Files
from mendel_forge.pieces.kinds import (
    Bytes,
    Grammar,
    KindName,
    Measurement,
    Records,
    Signature,
    register,
)
from mendel_forge.pieces.scaffold import MeasuringKind, slot

_WHOLE = Grammar(
    key=re.compile(r"^(declaration|golden|(code|tests|expected):[a-z0-9_][a-z0-9_.-]*)$"),
    pieces=frozenset({"declaration", "code", "tests", "golden", "expected"}),
    depends={"declaration": frozenset({"code", "tests", "golden", "expected"}),
             "code": frozenset({"tests", "golden", "expected"}),
             "tests": frozenset(), "golden": frozenset(), "expected": frozenset()})
"""A measuring piece's items are its files: its declaration, its code and tests by file name,
a code measurer's golden values, a format's expected reports by case. Each holds the file's text,
so a piece republished keeps its comments. A name has no `/` and no leading dot, so an item never
names a file outside the piece. A changed declaration re-opens everything written for it; changed
code re-opens its tests and golden examples."""

_TESTS = '''"""{id}: its own tests. `comeni-forge verify` proves it on its golden examples."""

import {module}


def test_{id}_is_written():
    assert {module}.__doc__
'''


class CodecKind(MeasuringKind):
    name: ClassVar[KindName] = KindName.CODEC
    spec_model = CodecPiece
    folder = "codecs"
    declares = "codec"
    pairs_with = frozenset({KindName.FORMAT})
    grammar = _WHOLE

    def signature(self, values: dict[str, JsonValue]) -> Signature:
        return Signature(consumes=(Bytes(),), produces=(Bytes(),))

    def code(self, spec: BaseModel) -> str:
        return (f'"""{spec.id}: open a byte stream (TODO: say how, and what the runner may cut)."""'
                "\n\nfrom typing import BinaryIO\n\n\ndef open(stream: BinaryIO):\n"
                + slot(1, "return a binary stream over the opened bytes; never read it all"))

    def tests(self, spec: BaseModel) -> str:
        return _TESTS.format(id=spec.id, module=_module(spec))


class FormatKind(MeasuringKind):
    name: ClassVar[KindName] = KindName.FORMAT
    spec_model = FormatPiece
    folder = "formats"
    declares = "format"
    grammar = _WHOLE

    def signature(self, values: dict[str, JsonValue]) -> Signature:
        return Signature(consumes=(Bytes(),), produces=(Records(shape=values["record"]),))

    def code(self, spec: BaseModel) -> str:
        record = "SequenceRecord"
        return (f'"""{spec.id}: confirmed by its content, read into `{spec.record}` records."""\n\n'
                "from collections.abc import Iterator\nfrom typing import BinaryIO\n\n"
                f"from comeni_inspect.records import Malformed, {record}\n\n\n"
                "def confirms(first: bytes) -> bool:\n"
                + slot(1, "True when these first bytes start like this format; the window may "
                          "end mid-line")
                + f"\n\ndef records(stream: BinaryIO) -> Iterator[{record}]:\n"
                + slot(2, "yield a record per entry; raise Malformed(record number) if broken"))

    def tests(self, spec: BaseModel) -> str:
        return _TESTS.format(id=spec.id, module=_module(spec))


class CodeMeasurerKind(MeasuringKind):
    name: ClassVar[KindName] = KindName.CODE_MEASURER
    spec_model = Measurer
    folder = "measures"
    declares = "measurer"

    def matches(self, declaration):
        """A `measurer.yml` is a code measurer's only when it is `by: code`; `by: tool` is a
        tool's step."""
        return declaration.get("by") == "code"
    grammar = _WHOLE

    def accepts(self, spec: BaseModel) -> list[str]:
        return super().accepts(spec) or (
            [] if spec.by == "code" else ["a code measurer is `by: code`; `by: tool` is a tool "
                                          "measurer"])

    def signature(self, values: dict[str, JsonValue]) -> Signature:
        return Signature(consumes=(Records(shape=values["record"]),),
                         produces=(Measurement(id=values["measures"]),))

    def code(self, spec: BaseModel) -> str:
        return (f'"""{spec.id}: measures `{spec.measures}` over `{spec.record}` records."""\n\n'
                "from comeni_inspect.outcome import Undetermined, Value\n\n\n"
                "class Accumulator:\n"
                "    def __init__(self, decided: dict, files: list[str]) -> None:\n"
                + _indent(slot(1, "keep what `decided` sets; start what you fold"))
                + "\n    def add(self, row) -> None:\n"
                + _indent(slot(2, "fold one row: a record per file of the sample"))
                + "\n    def result(self) -> Value | Undetermined:\n"
                + _indent(slot(3, "a Value with its evidence, or Undetermined with why")))

    def tests(self, spec: BaseModel) -> str:
        return _TESTS.format(id=spec.id, module=_module(spec))

    def extra(self, spec: BaseModel) -> Files:
        return {"piece/golden.yml": b"# - {format: fasta, case: multiline, value: 30}\n[]\n"}


def _module(spec: BaseModel) -> str:
    return spec.entry.rsplit("/", 1)[-1].removesuffix(".py")


def _indent(text: str) -> str:
    return "".join(f"    {line}" if line.strip() else line for line in text.splitlines(True))


CODEC = register(CodecKind())
FORMAT = register(FormatKind())
CODE_MEASURER = register(CodeMeasurerKind())
