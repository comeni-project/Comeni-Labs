"""Azure Blob Storage, as an `ObjectStore`: the only code in Wiener that calls Blob storage."""

from pathlib import Path

from wiener_api.runners.store import ObjectStore, StoreError


class AzureBlobStore(ObjectStore):
    """Blobs under `az://<container>/<prefix>/`, Nextflow's own form for Azure work directories.
    Built from the account key it is given and nothing on the host (audit D3)."""

    def __init__(self, account: str, container: str, prefix: str, *, account_key: str,
                 endpoint: str | None = None, client=None):
        self.account = account
        self.container = container
        self.prefix = prefix.strip("/")
        if client is None:
            from azure.storage.blob import BlobServiceClient

            url = endpoint or f"https://{account}.blob.core.windows.net"
            client = BlobServiceClient(account_url=url, credential={
                "account_name": account, "account_key": account_key,
            }).get_container_client(container)
        self._client = client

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

    def exists(self, key: str) -> bool:
        return self._call("read", lambda: self._client.get_blob_client(self._key(key)).exists())

    def delete(self, prefix: str) -> int:
        target = self._key(prefix)

        def run() -> int:
            names = [b.name for b in self._client.list_blobs(name_starts_with=target)
                     if b.name == target or b.name.startswith(target.rstrip("/") + "/")]
            for name in names:
                self._client.delete_blob(name)
            return len(names)
        return self._call("delete", run)
