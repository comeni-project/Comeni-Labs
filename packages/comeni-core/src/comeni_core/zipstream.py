"""A zip written as it is sent, so a download of any size needs no disk and little memory.

The same entries are the same bytes: every entry carries the zip epoch as its date, and they are
written in the order given. The last entry lists the sha256 of each of the others, for
`sha256sum -c SHA256SUMS`.

**A file that changes while it is read breaks the stream.** The archive's directory is written
last, so what was received is not a zip, rather than a valid one with a short file in it.
"""

import hashlib
import io
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

CHECKSUMS = "SHA256SUMS"
_EPOCH = (1980, 1, 1, 0, 0, 0)
_CHUNK = 1 << 20


@dataclass(frozen=True)
class Entry:
    """One file of an archive: its name there, and its bytes or the file that holds them."""

    name: str
    source: bytes | Path
    executable: bool = False


class _Outbox(io.RawIOBase):
    """Where `ZipFile` writes. It cannot seek, so each entry's size and checksum follow its
    data, and nothing already handed over is ever needed again."""

    def __init__(self) -> None:
        self._parts: list[bytes] = []

    def writable(self) -> bool:
        return True

    def write(self, data) -> int:
        self._parts.append(bytes(data))
        return len(data)

    def take(self) -> bytes:
        taken = b"".join(self._parts)
        self._parts.clear()
        return taken


def stream(entries: Iterable[Entry], chunk: int = _CHUNK) -> Iterator[bytes]:
    """The archive, in parts. `ValueError` for a name that repeats or leaves the archive;
    `OSError` for a file that is gone or changes while it is read."""
    entries = list(entries)
    _check([entry.name for entry in entries])
    out = _Outbox()
    sums: list[str] = []
    archive = zipfile.ZipFile(out, "w")
    for entry in entries:
        digest = hashlib.sha256()
        with archive.open(_info(entry), "w", force_zip64=isinstance(entry.source, Path)) as into:
            for part in _parts(entry.source, chunk):
                digest.update(part)
                into.write(part)
                if ready := out.take():
                    yield ready
        sums.append(f"{digest.hexdigest()}  {entry.name}\n")
    archive.writestr(_info(Entry(CHECKSUMS, b"")), "".join(sums))
    archive.close()
    yield out.take()


def _check(names: list[str]) -> None:
    seen = {CHECKSUMS}
    for name in names:
        path = PurePosixPath(name)
        if not name or path.is_absolute() or ".." in path.parts:
            raise ValueError(f"{name!r} is not a name inside an archive")
        if name in seen:
            raise ValueError(f"{name!r} is in the archive twice")
        seen.add(name)


def _info(entry: Entry) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(entry.name, date_time=_EPOCH)
    # Data files are mostly compressed already; deflating them again only costs time.
    info.compress_type = (zipfile.ZIP_STORED if isinstance(entry.source, Path)
                          else zipfile.ZIP_DEFLATED)
    info.external_attr = (0o755 if entry.executable else 0o644) << 16
    return info


def _parts(source: bytes | Path, chunk: int) -> Iterator[bytes]:
    if isinstance(source, bytes):
        yield source
        return
    expected = source.stat().st_size
    read = 0
    with source.open("rb") as handle:
        while part := handle.read(chunk):
            read += len(part)
            yield part
    if read != expected:
        raise OSError(f"{source.name} changed while it was being read")
