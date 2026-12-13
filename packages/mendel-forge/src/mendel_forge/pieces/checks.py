"""Static checks of a piece (forge plan for #524): the rules the registry's lint and guards hold
every piece to, read from its files before anything runs it. **Composable**: each check is a
small function in `CHECKS`; a new rule is one more function. Every problem is `MF0539` and carries
the code's fix, so a person and an agent read the same advice."""

from collections.abc import Callable
from pathlib import PurePosixPath

import yaml
from comeni_core import yaml_strict
from comeni_core.diagnostics import spec_for
from mendel_compiler.registry_lint import piece_problems
from pydantic import BaseModel, ConfigDict, ValidationError

from mendel_forge.pieces.files import Files
from mendel_forge.pieces.kinds import PieceRef, kind_of


class Problem(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    says: str
    where: str
    fix: str


def _problem(where: str, says: str, code: str = "MF0539") -> Problem:
    return Problem(code=code, says=says, where=where, fix=spec_for(code).fix.strip())


class _Piece:
    """A piece's files, read once for the checks."""

    def __init__(self, ref: PieceRef, files: Files) -> None:
        self.kind = kind_of(ref.kind)
        self.root = self.kind.place(ref)
        self.files = files
        self.declaration_path = str(self.root / f"{self.kind.declares}.yml")
        self.spec = None
        self.error = None
        raw = files.get(self.declaration_path)
        if raw is None:
            self.error = "there is no declaration"
            return
        try:
            data = yaml_strict.loads(raw.decode(errors="replace")) or {}
            data.pop("declares", None)
            self.spec = self.kind.spec_model.model_validate(data)
        except (yaml.YAMLError, ValidationError, ValueError) as error:
            self.error = f"it does not load: {str(error).splitlines()[0]}"

    def code(self) -> dict[str, str]:
        """Every `.py` under `piece/`, its tests and fixtures excepted, and its entry always:
        an entry named like a test is still the code that runs."""
        found = {}
        if self.spec is not None:
            entry = str(self.root / self.spec.entry)
            if entry in self.files:
                found[entry] = self.files[entry].decode(errors="replace")
        for path, content in self.files.items():
            p = PurePosixPath(path)
            if p.suffix == ".py" and "piece" in p.parts and not p.name.startswith("test_") \
                    and "fixtures" not in p.parts:
                found[path] = content.decode(errors="replace")
        return found


def _declaration(piece: _Piece, strict: bool) -> list[Problem]:
    others = sorted(p for p in piece.files if PurePosixPath(p).parent == piece.root
                    and p.endswith(".yml") and p != piece.declaration_path)
    if others:
        return [_problem(others[0], "one declaration per piece: move other YAML into piece/")]
    if piece.error:
        return [_problem(piece.declaration_path, f"the declaration {piece.error}")]
    if piece.spec.id != piece.root.name:
        return [_problem(piece.declaration_path, f"its id is {piece.spec.id!r} but its folder "
                                                  f"is {piece.root.name!r}")]
    return []


def _entry(piece: _Piece, strict: bool) -> list[Problem]:
    if piece.spec is None:
        return []
    entry = str(piece.root / piece.spec.entry)
    where = PurePosixPath(piece.spec.entry)
    if where.name.startswith("test_") or "fixtures" in where.parts:
        return [_problem(entry, f"its entry {piece.spec.entry} is named like a test or a "
                                "fixture: name the code apart from them")]
    return [] if entry in piece.files else [_problem(entry, f"its entry {piece.spec.entry} is "
                                                            "not there")]


def _imports(piece: _Piece, strict: bool) -> list[Problem]:
    return [_problem(path, f"it reaches past the allowlist: {', '.join(reached)}")
            for path, code in sorted(piece.code().items())
            if (reached := piece_problems(code))]


def _tests(piece: _Piece, strict: bool) -> list[Problem]:
    tests = [c for p, c in piece.files.items()
             if PurePosixPath(p).name.startswith("test_") and p.endswith(".py")]
    if any(b"def test_" in c for c in tests):
        return []
    return [_problem(str(piece.root / "piece"), "it has no test: a `test_*.py` with a "
                                                 "`def test_`")]


def _todos(piece: _Piece, strict: bool) -> list[Problem]:
    if not strict:
        return []
    return [_problem(path, f"line {n}: {line.strip().lstrip('# ')}")
            for path, code in sorted(piece.code().items())
            for n, line in enumerate(code.splitlines(), 1) if "# TODO(" in line]


CHECKS: list[Callable[[_Piece, bool], list[Problem]]] = [
    _declaration, _entry, _imports, _tests, _todos]


def check(ref: PieceRef, files: Files, *, strict: bool) -> list[Problem]:
    """Every rule `files` breaks, sorted; empty when it keeps them all. With `strict`, a slot not
    yet written is a problem too."""
    piece = _Piece(ref, files)
    return sorted((p for rule in CHECKS for p in rule(piece, strict)),
                  key=lambda p: (p.where, p.says))
