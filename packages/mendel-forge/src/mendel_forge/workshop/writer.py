"""Write a piece's files (forge plan for #524). **Never in place**: a folder that already holds
files is left alone, and what would change is shown as a diff. A path is refused (`MF0541`) when
it leaves the folder it was given, or passes through a symbolic link."""

import difflib
from pathlib import Path, PurePosixPath

from comeni_core.diagnostics import coded

from mendel_forge.pieces.files import Files
from mendel_forge.proposals.draft import Refused


def _refuse(why: str) -> Refused:
    return Refused(coded("MF0541", why))


def _inside(dest: Path, base: Path) -> Path:
    """`dest` under `base`, with no symbolic link on the way and nothing outside it."""
    base = base.resolve()
    if dest.is_absolute() or ".." in dest.parts:
        raise _refuse(f"{dest} is not a folder inside {base}")
    walked = base
    for part in dest.parts:
        walked = walked / part
        if walked.is_symlink():
            raise _refuse(f"{walked} is a symbolic link")
    return base / dest


def _safe(relative: str) -> PurePosixPath:
    path = PurePosixPath(relative)
    if path.is_absolute() or ".." in path.parts:
        raise _refuse(f"{relative} would leave the piece's folder")
    return path


def _diff(files: Files, target: Path) -> str:
    out = []
    held = {str(p.relative_to(target)) for p in target.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts}
    for relative in sorted(set(files) | held):
        new = files.get(relative)
        path = target / relative
        old = path.read_bytes() if path.is_file() else None
        if old == new:
            continue
        out += difflib.unified_diff(
            (old or b"").decode(errors="replace").splitlines(True),
            (new or b"").decode(errors="replace").splitlines(True),
            fromfile=f"a/{relative}" if old is not None else "/dev/null",
            tofile=f"b/{relative}" if new is not None else "/dev/null")
    return "".join(out)


def write(files: Files, dest: Path, *, base: Path, diff: bool) -> str:
    """Write `files` (relative to the piece's folder) into `dest`, a folder under `base`; the
    diff against what `dest` holds when it already holds files (nothing written then). Without
    `diff`, a folder with files is refused."""
    for relative in files:
        _safe(relative)
    target = _inside(dest, base)
    if target.exists() and any(target.iterdir()):
        if not diff:
            raise _refuse(f"{dest} already holds files: ask for --diff to see what would "
                          "change; nothing is overwritten")
        return _diff(files, target)
    for relative, content in sorted(files.items()):
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return ""
