"""Amazon S3, as an `ObjectStore`: the only code in Wiener that calls S3."""

from __future__ import annotations

from datetime import timedelta
from functools import cached_property
from pathlib import Path

from wiener_api.runners.store import Listed, Listing, ObjectStore, StoreError, _folder


class S3Store(ObjectStore):
    """Objects under `s3://<bucket>/<prefix>/`. The client is built from the credentials it is
    given and nothing on the host: no `~/.aws`, no instance profile (audit D3)."""

    def __init__(self, bucket: str, prefix: str, *, region: str, access_key_id: str,
                 secret_access_key: str, endpoint_url: str | None = None, client=None):
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self._credentials = (region, access_key_id, secret_access_key, endpoint_url)
        if client is not None:
            self.__dict__["_client"] = client

    @cached_property
    def _client(self):
        """Built the first time the store is used, not when it is made: listing places makes
        every place, and a client costs tens of milliseconds for nothing there."""
        import boto3
        from botocore.config import Config

        region, access_key_id, secret_access_key, endpoint_url = self._credentials
        session = boto3.session.Session(
            aws_access_key_id=access_key_id, aws_secret_access_key=secret_access_key,
            region_name=region)
        # Signature v4: the only one every region accepts, and the one whose signed links
        # (#651) carry a relative expiry Amazon caps at seven days.
        return session.client("s3", endpoint_url=endpoint_url,
                              config=Config(signature_version="s3v4"))

    def __repr__(self) -> str:
        return f"S3Store(s3://{self.bucket}/{self.prefix})"

    def _key(self, key: str) -> str:
        return f"{self.prefix}/{key}" if self.prefix else key

    def uri(self, key: str) -> str:
        return f"s3://{self.bucket}/{self._key(key)}"

    def _call(self, what: str, run):
        from boto3.exceptions import S3UploadFailedError
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            return run()
        except ClientError as refused:
            code = refused.response.get("Error", {}).get("Code", "error")
            raise StoreError(f"S3 refused to {what} in {self.bucket}: {code}") from None
        except S3UploadFailedError as refused:
            # `upload_file` (multipart for large reads) wraps the S3 error; its code is the cause's.
            cause = refused.__context__
            code = (cause.response.get("Error", {}).get("Code", "error")
                    if isinstance(cause, ClientError) else "upload failed")
            raise StoreError(f"S3 refused to {what} in {self.bucket}: {code}") from None
        except BotoCoreError as failed:
            raise StoreError(f"S3 could not {what} in {self.bucket}: "
                             f"{type(failed).__name__}") from None

    def put(self, path: Path, key: str) -> None:
        self._call("write", lambda: self._client.upload_file(str(path), self.bucket,
                                                             self._key(key)))

    def size(self, key: str) -> int | None:
        from botocore.exceptions import ClientError

        try:
            return self._client.head_object(Bucket=self.bucket,
                                            Key=self._key(key))["ContentLength"]
        except ClientError as missing:
            if missing.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return None
            raise StoreError(f"S3 refused to read {self.bucket}") from None

    def delete(self, prefix: str) -> int:
        target = self._key(prefix)

        def run() -> int:
            deleted = 0
            pages = self._client.get_paginator("list_objects_v2").paginate(
                Bucket=self.bucket, Prefix=target)
            for page in pages:
                keys = [{"Key": o["Key"]} for o in page.get("Contents", [])
                        if o["Key"] == target or o["Key"].startswith(target.rstrip("/") + "/")]
                if keys:
                    self._client.delete_objects(Bucket=self.bucket, Delete={"Objects": keys})
                    deleted += len(keys)
            return deleted
        return self._call("delete", run)

    def list(self, prefix: str) -> Listing:
        base = self._key(_folder(prefix)) if prefix.strip("/") else _folder(self.prefix)

        def run() -> Listing:
            files, folders = [], []
            pages = self._client.get_paginator("list_objects_v2").paginate(
                Bucket=self.bucket, Prefix=base, Delimiter="/")
            for page in pages:
                folders += [p["Prefix"][len(base):].rstrip("/")
                            for p in page.get("CommonPrefixes", [])]
                under = len(_folder(self.prefix))
                files += [Listed(name=o["Key"][len(base):], key=o["Key"][under:],
                                 size=o["Size"], version=o.get("ETag", "").strip('"'))
                          for o in page.get("Contents", []) if o["Key"] != base]
            return Listing(files=sorted(files, key=lambda f: f.name), folders=sorted(folders))
        return self._call("list", run)

    def signed_url(self, key: str, ttl: timedelta) -> str:
        return self._call("sign", lambda: self._client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": self._key(key)},
            ExpiresIn=int(ttl.total_seconds())))

    def head(self, key: str, size: int) -> bytes:
        last = max(size, 1) - 1
        return self._call("read", lambda: self._client.get_object(
            Bucket=self.bucket, Key=self._key(key), Range=f"bytes=0-{last}")["Body"].read())
