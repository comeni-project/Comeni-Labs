"""Cloud storage a lab's data already sits in, as a data source (#516; safety audit D3, D4).

**Wiener holds the keys** (operator, 2026-12-07): a source is configured in Settings → Running →
*Cloud data*, sealed with the shared codec, and only Wiener reads it. Mendel's scan asks Wiener
to list a folder and read each file's head; a run reads the objects in place, wherever its
runner can: a signed link (`Runner.cloud_input`, #651), or the URI where its steps read the
bucket themselves.

**Read-only.** No route here writes to a source. A head is capped at `HEAD_LIMIT`, the scan's own
4 MB: measuring a file never reads more of it.

`SOURCE_KINDS` is the one place a kind of source is registered, as `runners.KINDS` is for runners.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import timedelta
from typing import ClassVar, Literal

from comeni_core.data.params import StagedSample
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, field_validator

from wiener_api.keys import aws_environment, azure_environment
from wiener_api.runners.base import Problem
from wiener_api.runners.store import ObjectStore, StoreError

HEAD_LIMIT = 4 * 1024 * 1024
"""The most of one object a head read returns: the scan measures the first 4 MB of a file."""

LINK_TTL = timedelta(days=7)
"""How long a signed link lasts (#651): the most S3 allows for a link signed with a key. A run
that reaches a file after that fails on it; Wiener signs at launch, so a queued run loses no
time."""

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
    kind_label: ClassVar[str]
    """The kind as a person reads it: *Amazon S3*."""
    says: ClassVar[str] = ""
    """What a source of this kind is, in a few words, as the form offers it."""

    def __init__(self, config: BaseModel, store: ObjectStore):
        self.config = config
        self.name: str = config.name
        self.label: str = config.label
        self.store = store

    @abstractmethod
    def environment(self) -> dict[str, str]:
        """The keys Nextflow needs to read this source's objects, for its environment only."""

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

    def signed_link(self, uri: str, ttl: timedelta = LINK_TTL) -> str:
        """A read-only HTTPS link to this one object, for `ttl` (#651). Only the source holds the
        keys, so only it signs; Nextflow gets the link and never the keys."""
        return self.store.signed_url(self.key_of(uri), ttl)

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
    kind_label: ClassVar[str] = "Amazon S3"
    says: ClassVar[str] = "A bucket, read with a key that can list and read it"

    def environment(self) -> dict[str, str]:
        c = self.config
        return aws_environment(c.access_key_id, c.secret_access_key, c.region)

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
    kind_label: ClassVar[str] = "Azure Blob"
    says: ClassVar[str] = "A container, read with its storage account key"

    def environment(self) -> dict[str, str]:
        return azure_environment(self.config.storage_account, self.config.storage_account_key)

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

    @property
    def fields(self) -> tuple[str, ...]:
        """The settings a source of this kind takes, in its config's order, as the form shows."""
        return tuple(f for f in self.config.model_fields if f not in {"name", "label", "kind"})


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


def _suffix(name: str) -> str:
    return name[name.index("."):] if "." in name else ""


def in_place_pattern(samples: list[StagedSample], known: Sources) -> tuple[str | None, str]:
    """Staged samples read in place from the cloud (#516), or why they cannot be.

    Staging renames each sample's files into one folder (`S1_R1.fq.gz`) so Nextflow pairs them
    by pattern. A cloud object cannot be renamed without being copied, but when the files are
    **already named so**, all in one folder, and **nothing else there matches**, the same pattern
    over that folder reads exactly them, in place. Answers `(pattern, "")` or `(None, why)`.
    """
    files = [f for s in samples for f in s.files]
    folders = {f.rsplit("/", 1)[0] + "/" for f in files}
    if len(folders) != 1:
        return None, "the samples' files are in more than one cloud folder"
    folder = folders.pop()
    names = {f.rsplit("/", 1)[1] for f in files}
    suffixes = {_suffix(n) for n in names}
    if len(suffixes) != 1:
        return None, "the samples' files do not all end the same way"
    suffix = suffixes.pop()
    paired = any(len(s.files) == 2 for s in samples)
    for s in samples:
        stem = s.sample
        want = ([f"{stem}_R1{suffix}", f"{stem}_R2{suffix}"] if len(s.files) == 2
                else [f"{stem}{suffix}"])
        if [f.rsplit("/", 1)[1] for f in s.files] != want:
            return None, (f"{stem}'s files are not named {' and '.join(want)}, so they would have "
                          "to be renamed, which means copying them")
    source = known.owner(folder)
    if source is None:
        return None, f"{folder} is in no cloud data source"
    try:
        listed = source.store.list(source.key_of(folder))
    except StoreError as failed:
        return None, str(failed)
    import fnmatch

    globs = [f"*_R1{suffix}", f"*_R2{suffix}"] if paired else [f"*{suffix}"]
    matching = {f.name for f in listed.files if any(fnmatch.fnmatch(f.name, g) for g in globs)}
    if matching != names:
        extra = sorted(matching - names)
        return None, (f"{folder} also holds {len(extra)} other matching file(s), such as "
                      f"{extra[0] if extra else '?'}, which the run would read too")
    pattern = f"{folder}*_R{{1,2}}{suffix}" if paired else f"{folder}*{suffix}"
    return pattern, ""
