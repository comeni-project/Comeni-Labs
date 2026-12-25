"""A tool: an nf-core module adapted into a registry contract, the forge's first kind of piece.
It wraps what the forge already does: the draft's keys and dependencies, the contract's ports."""

from pathlib import PurePosixPath

from pydantic import JsonValue

from mendel_forge.pieces.kinds import FileType, Grammar, KindName, PieceRef, Signature, register
from mendel_forge.proposals.draft import DEPENDS, KEY, Piece


class ToolKind:
    name = KindName.TOOL
    work = "tool"
    pairs_with: frozenset[KindName] = frozenset()

    def matches(self, declaration: dict) -> bool:
        return True
    grammar = Grammar(key=KEY, pieces=frozenset(p.value for p in Piece),
                      depends={p.value: frozenset(d.value for d in deps)
                               for p, deps in DEPENDS.items()})

    def signature(self, values: dict[str, JsonValue]) -> Signature:
        def types(prefix: str) -> tuple[FileType, ...]:
            return tuple(FileType(type_id=v["type_id"]) for k, v in sorted(values.items())
                         if k.startswith(prefix) and isinstance(v, dict) and v.get("type_id"))
        return Signature(consumes=types("contract:input:"), produces=types("contract:output:"))

    def place(self, ref: PieceRef) -> PurePosixPath:
        return PurePosixPath("tools/nf-core") / ref.id


TOOL = register(ToolKind())
