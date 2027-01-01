"""The folders Comeni may read (`MENDEL_DATA_ROOTS`), and the one check every path passes.

**Resolve, then compare.** A path is resolved strictly (it must exist, and every `..` and
symlink is followed) and must then sit under a resolved root. Comparing the path as written would
let `root/../etc` or a symlink inside a root reach anywhere on the machine.
"""

import os
from pathlib import Path
from typing import Literal

from comeni_core.diagnostics import coded
from pydantic import BaseModel, Field


class Looks(BaseModel):
    """How many of a folder's files are of one kind, by extension (`kinds.looks_like`)."""

    type_id: str
    count: int


class Folder(BaseModel):
    name: str
    path: str
    files: int
    folders: int = 0
    """How many subfolders it has: none, and the tree shows nothing to open."""
    looks_like: list[Looks] = []
    """Its files counted by kind (`kinds.looks_like`), filled by the route."""


class FolderFile(BaseModel):
    name: str
    size: int
    type_id: str | None = None


class FolderListing(BaseModel):
    path: str | None
    """The folder listed; `None` for the roots themselves."""
    folders: list[Folder]
    files: int
    entries: list[FolderFile] = []


def inside_roots(path: str | Path, roots: list[Path]) -> Path:
    """`path`, resolved, when it is inside one of `roots`; otherwise a coded refusal."""
    if not roots:
        raise ValueError(coded("MI0222", "no data folders are configured on this installation"))
    try:
        resolved = Path(path).resolve(strict=True)
    except (OSError, RuntimeError):
        raise ValueError(coded("MI0221", f"{path} is not a folder Comeni can read")) from None
    for root in roots:
        try:
            if resolved.is_relative_to(root.resolve(strict=True)):
                return resolved
        except OSError:
            continue
    raise ValueError(coded("MI0221", f"{path} is not a folder Comeni can read"))


def inside_folder(path: str | Path, roots: list[Path]) -> Path:
    """`path`, resolved, when it is a folder inside one of `roots`; a file is refused too."""
    resolved = inside_roots(path, roots)
    if not resolved.is_dir():
        raise ValueError(coded("MI0221", f"{path} is not a folder Comeni can read"))
    return resolved


def _visible(entries):
    return [e for e in entries if not e.name.startswith(".")]


def _count(folder: Path) -> tuple[int, int]:
    """Files and subfolders, hidden ones left out."""
    try:
        with os.scandir(folder) as entries:
            visible = _visible(entries)
            return (sum(1 for e in visible if e.is_file()), sum(1 for e in visible if e.is_dir()))
    except OSError:
        return (0, 0)


def list_folder(path: Path | str | None, roots: list[Path], *, offset: int = 0) -> FolderListing:
    """A folder's subfolders, each with how many files it holds, and its own file count. Hidden
    entries are left out. `None` lists the roots."""
    if path is None:
        if not roots:
            raise ValueError(coded("MI0222", "no data folders are configured on this installation"))
        found = [r.resolve() for r in roots if r.is_dir()]
        return FolderListing(path=None, files=0, folders=[
            Folder(name=r.name or str(r), path=str(r), files=_count(r)[0], folders=_count(r)[1])
            for r in found])
    folder = inside_folder(path, roots)
    try:
        with os.scandir(folder) as entries:
            visible = _visible(entries)
            file_entries = []
            for entry in sorted(visible, key=lambda e: e.name):
                try:
                    resolved = inside_roots(entry.path, roots)
                    if resolved.is_file():
                        file_entries.append(entry)
                except (ValueError, OSError):
                    continue
            files = len(file_entries)
            metadata = []
            for entry in file_entries[offset:offset + 200]:
                try:
                    metadata.append(FolderFile(name=entry.name, size=entry.stat().st_size))
                except OSError:
                    continue
            subs = []
            for e in visible:
                # A subfolder that is a link out of the roots is not listed, nor looked into.
                try:
                    inside = inside_folder(e.path, roots)
                except ValueError:
                    continue
                files_in, folders_in = _count(inside)
                subs.append(Folder(name=e.name, path=str(inside), files=files_in,
                                   folders=folders_in))
    except PermissionError:
        raise ValueError(coded("MI0221", f"{path} is not a folder Comeni can read")) from None
    return FolderListing(path=str(folder), files=files, entries=metadata,
                         folders=sorted(subs, key=lambda f: f.name))


# ═══ Finding a drop (drop-to-start spec) ═══════════════════════════════════════════════════════

class DroppedFile(BaseModel):
    path: str = Field(max_length=1024)
    """Its path inside the dropped folder, or its own name when a file was dropped."""
    size: int = Field(ge=0)


class Dropped(BaseModel):
    """What a browser can say about something dropped on the page: its kind, its name, and some of
    its files by path and size. Never where it is, and never its contents."""

    kind: Literal["folder", "file"]
    name: str = Field(min_length=1, max_length=255)
    files: list[DroppedFile] = Field(default=[], max_length=50)


class Located(BaseModel):
    name: str
    kind: Literal["folder", "file"]
    folders: list[str]
    """The folders under the roots it matches, sorted: for a file, the folder it is in."""


class Found(BaseModel):
    items: list[Located]
    complete: bool
    """`False` when the walk stopped at its limit before looking everywhere."""


DEPTH, MOST_FOLDERS, MOST_SECONDS = 8, 100_000, 5.0
"""How far a drop is looked for: hidden folders are skipped, and a very large tree is not walked
to its end, so the page answers in seconds and says when it stopped early."""


def locate(dropped: list[Dropped], roots: list[Path]) -> Found:
    """Each dropped thing's folders under `roots`, found by name and checked by its files' names and
    sizes: a browser gives nothing more, and nothing is copied. One walk serves every item."""
    import time

    wanted = {d.name for d in dropped if d.kind == "folder"}
    files = {d.name for d in dropped if d.kind == "file"}
    seen: dict[str, set[Path]] = {d.name: set() for d in dropped}
    walked, started, complete = 0, time.monotonic(), True
    for root in roots:
        try:
            base = root.resolve(strict=True)
        except OSError:
            continue
        for folder, subfolders, names in os.walk(base):
            walked += 1
            if walked > MOST_FOLDERS or time.monotonic() - started > MOST_SECONDS:
                complete = False
                break
            here = Path(folder)
            subfolders[:] = [] if len(here.relative_to(base).parts) >= DEPTH else sorted(
                s for s in subfolders if not s.startswith("."))
            if here.name in wanted:
                seen[here.name].add(here)
            for name in files.intersection(names):
                seen[name].add(here)
        if not complete:
            break
    return Found(items=[Located(name=d.name, kind=d.kind,
                                folders=sorted(str(f) for f in seen[d.name] if _holds(f, d)))
                        for d in dropped], complete=complete)


def _holds(folder: Path, dropped: Dropped) -> bool:
    """Whether `folder` holds every file the drop named, each at the same size."""
    for file in dropped.files:
        path = folder / file.path
        try:
            inside = path.resolve(strict=True).is_relative_to(folder)
            if not inside or path.stat().st_size != file.size:
                return False
        except OSError:
            return False
    return True
