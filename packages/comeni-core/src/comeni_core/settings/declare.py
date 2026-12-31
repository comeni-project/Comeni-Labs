"""Strict declarations and value validation for installation settings.

Each setting is declared once and consumed generically by resolution, menus, and APIs. Factory
methods identify the setting kind, while model validation rejects incoherent declarations.
"""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, JsonValue, field_validator, model_validator

from comeni_core.settings.reasons import Reason

LOWER = frozenset("abcdefghijklmnopqrstuvwxyz")
DIGITS = frozenset("0123456789")


def _is_key(key: str) -> bool:
    """Return whether `key` contains valid lowercase dotted identifier segments."""
    parts = key.split(".")
    return len(parts) >= 2 and all(
        part and part[0] in LOWER and set(part) <= LOWER | DIGITS | {"_"} for part in parts
    )

DESCRIPTION_FLOOR = 20
"""Shorter than this is a label repeated, not an explanation."""
DESCRIPTION_CEILING = 200
"""Longer than this is a paragraph; the page shows one line under each label (#694)."""

TRUE = frozenset({"1", "true", "yes", "on"})
FALSE = frozenset({"0", "false", "no", "off"})


class IllegalValue(ValueError):
    """A value this setting cannot hold. Uncoded here; the API that refuses it adds the code."""


class Kind(StrEnum):
    CHOICE = "choice"
    TEXT = "text"
    NUMBER = "number"
    TOGGLE = "toggle"
    SECRET = "secret"
    READONLY = "readonly"
    MODEL = "model"
    """`None` — the default model — or `{"connection": name, "model": id}`, optionally with
    `TUNING` keys for that call."""
    COLLECTION = "collection"
    """A list of records, each keyed by field name. Connections are one."""


class Control(StrEnum):
    """How the page draws a setting (#695). One component per control in one frontend registry,
    so the page never asks which setting it is drawing."""

    SEGMENTED = "segmented"
    """A row of options, one picked."""
    CARDS = "cards"
    """A few options as cards, each with a line under its name (Pacing)."""
    PREVIEWS = "previews"
    """Options shown as small pictures of themselves (Theme)."""
    SENTENCE = "sentence"
    """The label is a sentence and the options a select inside it (lost after)."""
    TIMELINE = "timeline"
    """A point on one time axis: how long something is kept (Data storage)."""
    TOGGLE = "toggle"
    TEXT = "text"
    NUMBER = "number"
    SECRET = "secret"
    MODEL = "model"
    REPORT = "report"
    """A value the server reports; nothing to change."""
    COLLECTION = "collection"
    CONNECTIONS = "connections"
    """Model connections, with their detected models."""
    RUNNERS = "runners"
    """Places to run, from the runner registry."""
    SOURCES = "sources"
    """Cloud data."""
    RELEASE = "release"
    """Which registry release to build with: the server's sentence and its offers as buttons."""


SUITS: dict["Kind", frozenset[Control]] = {}
"""Which controls can draw each kind; filled once `Kind` exists, below."""


REASONING_EFFORTS = ("none", "minimal", "low", "medium", "high")
TUNING: dict[str, str] = {
    "temperature": "a temperature from 0 to 2",
    "reasoning_effort": f"a reasoning effort: {', '.join(REASONING_EFFORTS)}",
    "timeout_seconds": "a timeout above 0 seconds",
}
"""Optional keys of a model choice that tune its call (#457). A reasoning model refuses
temperature 0, so the temperature belongs to the model chosen, not to the installation."""


def _tuning_problem(key: str, value: Any) -> str | None:
    number = isinstance(value, int | float) and not isinstance(value, bool)
    ok = {
        "temperature": number and 0 <= value <= 2,
        "reasoning_effort": value in REASONING_EFFORTS,
        "timeout_seconds": number and value > 0,
    }.get(key)
    if ok is None:
        return f"{key} is not a model setting"
    return None if ok else f"{key} must be {TUNING[key]}"


SUITS.update({
    Kind.CHOICE: frozenset({Control.SEGMENTED, Control.CARDS, Control.PREVIEWS, Control.SENTENCE,
                            Control.TIMELINE}),
    Kind.TEXT: frozenset({Control.TEXT, Control.RELEASE}),
    Kind.NUMBER: frozenset({Control.NUMBER}),
    Kind.TOGGLE: frozenset({Control.TOGGLE}),
    Kind.SECRET: frozenset({Control.SECRET}),
    Kind.READONLY: frozenset({Control.REPORT}),
    Kind.MODEL: frozenset({Control.MODEL}),
    Kind.COLLECTION: frozenset({Control.COLLECTION, Control.CONNECTIONS, Control.RUNNERS,
                                Control.SOURCES}),
})
DRAWN_AS: dict[Kind, Control] = {
    Kind.CHOICE: Control.SEGMENTED, Kind.TEXT: Control.TEXT, Kind.NUMBER: Control.NUMBER,
    Kind.TOGGLE: Control.TOGGLE, Kind.SECRET: Control.SECRET, Kind.READONLY: Control.REPORT,
    Kind.MODEL: Control.MODEL, Kind.COLLECTION: Control.COLLECTION,
}
"""A setting that declares no control is drawn the plain way for its kind."""


