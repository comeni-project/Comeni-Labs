"""What makes a thing that thing: one identity, worked out one way (audit 3, 2026-12-20).

`Identified` is the superclass of every main object: a dataset, a sample, a build. It cannot be
edited, and its identity covers **every field**. A field that should not count is named in
`not_identity` with the reason, so leaving one out is a decision somebody wrote down, never a
field somebody forgot.

An `Identity` says what it is of (`dataset:sha256:…`), so the digest of one kind of thing cannot
pass for another's. **A path is never an identity**: where a file is says nothing about its bytes.
"""

import hashlib
from collections.abc import Iterable
from enum import StrEnum
from typing import Annotated, Any, ClassVar, Self, get_args

from pydantic import AfterValidator, BaseModel, ConfigDict, GetCoreSchemaHandler, TypeAdapter


class Kind(StrEnum):
    """What an identity is of."""

    DATASET = "dataset"
    SAMPLE = "sample"
    FILE = "file"
    RECORD = "record"
    """A pipeline's whole document, reasons and reviews included."""
    RUN = "run"
    """The bytes that run: the workflow, its config and the tool code."""


_HEX = frozenset("0123456789abcdef")


class Identity(str):
    """`<kind>:sha256:<hex>`, checked when it is made. Stored and sent as its text."""

    __slots__ = ()

    def __new__(cls, text: str) -> Self:
        kind, _, digest = text.partition(":sha256:")
        if kind not in set(Kind) or len(digest) != 64 or not _HEX.issuperset(digest):
            raise ValueError(f"{text[:80]!r} is not an identity")
        return super().__new__(cls, text)

    @property
    def kind(self) -> Kind:
        return Kind(self.split(":", 1)[0])

    @classmethod
    def __get_pydantic_core_schema__(cls, source: Any, handler: GetCoreSchemaHandler) -> Any:
        return handler(Annotated[str, AfterValidator(cls)])


_JSON = TypeAdapter(Any)


def _ordered(value: Any) -> Any:
    """`value` with every mapping by key and every set by content: the two that have no order of
    their own. A list keeps its order, because there it means something."""
    if isinstance(value, dict):
        return {str(key): _ordered(value[key]) for key in sorted(value, key=str)}
    if isinstance(value, set | frozenset):
        return sorted((_ordered(item) for item in value), key=_JSON.dump_json)
    if isinstance(value, list | tuple):
        return [_ordered(item) for item in value]
    return value


def identify(kind: Kind, content: Any) -> Identity:
    """The identity of `content` as a `kind`. The kind is hashed too, so the same content as two
    kinds gives two digests."""
    text = _JSON.dump_json([str(kind), _ordered(content)])
    return Identity(f"{kind}:sha256:{hashlib.sha256(text).hexdigest()}")


def _has(model: type[BaseModel], path: str) -> bool:
    """Whether `path` is a field of `model`, or of the things a field of it holds."""
    first, _, rest = path.partition(".")
    field = model.model_fields.get(first)
    if field is None or not rest:
        return field is not None
    held = [t for t in (field.annotation, *get_args(field.annotation))
            if isinstance(t, type) and issubclass(t, BaseModel)]
    return any(_has(one, rest) for one in held)


def _without(value: Any, paths: Iterable[str]) -> Any:
    """A document with the fields at `paths` gone, in every entry of a list on the way."""
    if isinstance(value, list):
        return [_without(item, paths) for item in value]
    if not isinstance(value, dict):
        return value
    gone = {path for path in paths if "." not in path}
    below: dict[str, list[str]] = {}
    for path in set(paths) - gone:
        first, _, rest = path.partition(".")
        below.setdefault(first, []).append(rest)
    return {key: _without(item, below[key]) if key in below else item
            for key, item in value.items() if key not in gone}


class Identified(BaseModel):
    """A thing with one identity. A subclass names its `kind`, and nothing else is needed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: ClassVar[Kind]
    not_identity: ClassVar[dict[str, str]] = {}
    """Fields that do not change which thing this is, each with the reason. `files.size` is a field
    of each thing in `files`."""

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)
        if not isinstance(getattr(cls, "kind", None), Kind):
            raise TypeError(f"{cls.__name__} does not name its kind")
        if unknown := sorted(path for path in cls.not_identity if not _has(cls, path)):
            raise TypeError(f"{cls.__name__} leaves out {', '.join(unknown)}, which it has not")
        if silent := sorted(n for n, why in cls.not_identity.items() if not why.strip()):
            raise TypeError(f"{cls.__name__} leaves out {', '.join(silent)} with no reason")

    @property
    def identity(self) -> Identity:
        return identify(self.kind, _without(self.model_dump(), self.not_identity))
