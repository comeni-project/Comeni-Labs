"""Read, write, and present installation settings through abstract storage and secret codecs.

Values are read on every use. Server-facing views mask secrets, while trusted consumers receive
opened values only through `get` or `record` as `SecretStr` instances.
"""

from collections.abc import Callable, Mapping
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, JsonValue, SecretStr

from comeni_core.settings.declare import TRUE, IllegalValue, Kind, Setting, Where
from comeni_core.settings.reasons import Designed, Needs, ReadOnlyHere, Reason
from comeni_core.settings.resolve import SETTINGS_KEY_ENV, Resolved, Source, resolve
from comeni_core.settings.sections import Catalogue, Page


class SettingsStore(Protocol):
    def values(self) -> Mapping[str, object]: ...

    def put(self, key: str, value: object, by: str) -> None: ...


class SecretCodec(Protocol):
    def seal(self, plain: str) -> str: ...

    def open(self, sealed: str) -> str: ...


class SettingLocked(Exception):
    """A put on a setting that is locked. Uncoded here; the API adds the code and the 409."""

    def __init__(self, setting: Setting, reason: Reason):
        super().__init__(f"{setting.key} is locked: {reason.says}")
        self.setting = setting
        self.reason = reason


class DesignedOption(SettingLocked):
    """A put of a choice's option that is designed and not built. The API codes it MI0303."""


BROWSER_ONLY = ReadOnlyHere(why="this one is kept by your browser, not the server")

UNREADABLE = Needs(
    what=f"the stored value was sealed under another {SETTINGS_KEY_ENV}; enter it again"
)
"""Reason shown when a stored secret cannot be opened by the current codec."""

LAST4_FLOOR = 12
"""Minimum secret length for showing a four-character suffix."""


class Offer(BaseModel):
    """A value the server suggests writing, with what to call it (#701): *Stop updating* writes
    the release in use."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    label: str
    value: JsonValue


class Shown(BaseModel):
    """What a server may say about a value. For a secret, `value` is always `None`."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    value: JsonValue
    source: Source
    locked: bool
    reason: Reason | None = None
    set: bool | None = None
    last4: str | None = None
    note: str | None = Field(default=None, exclude_if=lambda said: said is None)
    offers: list[Offer] = Field(default_factory=list, exclude_if=lambda none: not none)
    """Values the server suggests writing (#701), drawn as buttons beside the row. Its first user
    is the registry version row (`mendel_api.services.registry_releases.offers`: *Stop updating*
    writes the release in use). Another setting gains offers by registering a function in
    `Installation.offers`; the page needs no change."""
    """A short line the server says under the control, such as where a task's text goes (#698)."""
    checks: bool = Field(default=False, exclude_if=lambda on: not on)
    """A slower check of this value follows at `GET /settings/<key>/check`, so the menu need not
    wait for it (an unreachable model server held the whole page for its timeout)."""


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    setting: Setting
    shown: Shown


class MenuSection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    key: str
    title: str
    lede: str = ""
    order: int
    served_by: Literal["mendel", "wiener"]
    page: str
    entries: list[Entry]


