"""Object storage a batch runner stages inputs into (#519, #618).

`ObjectStore` is the one interface a runner uses; each cloud has one implementation, and it is
the only code in Wiener that calls that cloud's storage API. Keys are relative to the store's
prefix, so a runner never joins a bucket name and a key itself.
"""

from abc import ABC, abstractmethod
from pathlib import Path

from wiener_api.runners.base import Problem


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
    def exists(self, key: str) -> bool:
        """Whether `key` holds an object."""

    @abstractmethod
    def delete(self, prefix: str) -> int:
        """Delete every object under `prefix`; how many were deleted."""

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

    def exists(self, key: str) -> bool:
        return key in self.objects

    def delete(self, prefix: str) -> int:
        gone = [k for k in self.objects if k == prefix or k.startswith(prefix.rstrip("/") + "/")]
        for key in gone:
            del self.objects[key]
        return len(gone)
