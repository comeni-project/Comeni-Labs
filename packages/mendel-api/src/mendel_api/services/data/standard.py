"""Standard references, downloaded once per machine (#514; safety audit D4).

**What is on disk is the state.** A set lives at `<reference root>/<set>/`. It is *ready* when
`manifest.json` lists each of its files with the sha256 the registry pins and each file is there;
*downloading* while the worker's `progress.json` keeps moving; *failed* when `failed.json` says
why. Nothing is kept in a table, so deleting a set's folder by hand is safe: it reads as absent.

**Nothing is used before its checksum matches.** A file is streamed into `.part`, hashed as it
arrives, stopped if it grows past the size the registry declares, deleted on a mismatch, and only
then unpacked and renamed into place. The manifest is written last.

Only Mendel's worker writes here (the root is mounted read-write there alone); the API reads.
"""

import gzip
import hashlib
import json
import shutil
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

import httpx
from comeni_core.declared.vocabulary import StandardSet
from pydantic import BaseModel

MANIFEST, PROGRESS, FAILED = "manifest.json", "progress.json", "failed.json"
STALE = timedelta(minutes=2)
"""A `progress.json` not written for this long is a download that stopped (a worker restart)."""
ROOM = 5
"""Free space needed, as a multiple of the set's size: gzip expands a genome about four-fold."""
CHUNK = 1024 * 1024


class StandardState(BaseModel):
    state: Literal["absent", "downloading", "ready", "failed"]
    done: int = 0
    total: int = 0
    why: str = ""


class StandardFileView(BaseModel):
    type_id: str
    name: str
    size: int
    licence: str
    path: str | None = None
    """Where it is on this machine, once the set is ready."""


class StandardView(BaseModel):
    set: str
    label: str
    size: int
    files: list[StandardFileView]
    status: StandardState


class Failed(RuntimeError):
    """A download that stopped, with the reason a person reads."""


def _now() -> datetime:
    return datetime.now(UTC)


def _read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def _write(path: Path, value: dict) -> None:
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(value, sort_keys=True))
    part.replace(path)


def state(root: Path, standard: StandardSet) -> StandardState:
    folder = root / standard.set
    manifest = _read(folder / MANIFEST) or {}
    pinned = manifest.get("files", {})
    if all(pinned.get(f.name) == f.file.sha256 and (folder / f.name).is_file()
           for f in standard.files):
        return StandardState(state="ready", done=standard.size, total=standard.size)
    progress = _read(folder / PROGRESS)
    if progress is not None:
        moved = datetime.fromisoformat(progress["at"])
        if _now() - moved <= STALE:
            return StandardState(state="downloading", done=progress["done"],
                                 total=standard.size)
        return StandardState(state="failed", why="the download stopped before it finished; "
                                                 "try again")
    failed = _read(folder / FAILED)
    if failed is not None:
        return StandardState(state="failed", why=failed.get("why", "the download failed"))
    return StandardState(state="absent", total=standard.size)


def view(root: Path | None, standard: StandardSet) -> StandardView:
    status = state(root, standard) if root is not None else StandardState(state="absent")
    ready = status.state == "ready"
    return StandardView(
        set=standard.set, label=standard.label, size=standard.size, status=status,
        files=[StandardFileView(type_id=f.type_id, name=f.name, size=f.file.size,
                                licence=f.file.licence,
                                path=str(root / standard.set / f.name) if ready and root else None)
               for f in standard.files])


def _fetch(client: httpx.Client, url: str, part: Path, limit: int,
           moved: Callable[[int], None]) -> str:
    """Stream into `part`, hashing; refuse more bytes than declared. Returns the sha256."""
    digest, got = hashlib.sha256(), 0
    with client.stream("GET", url) as response:
        if response.status_code != 200:
            raise Failed(f"{url} answered {response.status_code}")
        with part.open("wb") as out:
            for chunk in response.iter_bytes(CHUNK):
                got += len(chunk)
                if got > limit:
                    raise Failed(f"{url} sent more than the {limit} bytes the registry declares")
                digest.update(chunk)
                out.write(chunk)
                moved(len(chunk))
    return digest.hexdigest()


def download(root: Path, standard: StandardSet, *, client: httpx.Client | None = None) -> None:
    """Fetch, verify and unpack every file of a set. Raises `Failed`, having written why."""
    folder = root / standard.set
    folder.mkdir(parents=True, exist_ok=True)
    for stale in (FAILED, PROGRESS):
        (folder / stale).unlink(missing_ok=True)
    done = 0

    def moved(n: int) -> None:
        nonlocal done
        before, done = done, done + n
        if before // (16 * CHUNK) != done // (16 * CHUNK):
            _write(folder / PROGRESS, {"done": done, "at": _now().isoformat()})

    owned = client is None
    client = client or httpx.Client(timeout=httpx.Timeout(60.0), follow_redirects=False)
    try:
        free = shutil.disk_usage(root).free
        if free < ROOM * standard.size:
            raise Failed(f"this needs about {ROOM * standard.size // 2**20} MiB free under the "
                         f"reference folder and {free // 2**20} MiB are free")
        _write(folder / PROGRESS, {"done": 0, "at": _now().isoformat()})
        pinned = {}
        for entry in standard.files:
            pinned_file = entry.file
            raw = folder / (pinned_file.url.rsplit("/", 1)[-1] + ".part")
            try:
                got = _fetch(client, pinned_file.url, raw, pinned_file.size, moved)
                if got != pinned_file.sha256:
                    raise Failed(f"{entry.name} does not match the registry's checksum "
                                 f"(expected {pinned_file.sha256[:12]}…, got {got[:12]}…), so "
                                 "it was deleted")
                final = folder / entry.name
                unpacked = final.with_name(final.name + ".part")
                if pinned_file.unpack == "gzip":
                    with gzip.open(raw, "rb") as src, unpacked.open("wb") as out:
                        shutil.copyfileobj(src, out, CHUNK)
                    raw.unlink()
                else:
                    raw.replace(unpacked)
                unpacked.replace(final)
                pinned[entry.name] = got
            finally:
                raw.unlink(missing_ok=True)
                (folder / (entry.name + ".part")).unlink(missing_ok=True)
        _write(folder / MANIFEST, {"set": standard.set, "files": pinned,
                                   "downloaded_at": _now().isoformat()})
    except (Failed, httpx.HTTPError, OSError) as stopped:
        why = str(stopped) if isinstance(stopped, Failed) else f"the download failed: {stopped}"
        _write(folder / FAILED, {"why": why, "at": _now().isoformat()})
        raise Failed(why) from None
    finally:
        (folder / PROGRESS).unlink(missing_ok=True)
        if owned:
            client.close()
