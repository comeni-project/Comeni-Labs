"""Azure Blob Storage, as an `ObjectStore`: the only code in Wiener that calls Blob storage."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from functools import cached_property
from pathlib import Path

from wiener_api.runners.store import Listed, Listing, ObjectStore, StoreError, _folder


class AzureBlobStore(ObjectStore):
    """Blobs under `az://<container>/<prefix>/`, Nextflow's own form for Azure work directories.
    Built from the account key it is given and nothing on the host (audit D3)."""

    def __init__(self, account: str, container: str, prefix: str, *, account_key: str,
                 endpoint: str | None = None, client=None):
        self.account = account
        self.container = container
        self.prefix = prefix.strip("/")
        self._account_key = account_key
        self._endpoint = endpoint
        if client is not None:
            self.__dict__["_client"] = client

    @cached_property
    def _client(self):
        """Built the first time the store is used, not when it is made (see `S3Store._client`)."""
        from azure.storage.blob import BlobServiceClient

        url = self._endpoint or f"https://{self.account}.blob.core.windows.net"
        return BlobServiceClient(account_url=url, credential={
            "account_name": self.account, "account_key": self._account_key,
        }).get_container_client(self.container)

    def __repr__(self) -> str:
        return f"AzureBlobStore(az://{self.container}/{self.prefix})"

    def _key(self, key: str) -> str:
        return f"{self.prefix}/{key}" if self.prefix else key

    def uri(self, key: str) -> str:
        return f"az://{self.container}/{self._key(key)}"

    def _call(self, what: str, run):
        from azure.core.exceptions import AzureError, HttpResponseError

        try:
            return run()
        except HttpResponseError as refused:
            code = getattr(refused, "error_code", None) or refused.status_code or "error"
            raise StoreError(f"Azure Blob refused to {what} in {self.container}: {code}") from None
        except AzureError as failed:
            raise StoreError(f"Azure Blob could not {what} in {self.container}: "
                             f"{type(failed).__name__}") from None

    def put(self, path: Path, key: str) -> None:
        def run() -> None:
            with Path(path).open("rb") as data:
                self._client.upload_blob(self._key(key), data, overwrite=True)
        self._call("write", run)

    def size(self, key: str) -> int | None:
        from azure.core.exceptions import ResourceNotFoundError

        def run() -> int | None:
            try:
                return self._client.get_blob_client(self._key(key)).get_blob_properties().size
            except ResourceNotFoundError:
                return None
        return self._call("read", run)

    def delete(self, prefix: str) -> int:
        target = self._key(prefix)

        def run() -> int:
            names = [b.name for b in self._client.list_blobs(name_starts_with=target)
                     if b.name == target or b.name.startswith(target.rstrip("/") + "/")]
            for name in names:
                self._client.delete_blob(name)
            return len(names)
        return self._call("delete", run)

    def list(self, prefix: str) -> Listing:
        base = self._key(_folder(prefix)) if prefix.strip("/") else _folder(self.prefix)
        under = len(_folder(self.prefix))

        def run() -> Listing:
            files, folders = [], []
            for item in self._client.walk_blobs(name_starts_with=base, delimiter="/"):
                if item.name.endswith("/"):
                    folders.append(item.name[len(base):].rstrip("/"))
                else:
                    files.append(Listed(name=item.name[len(base):], key=item.name[under:],
                                        size=item.size, version=str(item.etag).strip('"')))
            return Listing(files=sorted(files, key=lambda f: f.name), folders=sorted(folders))
        return self._call("list", run)

    def signed_url(self, key: str, ttl: timedelta) -> str:
        """A read-only SAS for this one blob, from the account key; computed, not checked."""
        from azure.storage.blob import BlobSasPermissions, generate_blob_sas

        name = self._key(key)
        sas = generate_blob_sas(account_name=self.account, container_name=self.container,
                                blob_name=name, account_key=self._account_key,
                                permission=BlobSasPermissions(read=True),
                                expiry=datetime.now(UTC) + ttl)
        return f"{self._client.get_blob_client(name).url}?{sas}"

    def head(self, key: str, size: int) -> bytes:
        return self._call("read", lambda: self._client.download_blob(
            self._key(key), offset=0, length=max(size, 1)).readall())