class Where(StrEnum):
    """Persistence boundary for a setting; browser values never reach the server."""

    INSTALLATION = "installation"
    BROWSER = "browser"


class ChoiceOption(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    value: str
    label: str
    description: str | None = None
    """A line under the option's name, where the control draws one (cards)."""
    designed: str | None = None
    """Explanation shown when an option is designed but unavailable."""


FROM_ENV = "From .env"
"""Display name for the locked collection record assembled from environment variables."""


class EnvItem(BaseModel):
    """A locked collection record assembled from declared environment variables."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    present_when: tuple[str, ...]
    """Environment variables of which any one makes the record present."""
    fields: dict[str, str]

    @field_validator("present_when", mode="before")
    @classmethod
    def _one_or_many(cls, value: Any) -> Any:
        return (value,) if isinstance(value, str) else value


class Setting(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    key: str
    label: str
    description: str
    """What the setting is, in one plain line, shown under its label."""
    consequence: str | None = None
    """What changing it does: the (?) card's *If you change it* (#694, #697). Every changeable
    top-level setting declares one (`test_settings_catalogue`)."""
    kind: Kind
    control: Control | None = None
    """How the page draws it; derived from `kind` when not declared (#695)."""
    group: str | None = None
    """Rows that share a group open together under one disclosure titled by it (#698)."""
    default: JsonValue = None
    env: str | None = None
    """Environment variable that pins and locks this setting when present."""
    options: tuple[ChoiceOption, ...] = ()
    minimum: float | None = None
    maximum: float | None = None
    unavailable: Reason | None = None
    """Reason the whole setting is visible but unavailable."""
    where: Where = Where.INSTALLATION
    fields: tuple["Setting", ...] = ()
    """Field declarations for each record in a collection setting."""
    item_name: str = "name"
    from_env: EnvItem | None = None
    actions: tuple[str, ...] = ()
    """API actions offered for each collection record, such as `test` or `models`."""
    inherit_default: bool = True
    """For model settings, whether an unset choice uses the default model or stays off."""
    of: str | None = None
    """Collection key from which a model setting selects its connection."""

    @property
    def field_name(self) -> str:
        return self.key.rsplit(".", 1)[1]

    @field_validator("key")
    @classmethod
    def _key(cls, key: str) -> str:
        if not _is_key(key):
            raise ValueError(f"key {key!r} must be dotted and lower case, as `section.name`")
        return key

    @field_validator("description")
    @classmethod
    def _description(cls, text: str) -> str:
        text = " ".join(text.split())
        if len(text) < DESCRIPTION_FLOOR:
            raise ValueError(
                f"a description says what the setting is, in {DESCRIPTION_FLOOR}+ characters")
        if len(text) > DESCRIPTION_CEILING:
            raise ValueError(f"a description is one line: {DESCRIPTION_CEILING} characters at "
                             "most; what changing it does goes in `consequence`")
        return text

    @model_validator(mode="after")
    def _drawn(self) -> "Setting":
        if self.control is None:
            object.__setattr__(self, "control", DRAWN_AS[self.kind])
        elif self.control not in SUITS[self.kind]:
            raise ValueError(
                f"control {self.control.value!r} cannot draw a {self.kind.value} setting")
        return self

    @model_validator(mode="after")
    def _coherent(self) -> "Setting":
        if self.kind is Kind.CHOICE:
            values = [o.value for o in self.options]
            if not values or len(set(values)) != len(values):
                raise ValueError("a choice needs options, each value once")
            if any(o.value == self.default and o.designed for o in self.options):
                raise ValueError("a default must be built: a designed option cannot be one")
        elif self.options:
            raise ValueError("options belong to a choice only")
        if self.kind is Kind.SECRET and self.default is not None:
            raise ValueError("a secret has no default: a default secret is a published one")
        if self.where is Where.BROWSER and self.env is not None:
            raise ValueError("a browser setting cannot be pinned by the server's .env")
        if self.kind is Kind.COLLECTION:
            names = [f.field_name for f in self.fields]
            if self.item_name not in names:
                raise ValueError(f"a collection's records need a {self.item_name!r} field")
            if self.from_env and set(self.from_env.fields) - set(names):
                raise ValueError(
                    f"from_env names fields the records do not have: "
                    f"{sorted(set(self.from_env.fields) - set(names))}"
                )
        elif self.fields or self.from_env or self.actions:
            raise ValueError("fields, from_env and actions belong to a collection only")
        if self.kind is Kind.MODEL and not self.of:
            raise ValueError("a model setting says which collection it picks from, as `of`")
        if self.kind not in (Kind.SECRET, Kind.READONLY):
            try:
                self.check(self.default)
            except IllegalValue as refused:
                raise ValueError(f"default {self.default!r}: {refused}") from None
        return self

    def check(self, value: Any) -> Any:
        """The value, if this setting can hold it; `IllegalValue` otherwise."""
        match self.kind:
            case Kind.CHOICE:
                legal = [o.value for o in self.options]
                if value not in legal:
                    raise IllegalValue(f"{value!r} is not one of {', '.join(legal)}")
            case Kind.TEXT:
                if not isinstance(value, str):
                    raise IllegalValue("a text setting holds text")
            case Kind.NUMBER:
                if isinstance(value, bool) or not isinstance(value, int | float):
                    raise IllegalValue("a number setting holds a number")
                if self.minimum is not None and value < self.minimum:
                    raise IllegalValue(f"{value} is below the minimum, {self.minimum:g}")
                if self.maximum is not None and value > self.maximum:
                    raise IllegalValue(f"{value} is above the maximum, {self.maximum:g}")
            case Kind.TOGGLE:
                if not isinstance(value, bool):
                    raise IllegalValue("a toggle is on or off")
            case Kind.SECRET:
                if not isinstance(value, str) or not value.strip():
                    raise IllegalValue("a secret cannot be empty")
            case Kind.MODEL:
                if value is not None and (
                    not isinstance(value, dict)
                    or not {"connection", "model"} <= set(value)
                    or not all(isinstance(value[k], str) and value[k].strip()
                               for k in ("connection", "model"))
                ):
                    raise IllegalValue("a model is a connection and a model id, or the default")
                for key in sorted(set(value or {}) - {"connection", "model"}):
                    if problem := _tuning_problem(key, value[key]):
                        raise IllegalValue(problem)
            case Kind.COLLECTION:
                return self._records(value)
            case Kind.READONLY:
                raise IllegalValue("this setting is read-only here")
        return value

    def parse_env(self, raw: str) -> Any:
        """A value from `.env`'s text. Checked by the caller, which knows the variable's name."""
        if self.kind is Kind.TOGGLE:
            lowered = raw.lower()
            if lowered in TRUE:
                return True
            if lowered in FALSE:
                return False
            raise IllegalValue(f"{raw!r} is not on or off")
        if self.kind is Kind.NUMBER:
            try:
                number = float(raw)
            except ValueError:
                raise IllegalValue(f"{raw!r} is not a number") from None
            return int(number) if number.is_integer() else number
        if self.kind is Kind.MODEL:
            return {"connection": FROM_ENV, "model": raw}
        return raw

    def _records(self, value: Any) -> list[dict[str, Any]]:
        if not isinstance(value, list) or not all(isinstance(r, dict) for r in value):
            raise IllegalValue("a list of records")
        by_name = {f.field_name: f for f in self.fields}
        records, seen = [], set()
        for record in value:
            unknown = set(record) - set(by_name)
            if unknown:
                raise IllegalValue(f"no field called {', '.join(sorted(unknown))}")
            name = record.get(self.item_name)
            if not isinstance(name, str) or not name.strip():
                raise IllegalValue(f"every record needs a {self.item_name}")
            if name in seen:
                raise IllegalValue(f"{name!r} is named twice")
            seen.add(name)
            clean = {}
            for field_name, field in by_name.items():
                raw = record.get(field_name, field.default)
                if field.kind is Kind.SECRET:
                    if raw is not None and not isinstance(raw, str):
                        raise IllegalValue(f"{field_name} is text")
                    clean[field_name] = raw
                else:
                    clean[field_name] = field.check(raw)
            records.append(clean)
        return records

    # Factories keep catalogue declarations explicit about their setting kind.

    @classmethod
    def choice(
        cls,
        *,
        options: list[tuple[str, str]],
        designed: dict[str, str] | None = None,
        described: dict[str, str] | None = None,
        **fields: Any,
    ) -> "Setting":
        """`designed` maps an option's value to why it is not built yet; `described` to the line
        under its name."""
        designed = designed or {}
        described = described or {}
        unknown = (set(designed) | set(described)) - {v for v, _ in options}
        if unknown:
            raise ValueError(f"designed names options that do not exist: {sorted(unknown)}")
        return cls(
            kind=Kind.CHOICE,
            options=tuple(
                ChoiceOption(value=v, label=label, description=described.get(v),
                             designed=designed.get(v))
                for v, label in options
            ),
            **fields,
        )

    @classmethod
    def text(cls, **fields: Any) -> "Setting":
        return cls(kind=Kind.TEXT, **{"default": "", **fields})

    @classmethod
    def number(cls, **fields: Any) -> "Setting":
        return cls(kind=Kind.NUMBER, **fields)

    @classmethod
    def toggle(cls, **fields: Any) -> "Setting":
        return cls(kind=Kind.TOGGLE, **fields)

    @classmethod
    def secret(cls, **fields: Any) -> "Setting":
        return cls(kind=Kind.SECRET, **fields)

    @classmethod
    def readonly(cls, **fields: Any) -> "Setting":
        return cls(kind=Kind.READONLY, **fields)

    @classmethod
    def model(cls, **fields: Any) -> "Setting":
        return cls(kind=Kind.MODEL, **fields)

    @classmethod
    def collection(cls, **fields: Any) -> "Setting":
        return cls(kind=Kind.COLLECTION, **{"default": [], **fields})
