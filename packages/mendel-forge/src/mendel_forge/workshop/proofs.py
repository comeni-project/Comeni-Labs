"""How the workshop proves each kind of piece (audit 4, X15): one class per kind, in `PROOFS`.
What a piece is proven on, whether it can be tried on a person's own file and whether a run can
record its missing examples are its proof's; nothing else asks a piece's kind."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from pathlib import Path
from typing import ClassVar

from mendel_forge.pieces.checks import Problem, _problem
from mendel_forge.pieces.kinds import KINDS, KindName, PieceRef
from mendel_forge.workshop.prove import (
    _cases,
    _code_measurer,
    _codec,
    _declaration,
    _format,
    _formats,
    _head,
    _ref,
    _run,
    harness,
)


class Proof(ABC):
    kind: ClassVar[KindName]

    @abstractmethod
    def prove(self, ref: PieceRef, folder: Path, registry: Path) -> list[Problem]:
        """Every golden example of the piece at `folder` that does not hold, against `registry`'s
        other pieces; empty when they all do."""

    def prove_on(self, ref: PieceRef, folder: Path, registry: Path, label: str,
                 data: bytes) -> list[Problem]:
        """A file that is not a fixture (a person's own, read where it lies, named only by
        `label`). Most kinds are proven on public samples only. Nothing is kept."""
        return [_problem(str(folder), f"{label}: a {ref.kind.value} is proven on public samples "
                                      "only", code="MF0540")]

    def record_missing(self, ref: PieceRef, folder: Path,
                       registry: Path) -> tuple[list[str], list[Problem]]:
        """Fixture cases with no `expected.json`, recorded from a run; only a format has them."""
        return [], []

    @staticmethod
    def _unread(folder: Path, label: str) -> list[Problem]:
        # **What the piece or the runner says about a person's file is never repeated**: a
        # piece's own error may quote the file. Only that it did not read it is said.
        return [_problem(str(folder), f"{label}: the piece did not read it", code="MF0540")]

    @staticmethod
    def _sample_name(folder: Path) -> str:
        declared = _declaration(folder)
        return f"sample{declared['extensions'][0]}" if declared.get("extensions") else "sample"


class FormatProof(Proof):
    kind = KindName.FORMAT

    def prove(self, ref, folder, registry):
        return _format(ref, folder.resolve(), registry.resolve())

    def prove_on(self, ref, folder, registry, label, data):
        """A format must read it."""
        folder, registry = folder.resolve(), registry.resolve()
        request, payloads = harness.request_for(registry, folder,
                                                [(self._sample_name(folder), data)], [])
        return self._unread(folder, label) if _run(_head(request), payloads).unreadable else []

    def record_missing(self, ref, folder, registry):
        """A format's fixture cases with no `expected.json` get one, from a run: never one that
        is there, and never a report of the sample refused. What it writes is a person's to read
        before it is a golden example: the paths written, and the samples the piece refused."""
        folder, registry = folder.resolve(), registry.resolve()  # the proof runs from elsewhere
        written: list[str] = []
        refused: list[Problem] = []
        for case in _cases(folder):
            expected = case / "expected.json"
            if expected.exists():
                continue
            request, payloads = harness.request_for(registry, folder, harness.files_of(case), None)
            report = _run(request, payloads)
            if report.unreadable:
                refused.append(_problem(str(folder), f"{case.name}: the piece refused its own "
                                        f"sample ({report.unreadable}); nothing recorded",
                                        code="MF0540"))
                continue
            expected.write_text(report.to_json() + "\n")
            written.append(str(expected.relative_to(folder)))
        return written, refused


class CodecProof(Proof):
    kind = KindName.CODEC

    def prove(self, ref, folder, registry):
        return _codec(ref, folder.resolve(), registry.resolve())

    def prove_on(self, ref, folder, registry, label, data):
        """A codec must open it into a format the registry reads."""
        folder, registry = folder.resolve(), registry.resolve()
        name = self._sample_name(folder)
        for fmt in _formats(registry):
            request, payloads = harness.request_for(registry, fmt, [(name, data)], [])
            request = _head(request.model_copy(update={"codec": _ref(folder)}))
            if not _run(request, payloads).unreadable:
                return []
        return self._unread(folder, label)


class CodeMeasurerProof(Proof):
    kind = KindName.CODE_MEASURER

    def prove(self, ref, folder, registry):
        return _code_measurer(ref, folder.resolve(), registry.resolve())


class ToolProof(Proof):
    """A tool is proven by running its own tests (`run_tests`), not here."""

    kind = KindName.TOOL

    def prove(self, ref, folder, registry):
        return [_problem(str(folder), f"a {ref.kind.value} is not proven here yet",
                         code="MF0540")]


PROOFS: Mapping[KindName, Proof] = {p.kind: p for p in (FormatProof(), CodecProof(),
                                                        CodeMeasurerProof(), ToolProof())}
assert set(PROOFS) == set(KINDS), "a kind of piece with no proof"
