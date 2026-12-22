"""Declare data types, their allowed states, and their pipeline-entry metadata."""

from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_serializer,
    model_validator,
)

from comeni_core import yaml_strict
from comeni_core.artifact.param_refs import extract_param_refs
from comeni_core.declared.layered import (
    DeclaredKind,
    Displacement,
    Kind,
    Policy,
    Stacked,
    layers_of,
    stack,
)
from comeni_core.diagnostics import coded
from comeni_core.plan.tiers import Grain
from comeni_core.spell.marks import GroovyExpression, NfIdentifier, TypeId

if TYPE_CHECKING:  # `measurement` imports `profile`, which imports nothing from here
    from comeni_core.declared.measurement import MeasurementRegistry


class UnknownTypeError(KeyError):
    """Raised when a type id has no vocabulary file."""


class UnknownStateError(ValueError):
    """Raised for an undeclared state, with the type and state available as fields."""

    def __init__(self, message: str, *, type_id: str | None = None, state: str | None = None):
        super().__init__(message)
        self.type_id = type_id
        self.state = state


class StandardFile(BaseModel):
    """One file of a standard reference set (#514): a public download, pinned by its digest.

    Files of one `set` belong together, such as the genome and annotation of one release, and are
    offered as one choice. Comeni fetches one only when downloads are switched on, and uses it
    only once its sha256 matches.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    set: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]{0,63}$")
    label: str = Field(min_length=1, max_length=80)
    url: str = Field(pattern=r"^https://[^\s]+$", max_length=500)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size: int = Field(gt=0)
    """Bytes as served: a download larger than this is stopped."""
    unpack: Literal["gzip", "none"] = "none"
    licence: str = Field(min_length=1, max_length=300)

    @property
    def name(self) -> str:
        """The file's name on disk: the URL's last part, without `.gz` when it is unpacked."""
        base = self.url.rsplit("/", 1)[-1]
        return base.removesuffix(".gz") if self.unpack == "gzip" else base


class StandardSetFile(BaseModel):
    """A set's file, with the type it fills."""

    model_config = ConfigDict(frozen=True)

    type_id: TypeId
    file: StandardFile

    @property
    def name(self) -> str:
        return self.file.name


class StandardSet(BaseModel):
    """Every file of one set, sorted by type."""

    model_config = ConfigDict(frozen=True)

    set: str
    label: str
    files: list[StandardSetFile]

    @property
    def size(self) -> int:
        return sum(f.file.size for f in self.files)


Extension = Annotated[str, StringConstraints(pattern=r"^\.[a-z0-9]+(\.[a-z0-9]+)*$")]
"""A file ending, lower-case, with its dot: `.gff3`, `.fa.fai`."""


class TypeDeclaration(BaseModel):
    """One data type, including its closed states and default pipeline-entry settings."""

    model_config = ConfigDict(extra="forbid")

    id: TypeId
    """Stable type identifier used by contracts and routing."""
    states: frozenset[str] = frozenset()
    sample_columns: int = 1
    second_may_be_blank: bool = False
    """Of two columns, the second may be left blank for a sample (#466): a single-end sample's
    reads are one file."""
    """Number of input-table columns occupied by one sample of this type."""

    grain: Grain = Grain.SAMPLE
    """How the type arrives: once for the `study` or once per `sample` (#466)."""

    entry_channel: GroovyExpression | None = None
    """Groovy expression used when no upstream channel produces this type.

    The literal placeholder `params.{param}` is substituted during materialisation. Other Groovy
    braces are left untouched. Hard-coded `params.<name>` references are refused.
    """
    param: NfIdentifier | None = None
    """Default pipeline parameter name; absent values derive from the final ID segment."""
    test_data: str | list[str] | None = None
    name: str | None = Field(default=None, min_length=1, max_length=80)
    """Optional user-facing name; the type ID is shown when this is absent."""
    explain: str | None = Field(default=None, min_length=1, max_length=600)
    """Short user-facing explanation of the type and its usual source."""
    standard: list[StandardFile] = Field(default_factory=list)
    """Standard references of this type, downloadable once per machine (#514)."""
    extensions: list[Extension] = []
    """The file endings a file of this type has (`.gff`, `.gff3`), without compression. A file is
    recognised as this type by them (audit 4, X4); none declared, its id's last word is used."""
    stub: str | None = None
    """The ending of the empty stand-in file a stub run is given; the first extension if unset."""

    @model_validator(mode="after")
    def _an_entry_channel_names_no_param_of_its_own(self) -> "TypeDeclaration":
        """Refuse hard-coded parameter names while allowing `{param}` or no parameter."""
        if self.grain is Grain.PART:
            # A part exists only between a splitter and its merger (#466).
            raise ValueError(coded(
                "MD0346", f"type {self.id!r} declares grain `part`; a part is only ever a "
                "splitter's output — `mendel explain MD0346`."))
        if self.entry_channel is None:
            return self
        hardcoded = extract_param_refs(self.entry_channel.replace("params.{param}", ""))
        if hardcoded:
            raise ValueError(
                coded(
                    "MD0228",
                    f"type {self.id!r} names {', '.join('params.' + p for p in hardcoded)} in "
                    f"its `entry_channel`. A channel's param belongs to the pipeline, not to "
                    f"the type — write `params.{{param}}`, and declare `param:` beside it if "
                    f"this type needs a particular name. `mendel explain MD0228`.",
                )
            )
        return self


