"""Object storage a batch runner stages inputs into (#519, #618).

`ObjectStore` is the one interface a runner uses; each cloud has one implementation, and it is
the only code in Wiener that calls that cloud's storage API. Keys are relative to the store's
prefix, so a runner never joins a bucket name and a key itself.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote

from wiener_api.runners.base import Problem


@dataclass(frozen=True)
class Listed:
    """One object directly in a folder: its name, its key under the store's prefix, its size,
    and a version that changes when its bytes do (an ETag), for the scan's reuse key (#570)."""

    name: str
    key: str
    size: int
    version: str


@dataclass(frozen=True)
class Listing:
    """A folder's own objects and its sub-folders, each sorted by name."""

    files: list[Listed] = field(default_factory=list)
    folders: list[str] = field(default_factory=list)


def _folder(prefix: str) -> str:
    return prefix.strip("/") + "/" if prefix.strip("/") else ""


class StoreError(RuntimeError):
    """A storage call that failed, said without credentials."""


class ObjectStore(ABC):
    """Files under one prefix of one bucket or container."""

    @abstractmethod
    def uri(self, key: str) -> str:
        """The address a task reads `key` at (`s3://bucket/prefix/key`)."""

    @abstractmethod
    def put(self, path: Path, key: str) -> None:
        """Copy a local file to `key`, replacing what is there."""

    @abstractmethod
    def size(self, key: str) -> int | None:
        """How many bytes `key` holds; `None` when there is no such object."""

    def exists(self, key: str) -> bool:
        """Whether `key` holds an object."""
        return self.size(key) is not None

    @abstractmethod
    def delete(self, prefix: str) -> int:
        """Delete every object under `prefix`; how many were deleted."""

    @abstractmethod
    def list(self, prefix: str) -> Listing:
        """The objects directly under `prefix` and its sub-folders, as a data source shows them."""

    @abstractmethod
    def head(self, key: str, size: int) -> bytes:
        """The first `size` bytes of `key`, read and nothing more: what the scan measures."""

    @abstractmethod
    def signed_url(self, key: str, ttl: timedelta) -> str:
        """An HTTPS link that reads `key` and nothing else, for `ttl`, with no key in it (#651).
        Computed here, never checked against the cloud: a wrong key signs a link that fails."""

    def check(self) -> list[Problem]:
        """Write, read and delete one object, so Settings → Check proves this store works."""
        import tempfile

        probe = ".comeni-check"
        try:
            with tempfile.NamedTemporaryFile() as tmp:
                tmp.write(b"comeni")
                tmp.flush()
                self.put(Path(tmp.name), probe)
            if not self.exists(probe):
                return [Problem("a file written to the store could not be found again")]
            self.delete(probe)
        except StoreError as failed:
            return [Problem(str(failed))]
        return []


class MemoryStore(ObjectStore):
    """Objects in a dict: the runner tests' store, and the second implementation the store's
    contract tests hold to the same behaviour as S3."""

    def __init__(self, base: str = "mem://bucket/prefix"):
        self.base = base.rstrip("/")
        self.objects: dict[str, bytes] = {}

    def uri(self, key: str) -> str:
        return f"{self.base}/{key}"

    def put(self, path: Path, key: str) -> None:
        self.objects[key] = Path(path).read_bytes()

    def size(self, key: str) -> int | None:
        return len(self.objects[key]) if key in self.objects else None

    def delete(self, prefix: str) -> int:
        gone = [k for k in self.objects if k == prefix or k.startswith(prefix.rstrip("/") + "/")]
        for key in gone:
            del self.objects[key]
        return len(gone)

    def list(self, prefix: str) -> Listing:
        base = _folder(prefix)
        files, folders = [], set()
        for key, data in self.objects.items():
            if not key.startswith(base):
                continue
            rest = key[len(base):]
            if "/" in rest:
                folders.add(rest.split("/", 1)[0])
            else:
                import hashlib

                files.append(Listed(name=rest, key=key, size=len(data),
                                    version=hashlib.md5(data).hexdigest()))  # noqa: S324
        return Listing(files=sorted(files, key=lambda f: f.name), folders=sorted(folders))

    def head(self, key: str, size: int) -> bytes:
        if key not in self.objects:
            raise StoreError(f"no object {key}")
        return self.objects[key][:size]

    def signed_url(self, key: str, ttl: timedelta) -> str:
        where = self.base.split("://", 1)[-1]
        return (f"https://memory.invalid/{quote(where)}/{quote(key)}"
                f"?expires={int(ttl.total_seconds())}")
