"""Amazon S3, as an `ObjectStore`: the only code in Wiener that calls S3."""

from pathlib import Path

from wiener_api.runners.store import ObjectStore, StoreError


class S3Store(ObjectStore):
    """Objects under `s3://<bucket>/<prefix>/`. The client is built from the credentials it is
    given and nothing on the host: no `~/.aws`, no instance profile (audit D3)."""

    def __init__(self, bucket: str, prefix: str, *, region: str, access_key_id: str,
                 secret_access_key: str, endpoint_url: str | None = None, client=None):
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        if client is None:
            import boto3

            session = boto3.session.Session(
                aws_access_key_id=access_key_id, aws_secret_access_key=secret_access_key,
                region_name=region)
            client = session.client("s3", endpoint_url=endpoint_url)
        self._client = client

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

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self._client.head_object(Bucket=self.bucket, Key=self._key(key))
            return True
        except ClientError as missing:
            if missing.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return False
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
