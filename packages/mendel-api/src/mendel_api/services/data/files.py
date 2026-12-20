"""A file Data reads, wherever it is (#516): on this machine under a data root, or an object in a
cloud data source that Wiener holds the keys to.

A `FileReader` opens one file; what is kept of it is a `DataFile` (`comeni_core.data.dataset`), with
a stamp that changes when its bytes do. **A local file reads exactly as
it always has**: opened without following a link, a regular file only, and its reuse key the
same as before, so nothing scanned earlier is measured again. A cloud file asks Wiener for its
head, capped at the scan's 4 MB; Mendel never holds a source's keys.
"""

import os
import stat
from abc import ABC, abstractmethod
from pathlib import Path, PurePosixPath

import httpx
from comeni_core.data.dataset import DataFile

CLOUD = ("s3://", "az://")


def is_cloud(uri: str) -> bool:
    return uri.startswith(CLOUD)


class CloudError(OSError):
    """A cloud file that could not be listed or read: an `OSError`, so the scan treats it as it
    treats a local file that went away."""


class FileReader(ABC):
    """Reads one file of an analysis's data, wherever it is."""

    def __init__(self, uri: str, name: str | None = None, folder: str | None = None):
        self.uri = uri
        where = PurePosixPath(uri)
        self.name = name or where.name
        """The name it was found under: a link's own, never its target's."""
        self.folder = folder or str(where.parent)

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.uri!r})"

    def __str__(self) -> str:
        return self.uri

    @property
    def folder_name(self) -> str:
        return PurePosixPath(self.folder).name

    def record(self) -> DataFile:
        """What is kept of it. Raises `OSError` for a file that is gone."""
        return DataFile(at=self.uri, name=self.name, folder=self.folder, size=self.size(),
                        stamp=self.stamp())

    @abstractmethod
    def size(self) -> int:
        """Bytes; raises `OSError` for a file that is gone."""

    @abstractmethod
    def stamp(self) -> str:
        """What changes when its bytes do, compared before a run."""

    @abstractmethod
    def key_part(self) -> list:
        """What identifies this exact content for the reuse key: changes when the bytes do."""

    @abstractmethod
    def head(self, size: int) -> bytes:
        """The first `size` bytes, read and nothing more."""


def local_stamp(found: os.stat_result) -> str:
    return f"{found.st_size}:{found.st_mtime_ns}"


class LocalFile(FileReader):
    """A file under a data root: today's reading, unchanged."""

    def __init__(self, path: Path, name: str | None = None, folder: str | None = None):
        super().__init__(str(path), name, folder)
        self.path = path
        self._stat: os.stat_result | None = None

    def _stat_once(self) -> os.stat_result:
        if self._stat is None:
            self._stat = self.path.stat()
        return self._stat

    def stamp(self) -> str:
        return local_stamp(self._stat_once())

    def size(self) -> int:
        return self._stat_once().st_size

    def key_part(self) -> list:
        st = self._stat_once()
        return [str(self.path), st.st_size, st.st_mtime_ns, st.st_ino]

    def head(self, size: int) -> bytes:
        """Opened without following a link, and checked to be a regular file on the open
        descriptor, so nothing swapped in after the check is read, and a FIFO or device cannot
        hang the scan."""
        fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise OSError(f"{self.path.name} is not a regular file")
            with os.fdopen(fd, "rb", closefd=False) as handle:
                return handle.read(size)
        finally:
            os.close(fd)


class CloudFile(FileReader):
    """An object in a cloud data source, as Wiener listed it."""

    def __init__(self, uri: str, size: int, version: str, client: "WienerSources"):
        super().__init__(uri)
        self._size, self.version, self._client = size, version, client

    def size(self) -> int:
        return self._size

    def stamp(self) -> str:
        return f"{self._size}:{self.version}"

    def key_part(self) -> list:
        return [self.uri, self._size, self.version]

    def head(self, size: int) -> bytes:
        return self._client.head(self.uri, size)


class WienerSources:
    """Mendel's worker asking Wiener to list a cloud folder and read heads (#516), as it already
    asks Wiener to run forge tests. The only way Mendel reads a cloud file: it holds no keys."""

    def __init__(self, url: str, token: str, *, client: httpx.Client | None = None):
        self._client = client or httpx.Client(base_url=url.rstrip("/"), timeout=60.0,
                                              headers={"Authorization": f"Bearer {token}"}
                                              if token else {})
        self._roots: dict[str, str] | None = None

    def _call(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            answer = self._client.request(method, path, **kwargs)
        except httpx.HTTPError as failed:
            raise CloudError("the run service could not be reached: "
                             f"{type(failed).__name__}") from None
        if answer.status_code >= 400:
            try:
                why = answer.json().get("detail", answer.text)
            except ValueError:
                why = answer.text
            raise CloudError(str(why)[:300])
        return answer

    def source_of(self, uri: str) -> str:
        """The configured source a URI is in, the longest root first."""
        if self._roots is None:
            page = self._call("GET", "/api/wiener/sources").json()
            self._roots = {found["uri"]: found["name"] for found in page.get("sources", [])}
        found = [root for root in self._roots if uri.startswith(root)]
        if not found:
            raise CloudError(f"{uri} is in no cloud data source Comeni can read")
        return self._roots[max(found, key=len)]

    def files(self, folder: str) -> list[CloudFile]:
        """A folder's own objects, sorted by name; hidden ones left out, as locally."""
        name = self.source_of(folder)
        listed = self._call("GET", f"/api/wiener/sources/{name}/browse",
                            params={"uri": folder.rstrip("/") + "/"}).json()
        return [CloudFile(f["uri"], f["size"], f["version"], self)
                for f in listed["files"] if not f["name"].startswith(".")]

    def head(self, uri: str, size: int) -> bytes:
        name = self.source_of(uri)
        return self._call("POST", f"/api/wiener/sources/{name}/head",
                          json={"uri": uri, "size": size}).content


_client: WienerSources | None = None


def cloud() -> WienerSources:
    """The worker's Wiener client, made once. Refused where no run service is configured."""
    global _client
    if _client is None:
        from mendel_api.settings import settings

        if not settings.wiener_url:
            raise CloudError("no run service is configured (MENDEL_WIENER_URL), so cloud data "
                             "cannot be read")
        _client = WienerSources(settings.wiener_url, settings.wiener_token.get_secret_value())
    return _client


def reader(file: DataFile, roots: list[Path]) -> FileReader:
    """A recorded file, to be read again: checked to be inside the data roots, or in its source."""
    if is_cloud(file.at):
        folder = file.at.rsplit("/", 1)[0] + "/"
        for found in cloud().files(folder):
            if found.uri == file.at:
                return found
        raise CloudError(f"{file.name} is gone from its cloud folder")
    from mendel_api.services.data.roots import inside_roots

    return LocalFile(inside_roots(file.at, roots), file.name, file.folder or None)


def trouble(file: DataFile) -> str | None:
    """Why a run may not read this file, or `None`: it is gone, or it is not what was measured. A
    cloud file is not looked at here: Mendel's API holds no keys, and the run service compares it
    (#516)."""
    if is_cloud(file.at):
        return None
    try:
        now = local_stamp(os.stat(file.at))
    except OSError:
        return f"file not found: {file.name}"
    if file.stamp and now != file.stamp:
        return f"{file.name} changed after it was read: press Read again on Data"
    return None
