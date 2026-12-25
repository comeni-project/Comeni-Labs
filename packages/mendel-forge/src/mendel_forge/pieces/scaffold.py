"""**Template method**: a measuring kind's scaffold is the same four parts in every kind (its
declaration, its code, its tests, its samples); each kind fills the parts in.

The code is numbered slots, `# TODO(n):`, that raise until written: the only places a person or
the agent writes. Everything else is generated from the spec, so a piece's files never disagree
with what it declares."""

import re
from pathlib import PurePosixPath
from typing import ClassVar

import yaml
from comeni_core.diagnostics import coded
from pydantic import BaseModel, JsonValue

from mendel_forge.pieces.files import Files, Sample
from mendel_forge.pieces.kinds import Grammar, KindName, PieceRef, Signature
from mendel_forge.proposals.draft import Refused


class MeasuringKind:
    """A kind whose pieces live under `measurers/<folder>/<id>/` with a `piece/` of code."""

    name: ClassVar[KindName]
    spec_model: ClassVar[type[BaseModel]]
    folder: ClassVar[str]
    declares: ClassVar[str]
    grammar: ClassVar[Grammar]
    work: ClassVar[str] = "measuring"
    pairs_with: ClassVar[frozenset[KindName]] = frozenset()

    def matches(self, declaration: dict) -> bool:
        return True

    def place(self, ref: PieceRef) -> PurePosixPath:
        """Its folder in the registry. `Refused` (`MF0538`) for an id that is not a folder name
        (`[a-z0-9_]`, at most 64): an id never names a path elsewhere."""
        if not _ID.fullmatch(ref.id):
            raise Refused(coded("MF0538", f"{ref.id!r} is not a {self.name.value}'s id: lowercase "
                                          "letters, digits and '_', at most 64"))
        return PurePosixPath("measurers") / self.folder / ref.id

    def signature(self, values: dict[str, JsonValue]) -> Signature:
        raise NotImplementedError

    def accepts(self, spec: BaseModel) -> list[str]:
        """Why this kind cannot scaffold `spec`; empty when it can."""
        return [] if isinstance(spec, self.spec_model) else [
            f"a {self.name.value} is declared by {self.spec_model.__name__}"]

    def code(self, spec: BaseModel) -> str:
        raise NotImplementedError

    def tests(self, spec: BaseModel) -> str:
        raise NotImplementedError

    def extra(self, spec: BaseModel) -> Files:
        """Files a kind adds beyond the four parts (a code measurer's `golden.yml`)."""
        return {}

    def samples(self, spec: BaseModel, samples: tuple[Sample, ...]) -> Files:
        """Public samples become fixtures. A person's own file never does: a fixture is bound
        for the public registry."""
        return {f"piece/fixtures/{s.case}/{s.name}": s.data for s in samples
                if s.origin == "public"}

    def declaration(self, spec: BaseModel) -> bytes:
        data = {"declares": self.declares, **spec.model_dump(mode="json", exclude_defaults=False)}
        return yaml.safe_dump(data, sort_keys=False).encode()

    def scaffold(self, spec: BaseModel, samples: tuple[Sample, ...] = ()) -> Files:
        """The piece's files, by path under the registry. `Refused` (`MF0539`) when the spec is
        not this kind's."""
        problems = self.accepts(spec)
        if problems:
            raise Refused(coded("MF0539", f"{spec.id}: " + "; ".join(problems)))
        root = self.place(PieceRef(kind=self.name, id=spec.id))
        entry = PurePosixPath(spec.entry)
        parts: Files = {
            f"{self.declares}.yml": self.declaration(spec),
            str(entry): self.code(spec).encode(),
            str(entry.parent / f"test_{entry.stem}.py"): self.tests(spec).encode(),
            **self.extra(spec),
            **self.samples(spec, samples),
        }
        return {str(root / path): content for path, content in sorted(parts.items())}


    # --- Files as items, and back (forge plan for #524, slice 3) ----------------------------

    def items(self, files: Files) -> dict[str, str]:
        """The piece's files (relative to its folder) as items, each the file's text: its
        declaration, `code:` and `tests:` under `piece/`, `golden`, and `expected:<case>`.
        Fixture samples are not items: they stay files."""
        out: dict[str, str] = {}
        for path, content in sorted(files.items()):
            key = self._key(PurePosixPath(path))
            if key is not None:
                out[key] = content.decode()
        return out

    def _key(self, p: PurePosixPath) -> str | None:
        if p == PurePosixPath(f"{self.declares}.yml"):
            return "declaration"
        if p.parts[:1] == ("piece",) and len(p.parts) == 2 and p.suffix == ".py":
            return f"{'tests' if p.name.startswith('test_') else 'code'}:{p.name}"
        if p == PurePosixPath("piece/golden.yml"):
            return "golden"
        if p.parts[:2] == ("piece", "fixtures") and p.name == "expected.json" \
                and len(p.parts) == 4:
            return f"expected:{p.parts[2]}"
        return None

    def files(self, values: dict[str, str]) -> Files:
        """The piece's files from its items' values, relative to its folder."""
        out: Files = {}
        for key, value in sorted(values.items()):
            if value is None:
                continue
            piece, _, name = key.partition(":")
            path = {"declaration": f"{self.declares}.yml", "golden": "piece/golden.yml",
                    "code": f"piece/{name}", "tests": f"piece/{name}",
                    "expected": f"piece/fixtures/{name}/expected.json"}[piece]
            out[path] = str(value).encode()
        return out


_ID = re.compile(r"[a-z0-9_]{1,64}")


def slot(n: int, what: str) -> str:
    """One numbered slot: what to write, and a raise until it is written."""
    return f"    # TODO({n}): {what}\n    raise NotImplementedError(\"TODO({n})\")\n"
