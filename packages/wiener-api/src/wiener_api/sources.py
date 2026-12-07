"""Cloud storage a lab's data already sits in, as a data source (#516; safety audit D3, D4).

**Wiener holds the keys** (operator, 2026-12-07): a source is configured in Settings → Running →
*Cloud data*, sealed with the shared codec, and only Wiener reads it. Mendel's scan asks Wiener
to list a folder and read each file's head; a run reads the objects in place, wherever its
runner can (`Runner.reads_source`).

**Read-only.** No route here writes to a source. A head is capped at `HEAD_LIMIT`, the scan's own
4 MB: measuring a file never reads more of it.

`SOURCE_KINDS` is the one place a kind of source is registered, as `runners.KINDS` is for runners.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, field_validator

from wiener_api.runners.base import Problem
from wiener_api.runners.store import ObjectStore, StoreError

HEAD_LIMIT = 4 * 1024 * 1024
"""The most of one object a head read returns: the scan measures the first 4 MB of a file."""

_NAME = r"^[a-z0-9][a-z0-9-]{0,39}$"
_PREFIX = r"^[A-Za-z0-9!_.*'()/-]{0,200}$"


class S3SourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["s3"] = "s3"
    name: str = Field(pattern=_NAME)
    label: str = Field(default="S3", min_length=1, max_length=80)
    region: str = Field(pattern=r"^[a-z]{2}(-[a-z]+)+-\d$")
    bucket: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    prefix: str = Field(default="", pattern=_PREFIX)
    access_key_id: str = Field(pattern=r"^[A-Z0-9]{16,128}$")
    secret_access_key: SecretStr


class AzureSourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["azure"] = "azure"
    name: str = Field(pattern=_NAME)
    label: str = Field(default="Azure Blob", min_length=1, max_length=80)
    storage_account: str = Field(pattern=r"^[a-z0-9]{3,24}$")
    storage_account_key: SecretStr
    container: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")
    prefix: str = Field(default="", pattern=_PREFIX)

    @field_validator("container")
    @classmethod
    def _single_dashes(cls, value: str) -> str:
        if "--" in value:
            raise ValueError("a container name has no two dashes in a row")
        return value


class DataSource(ABC):
    """A folder of a bucket or container whose objects Comeni may list and read, never write."""

    kind: ClassVar[str]

    def __init__(self, config: BaseModel, store: ObjectStore):
        self.config = config
        self.name: str = config.name
        self.label: str = config.label
        self.store = store

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r})"

    @property
    @abstractmethod
    def uri_root(self) -> str:
        """Every object of this source starts with this, e.g. `s3://lab-bucket/runs/`."""

    def owns(self, uri: str) -> bool:
        return uri.startswith(self.uri_root)

    def key_of(self, uri: str) -> str:
        """The object's key under the source's prefix; refused for a URI it does not own."""
        if not self.owns(uri):
            raise StoreError(f"{uri} is not in {self.label}")
        key = uri[len(self.uri_root):]
        if ".." in key.split("/"):
            raise StoreError("a key cannot climb out of its source")
        return key

    def uri_of(self, key: str) -> str:
        return self.uri_root + key.lstrip("/")

    def check(self) -> list[Problem]:
        """The source can be listed with its keys; reading one object's first byte proves read."""
        try:
            listed = self.store.list("")
            first = next(iter(listed.files), None)
            if first is not None:
                self.store.head(first.key, 1)
        except StoreError as failed:
            return [Problem(str(failed))]
        return []


class S3Source(DataSource):
    kind: ClassVar[str] = "s3"

    def __init__(self, config: S3SourceConfig, store: ObjectStore | None = None):
        if store is None:
            from wiener_api.runners.s3 import S3Store

            store = S3Store(config.bucket, config.prefix, region=config.region,
                            access_key_id=config.access_key_id,
                            secret_access_key=config.secret_access_key.get_secret_value())
        super().__init__(config, store)

    @property
    def uri_root(self) -> str:
        prefix = self.config.prefix.strip("/")
        return f"s3://{self.config.bucket}/" + (f"{prefix}/" if prefix else "")


class AzureSource(DataSource):
    kind: ClassVar[str] = "azure"

    def __init__(self, config: AzureSourceConfig, store: ObjectStore | None = None):
        if store is None:
            from wiener_api.runners.azure_blob import AzureBlobStore

            store = AzureBlobStore(config.storage_account, config.container, config.prefix,
                                   account_key=config.storage_account_key.get_secret_value())
        super().__init__(config, store)

    @property
    def uri_root(self) -> str:
        prefix = self.config.prefix.strip("/")
        return f"az://{self.config.container}/" + (f"{prefix}/" if prefix else "")


@dataclass(frozen=True)
class SourceKind:
    config: type[BaseModel]
    source: type[DataSource]


SOURCE_KINDS: dict[str, SourceKind] = {
    "s3": SourceKind(S3SourceConfig, S3Source),
    "azure": SourceKind(AzureSourceConfig, AzureSource),
}


@dataclass(frozen=True)
class Sources:
    sources: dict[str, DataSource]
    problems: dict[str, list[Problem]] = field(default_factory=dict)

    def owner(self, uri: str) -> DataSource | None:
        """The source a URI is in, the longest root first."""
        found = [s for s in self.sources.values() if s.owns(uri)]
        return max(found, key=lambda s: len(s.uri_root)) if found else None


def configured(records: list[dict] | None) -> Sources:
    """Sources from `running.sources` records, secrets already opened. A record that cannot be
    built is left out and reported, never half-built."""
    sources: dict[str, DataSource] = {}
    problems: dict[str, list[Problem]] = {}
    for record in records or []:
        if not record:
            continue
        name = str(record.get("name") or "?")
        kind = SOURCE_KINDS.get(str(record.get("kind")))
        if kind is None:
            problems[name] = [Problem(f"{record.get('kind')!r} is not a kind of cloud data here")]
            continue
        given = {k: v for k, v in record.items()
                 if k in kind.config.model_fields and v not in (None, "")}
        try:
            source = kind.source(kind.config.model_validate(given))
        except ValidationError as refused:
            first = refused.errors()[0]
            where = ".".join(str(part) for part in first["loc"]) or "the record"
            problems[name] = [Problem(f"{where}: {first['msg']}")]
            continue
        if source.name in sources:
            problems[name] = [Problem(f"the name {source.name!r} is already taken")]
            continue
        sources[source.name] = source
    return Sources(sources, problems)


def of_installation() -> Sources:
    """This installation's cloud data sources, read now."""
    from comeni_core.settings import catalogue

    from wiener_api.services.installation import installation

    return configured(installation().get(catalogue.SOURCES))