class TypeExtension(BaseModel):
    """An overlay that adds states to a type declared in a lower layer."""

    model_config = ConfigDict(extra="forbid")

    id: TypeId
    add_states: list[str]


def _parse_type(path: Path) -> list[TypeDeclaration | TypeExtension]:
    """Parse one type declaration or `add_states` extension.

    `id` is required. The generic stacker consumes `declares`; this parser discards it before
    strict model validation. Extensions may not carry replacement fields.
    """
    data = yaml_strict.load(path) or {}
    data.pop("declares", None)
    type_id = data.pop("id", None)
    if not type_id:
        raise ValueError(
            coded(
                "MD0012",
                f"{path} is a vocabulary and declares no `id:`. The filename stopped\n"
                f"  being the identity when a file stopped having to live in a directory\n"
                f"  named for its kind.",
            )
        )
    added = data.pop("add_states", None)
    if added is not None:
        if data:
            raise ValueError(
                coded("MD0007", f"{path}: `add_states` extends a declaration and cannot carry "
                f"{', '.join(sorted(data))} as well. Declare the whole type to change those.")
            )
        return [TypeExtension(id=type_id, add_states=added)]
    return [TypeDeclaration(id=type_id, **data)]


def _merge_type(
    old: TypeDeclaration | TypeExtension, new: TypeDeclaration | TypeExtension
) -> TypeDeclaration | TypeExtension:
    if not isinstance(new, TypeExtension):
        # A whole declaration replaces every field of the lower declaration.
        return new
    if isinstance(old, TypeExtension):
        return TypeExtension(id=old.id, add_states=[*old.add_states, *new.add_states])
    return old.model_copy(update={"states": old.states | frozenset(new.add_states)})


def _standards(sets: dict[str, list[StandardSetFile]]) -> list[StandardSet]:
    """Each set's files, sorted; a set must carry one label on every type, as it is one choice."""
    out = []
    for set_id in sorted(sets):
        files = sorted(sets[set_id], key=lambda f: (f.type_id, f.name))
        labels = sorted({f.file.label for f in files})
        if len(labels) > 1:
            raise ValueError(f"standard reference set {set_id!r} has more than one label: "
                             f"{', '.join(labels)}. Its files are offered as one choice, so they "
                             "must share one")
        out.append(StandardSet(set=set_id, label=labels[0], files=files))
    return out