class Menu(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    pages: list[Page]
    """Every page of Settings, in order: both servers serve the same list (#696)."""
    sections: list[MenuSection]


class Installation:
    def __init__(
        self,
        catalogue: Catalogue,
        store: SettingsStore,
        env: Mapping[str, str],
        codec: SecretCodec | None = None,
        *,
        server: Literal["mendel", "wiener"] = "mendel",
        secrets_need: str | None = None,
        reporters: Mapping[str, Callable[[], object]] | None = None,
        checks: Mapping[str, Callable[[], object]] | None = None,
        notes: Mapping[str, Callable[[], str | None]] | None = None,
        offers: Mapping[str, Callable[[], list[Offer]]] | None = None,
    ):
        """Create a settings facade for one serving process.

        `server` controls which sections may be written, `secrets_need` explains an unavailable
        codec, and `reporters` compute read-only values by setting key.
        """
        self.catalogue = catalogue
        self.store = store
        self.env = env
        self.codec = codec
        self.server = server
        self.secrets_need = secrets_need
        self.reporters = dict(reporters or {})
        self.checks = dict(checks or {})
        self.notes = dict(notes or {})
        self.offers = dict(offers or {})

    # Reading and presentation

    def check(self, key: str) -> object:
        """The slower check of one value; `KeyError` when it has none. Never raises otherwise."""
        run = self.checks[key]
        try:
            return run()
        except Exception as failed:  # a check must never take its row down
            return f"could not be checked ({type(failed).__name__})"

    def resolved(self, setting: Setting) -> Resolved:
        if setting.kind is Kind.READONLY and setting.key in self.reporters:
            try:
                value = self.reporters[setting.key]()
            except Exception as failed:  # a report must never take the menu down
                # The type, never the message: a message can carry a host, a path or a DSN.
                value = f"could not be read ({type(failed).__name__})"
            return Resolved(
                value=value,
                source=Source.REPORTED,
                locked=True,
                reason=setting.unavailable or ReadOnlyHere(why="worked out by the server"),
            )
        got = resolve(
            setting,
            self.store.values(),
            self.env,
            secrets_available=self.codec is not None,
            secrets_need=self.secrets_need,
        )
        if setting.kind is Kind.COLLECTION:
            own = self._env_record(setting)
            return got.model_copy(update={"value": ([own] if own else []) + list(got.value or [])})
        if setting.kind is Kind.MODEL and isinstance(got.value, dict):
            names = {r["name"] for r in self._records_of(setting)}
            if got.value["connection"] not in names:
                gone = got.value["connection"]
                return Resolved(
                    value=None,
                    source=Source.DEFAULT,
                    locked=False,
                    reason=Needs(what=f"the connection {gone!r} is gone; choose another"),
                )
        return got

    def _env_record(self, setting: Setting) -> dict | None:
        """Build the first, locked collection record supplied by the environment."""
        spec = setting.from_env
        if spec is None or not any(self.env.get(v, "").strip() for v in spec.present_when):
            return None
        record = {f.field_name: f.default for f in setting.fields}
        record[setting.item_name] = spec.name
        for field_name, variable in spec.fields.items():
            record[field_name] = self.env.get(variable, "").strip() or None
        return {**record, "locked": True}

    def _records_of(self, model: Setting) -> list[dict]:
        assert model.of is not None
        return list(self.resolved(self.catalogue.setting(model.of)).value or [])

    def _secret_fields(self, setting: Setting) -> list[str]:
        return [f.field_name for f in setting.fields if f.kind is Kind.SECRET]

    def record(self, setting: Setting, name: str) -> dict | None:
        """Return one collection record with readable secrets wrapped in `SecretStr`.

        Missing, unavailable, or unreadable secrets become `None` so callers can refuse the
        incomplete record without exposing plaintext or taking down the menu.
        """
        for record in self.resolved(setting).value or []:
            if record[setting.item_name] != name:
                continue
            opened = {k: v for k, v in record.items() if k != "locked"}
            for field in self._secret_fields(setting):
                raw = opened.get(field)
                if not raw:
                    opened[field] = None
                elif record.get("locked"):
                    opened[field] = SecretStr(raw)
                elif self.codec is None:
                    # A secret stored under a now-unavailable codec is unreadable, not plaintext.
                    opened[field] = None
                else:
                    try:
                        opened[field] = SecretStr(self.codec.open(raw)) or None
                    except ValueError:
                        opened[field] = None
            return opened
        return None

    def get(self, setting: Setting) -> object:
        """Return a value for trusted application code, wrapping opened secrets in `SecretStr`."""
        if setting.kind is Kind.COLLECTION:
            return [
                self.record(setting, r[setting.item_name])
                for r in self.resolved(setting).value or []
            ]
        got = self.resolved(setting)
        if setting.kind is not Kind.SECRET or got.value is None:
            return got.value
        if got.source is Source.INSTALLATION:
            assert self.codec is not None  # resolve() locks secrets when there is no codec
            return SecretStr(self.codec.open(str(got.value)))
        return SecretStr(str(got.value))

    def shown(self, setting: Setting) -> Shown:
        shown = self._shown(setting)
        update: dict[str, object] = {}
        if said := self.notes.get(setting.key):
            update["note"] = said()
        if offered := self.offers.get(setting.key):
            update["offers"] = offered()
        return shown.model_copy(update=update) if update else shown

    def _shown(self, setting: Setting) -> Shown:
        got = self.resolved(setting)
        if setting.kind is Kind.COLLECTION:
            return Shown(
                value=[self._masked(setting, r) for r in got.value or []],
                source=got.source,
                locked=got.locked,
                reason=got.reason,
            )
        if setting.kind is not Kind.SECRET:
            # Build explicitly because serialized reasons include their computed `says` field.
            return Shown(
                value=got.value, source=got.source, locked=got.locked, reason=got.reason,
                checks=setting.key in self.checks,
            )
        try:
            secret = self.get(setting)
        except ValueError:
            return Shown(value=None, source=got.source, locked=False, reason=UNREADABLE, set=False)
        plain = secret.get_secret_value() if isinstance(secret, SecretStr) else None
        return Shown(
            value=None,
            source=got.source,
            locked=got.locked,
            reason=got.reason,
            set=bool(plain),
            last4=_last4(plain),
        )

    def _masked(self, setting: Setting, record: dict) -> dict:
        """Return a server-safe record with secret fields reduced to `set` and `last4`."""
        opened = self.record(setting, record[setting.item_name]) or {}
        view = dict(record)
        for field in self._secret_fields(setting):
            secret = opened.get(field)
            plain = secret.get_secret_value() if isinstance(secret, SecretStr) else None
            view[field] = {"set": bool(plain), "last4": _last4(plain)}
        return view

    # Writing

    def put(self, key: str, value: object, by: str) -> Shown:
        setting = self.catalogue.setting(key)
        if setting.where is Where.BROWSER:
            raise SettingLocked(setting, BROWSER_ONLY)
        served_by = self.catalogue.section_of(key).served_by
        if served_by != self.server:
            raise SettingLocked(
                setting, ReadOnlyHere(why=f"{served_by} reports this from its own .env")
            )
        got = self.resolved(setting)
        if got.locked:
            assert got.reason is not None  # resolve() never locks without a reason
            raise SettingLocked(setting, got.reason)
        option = next((o for o in setting.options if o.value == value and o.designed), None)
        if option is not None:
            raise DesignedOption(setting, Designed(where=f"{value} is {option.designed}"))
        if setting.kind is Kind.COLLECTION:
            checked = self._sealed_records(setting, value)
            self._kept_in_use(setting, checked)
        else:
            checked = setting.check(value)
        if setting.kind is Kind.MODEL and checked is not None:
            names = {r["name"] for r in self._records_of(setting)}
            if checked["connection"] not in names:
                raise IllegalValue(f"no connection called {checked['connection']!r}")
        if setting.kind is Kind.SECRET:
            assert self.codec is not None
            checked = self.codec.seal(checked)
        self.store.put(key, checked, by)
        return self.shown(setting)

    def _kept_in_use(self, collection: Setting, records: list[dict]) -> None:
        """**An item a setting names stays** (keys and one source, decision 4): a task names its
        model connection by name, so removing the connection would leave the task naming nothing.
        Refused, naming the settings that use it. An item `.env` gives is not saved here, so it
        is never refused; it goes when `.env` stops giving it."""
        kept = {r[collection.item_name] for r in records}
        if collection.from_env is not None:
            kept.add(collection.from_env.name)
        using = [model.label for model in self.catalogue.settings()
                 if model.kind is Kind.MODEL and model.of == collection.key
                 and isinstance(value := self.store.values().get(model.key), dict)
                 and value.get("connection") not in kept]
        if using:
            raise IllegalValue(f"{', '.join(using)} still use it; choose another there first")

    def _sealed_records(self, setting: Setting, value: object) -> list[dict]:
        """Validate and seal collection records for storage.

        A secret value of `None` retains the stored value, an empty string clears it, and other
        text is sealed. The environment-owned record is never persisted.
        """
        own = setting.from_env.name if setting.from_env else None
        incoming = [
            r for r in (value if isinstance(value, list) else [value])
            if not (isinstance(r, dict) and r.get(setting.item_name) == own)
        ]
        records = setting.check(incoming)
        stored = {
            r[setting.item_name]: r
            for r in self.store.values().get(setting.key, []) or []
            if isinstance(r, dict)
        }
        for record in records:
            for field in self._secret_fields(setting):
                given = record[field]
                if given is None:
                    record[field] = stored.get(record[setting.item_name], {}).get(field)
                elif given == "":
                    record[field] = None
                elif self.codec is None:
                    raise SettingLocked(
                        setting,
                        Needs(
                            what=self.secrets_need
                            or f"{SETTINGS_KEY_ENV} is not set, so keys cannot be stored here (a "
                            "release sets it when installed; a source checkout needs it in .env)"
                        ),
                    )
                else:
                    record[field] = self.codec.seal(given)
        return records

    def menu(self, server: Literal["mendel", "wiener"] = "mendel") -> Menu:
        return Menu(
            pages=list(self.catalogue.pages),
            sections=[
                MenuSection(
                    key=section.key,
                    title=section.title,
                    lede=section.lede,
                    order=section.order,
                    served_by=section.served_by,
                    page=section.page,
                    entries=[Entry(setting=s, shown=self.shown(s)) for s in section.settings],
                )
                for section in self.catalogue.served_by(server)
                if section.requires is None
                or str(self.env.get(section.requires, "")).lower() in TRUE
            ]
        )


def _last4(plain: str | None) -> str | None:
    return plain[-4:] if plain and len(plain) >= LAST4_FLOOR else None
