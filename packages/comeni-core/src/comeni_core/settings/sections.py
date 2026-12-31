"""Ordered settings sections and catalogue-wide declaration invariants."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from comeni_core.settings.declare import Setting

Tone = Literal["ai", "done", "measured", "now", "regions", "ink"]
"""A meaning family from the frontend's tokens, for a page's icon."""


class Page(BaseModel):
    """A part of the Settings page (#696): what the side menu lists and a heading names. Sections
    from either server are drawn under the page they name, in the pages' order."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    key: str
    title: str
    lede: str
    icon: str
    """An icon name the frontend's icon set draws; one it does not know is left out."""
    tone: Tone
    order: int
    tile: str | None = None
    """The setting whose value the page's summary tile shows, at the top of Settings."""
    tile_label: str = ""


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    key: str
    title: str
    lede: str = ""
    """Short user-facing description displayed beneath the section title."""
    order: int
    served_by: Literal["mendel", "wiener"] = "mendel"
    """API responsible for reporting the section and reading its environment."""
    page: str
    """The page it is drawn under."""
    requires: str | None = None
    """An environment switch without which the menu leaves the section out (#701): the forge's
    settings mean nothing where the forge cannot run."""
    settings: tuple[Setting, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _keys_are_ours(self) -> "Section":
        for setting in self.settings:
            if not setting.key.startswith(f"{self.key}."):
                raise ValueError(f"{setting.key} does not belong in section {self.key}")
        return self


class Catalogue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    pages: tuple[Page, ...]
    sections: tuple[Section, ...]

    @model_validator(mode="after")
    def _unique_and_ordered(self) -> "Catalogue":
        seen_keys: set[str] = set()
        seen_env: set[str] = set()
        for section in self.sections:
            for setting in section.settings:
                if setting.key in seen_keys:
                    raise ValueError(f"{setting.key} is declared twice")
                seen_keys.add(setting.key)
                if setting.env is not None:
                    if setting.env in seen_env:
                        raise ValueError(f"{setting.env} pins two settings")
                    seen_env.add(setting.env)
        ordered = tuple(sorted(self.sections, key=lambda s: (s.order, s.key)))
        object.__setattr__(self, "sections", ordered)
        object.__setattr__(self, "pages", tuple(sorted(self.pages, key=lambda p: p.order)))
        pages = {p.key for p in self.pages}
        for section in self.sections:
            if section.page not in pages:
                raise ValueError(
                    f"section {section.key} names page {section.page!r}, which is not declared")
        for page in self.pages:
            if page.tile is not None and page.tile not in seen_keys:
                raise ValueError(f"page {page.key}'s tile names {page.tile}, which is not declared")
        return self

    def settings(self) -> tuple[Setting, ...]:
        return tuple(s for section in self.sections for s in section.settings)

    def setting(self, key: str) -> Setting:
        for setting in self.settings():
            if setting.key == key:
                return setting
        raise KeyError(key)

    def section_of(self, key: str) -> Section:
        for section in self.sections:
            if any(s.key == key for s in section.settings):
                return section
        raise KeyError(key)

    def served_by(self, server: Literal["mendel", "wiener"]) -> tuple[Section, ...]:
        return tuple(s for s in self.sections if s.served_by == server)