class Vocabulary(BaseModel):
    types: dict[str, frozenset[str]]

    displaced: list[Displacement] = []
    """Declarations replaced or extended by higher layers."""
    test_data: dict[str, str | list[str]] = {}
    """Locations of small examples used by the test profile; remote data should be immutable."""

    params: dict[str, str] = {}
    """Explicit default parameter names; absent names derive from the type ID."""
    names: dict[str, str] = {}
    """User-facing names keyed by type ID."""
    explains: dict[str, str] = {}
    """User-facing explanations keyed by type ID."""

    columns: dict[str, int] = {}
    """Input-table column counts keyed by type ID."""

    blank_second: set[str] = set()
    """Types whose second samplesheet column a sample may leave blank (#466)."""
    grains: dict[str, Grain] = {}
    """Each type's grain: one item for the study or one per sample (#466)."""

    entry_channels: dict[str, str] = {}
    """Entry-channel expressions keyed by type ID; absent entries use compiler defaults."""
    standards: list[StandardSet] = []
    """Standard reference sets, each gathering its files across types, sorted by set (#514)."""
    extensions: dict[str, list[str]] = {}
    """Each type's declared file endings (`TypeDeclaration.extensions`)."""
    stubs: dict[str, str] = {}
    """Each type's stand-in file ending for a stub run, where it declares one or an extension."""

    def study_types(self) -> list[str]:
        """The types that are one file for the whole study: what a reference can be."""
        return sorted(t for t, grain in self.grains.items() if grain is Grain.STUDY)

    def is_per_sample(self, type_id: str | None) -> bool:
        return type_id is not None and self.grains.get(type_id) is Grain.SAMPLE

    def types_named(self, file_name: str, codecs: Sequence[str] = (),
                    families: Sequence[frozenset[str]] = ()) -> list[str]:
        """The study types a file's name says it is, by the extensions each declares; the longest
        ending wins (`genome.fa.fai` is an index, not a genome). `codecs` are compression endings
        read through; `families` are the readers' extension sets, used only for a type that
        declares none (`_guessed`)."""
        name = file_name.lower()
        name = next((name[: -len(c)] for c in sorted(codecs, key=len, reverse=True)
                     if name.endswith(c.lower())), name)
        matched = {t: max((len(e) for e in self._endings(t, families) if name.endswith(e)),
                          default=0) for t in self.study_types()}
        best = max(matched.values(), default=0)
        return sorted(t for t, length in matched.items() if length and length == best)

    def _endings(self, type_id: str, families: Sequence[frozenset[str]]) -> list[str]:
        return self.extensions.get(type_id) or _guessed(type_id, families)

    @field_serializer("types")
    def _sorted(self, types: dict[str, frozenset[str]]) -> dict[str, list[str]]:
        """Serialize type IDs and their states deterministically."""
        return {type_id: sorted(types[type_id]) for type_id in sorted(types)}

    @staticmethod
    def kind() -> Kind[str, TypeDeclaration | TypeExtension]:
        """How vocabulary types are found, keyed and stacked. Everything else is `stack()`."""
        return Kind(
            DeclaredKind.VOCABULARIES,
            parse=_parse_type,
            key=lambda entry: entry.id,
            policy=Policy.MERGE,
            merge=_merge_type,
        )

    @classmethod
    def of(cls, stacked: Stacked[str, "TypeDeclaration | TypeExtension"]) -> "Vocabulary":
        """Build a vocabulary from a stacked result, refusing an extension of nothing."""
        types: dict[str, frozenset[str]] = {}
        test_data: dict[str, str | list[str]] = {}
        entry_channels: dict[str, str] = {}
        grains: dict[str, Grain] = {}
        blank_second: set[str] = set()
        columns: dict[str, int] = {}
        params: dict[str, str] = {}
        names: dict[str, str] = {}
        explains: dict[str, str] = {}
        sets: dict[str, list[StandardSetFile]] = {}
        extensions: dict[str, list[str]] = {}
        stubs: dict[str, str] = {}
        for type_id, entry in stacked.entries.items():
            if isinstance(entry, TypeExtension):
                raise ValueError(
                coded("MD0008", f"add_states for {type_id!r}, which no layer declares")
            )
            types[type_id] = entry.states
            grains[type_id] = entry.grain
            columns[type_id] = entry.sample_columns
            if entry.second_may_be_blank:
                blank_second.add(type_id)
            if entry.entry_channel:
                entry_channels[type_id] = entry.entry_channel
            if entry.param:
                params[type_id] = entry.param
            if entry.name:
                names[type_id] = entry.name
            if entry.explain:
                explains[type_id] = entry.explain
            if entry.test_data:
                test_data[type_id] = entry.test_data
            if entry.extensions:
                extensions[type_id] = list(entry.extensions)
            if entry.stub or entry.extensions:
                stubs[type_id] = entry.stub or entry.extensions[0]
            for standard in entry.standard:
                sets.setdefault(standard.set, []).append(
                    StandardSetFile(type_id=type_id, file=standard))
        return cls(
            types=types,
            entry_channels=entry_channels,
            grains=grains,
            blank_second=blank_second,
            columns=columns,
            params=params,
            names=names,
            explains=explains,
            test_data=test_data,
            standards=_standards(sets),
            extensions=extensions,
            stubs=stubs,
            displaced=list(stacked.displaced),
        )

    @classmethod
    def load(cls, layers: "Path | Sequence[Path]") -> "Vocabulary":
        """Load declarations from one or more layer roots in precedence order."""
        return cls.of(stack(layers_of(layers), cls.kind()))

    def with_proposals(self, ids: Iterable[str]) -> "Vocabulary":
        """Return a copy containing undeclared proposal IDs as stateless types.

        Existing declarations retain their states. If no ID is added, return this vocabulary.
        """
        added = {id: frozenset() for id in ids if id not in self.types}
        if not added:
            return self
        return self.model_copy(update={"types": {**self.types, **added}})

    def with_measurements(self, registry: "MeasurementRegistry") -> "Vocabulary":
        """Return a copy with one stateless `measurement.<id>` type per measurement."""
        types = dict(self.types)
        for measurement_id in registry.ids():
            types[f"measurement.{measurement_id}"] = frozenset()
        # Copy the model so future fields are retained without updating a hand-written list.
        return self.model_copy(update={"types": types})

    def states_for(self, type_id: str) -> frozenset[str]:
        if type_id not in self.types:
            raise UnknownTypeError(
                f"no layer declares the type {type_id!r}. Either it is a typo, or a layer that "
                f"uses it is being loaded without the layer that declares it — a private "
                f"overlay usually needs the base registry stacked underneath it."
            )
        return self.types[type_id]

    def validate(self, type_id: str, states: Iterable[str]) -> None:
        allowed = self.states_for(type_id)
        for state in states:
            if state not in allowed:
                raise UnknownStateError(
                    coded("MD0009", f"{state!r} is not a declared state for {type_id!r}; "
                    f"allowed: {sorted(allowed)}"),
                    type_id=type_id,
                    state=state,
                )


def _guessed(type_id: str, families: Sequence[frozenset[str]]) -> list[str]:
    """**The fallback until every type declares its extensions** (registry v0.9.3): the id's last
    word as an ending (`annotation.gtf` → `.gtf`), with the readers' family that holds it."""
    suffix = "." + type_id.rsplit(".", 1)[-1]
    return sorted(next((f for f in families if suffix in f), {suffix}))
