"""**A new download option is one class and one entry** (2026-12-19). These hold the shape: the
list is well formed, and nothing that walks it knows what is in it."""

import io
import re
import zipfile

import pytest
from comeni_core.zipstream import Entry, stream
from mendel_api.services.download import assemble
from mendel_api.services.download.base import DownloadOption, Offer
from mendel_api.services.download.options import OPTIONS
from mendel_api_tests.kept import kept as kept  # noqa: F401
from support.paths import PACKAGES

SERVICES = PACKAGES / "mendel-api/src/mendel_api"


class Letter(DownloadOption):
    key = "letter"
    label = "A letter"
    about = "Nobody has heard of it"
    notice = "Read it first"
    requires = "pipeline"

    def offer(self, subject):
        return Offer(detail="1 page", bytes=7)

    def entries(self, subject, context):
        return [Entry("letter.txt", b"Dear PI")]

    def readme(self, subject, context):
        return "## The letter\n\nIt is in `letter.txt`."


def test_a_new_option_needs_only_its_class(kept, monkeypatch):  # noqa: F811
    monkeypatch.setattr(assemble, "OPTIONS", (*OPTIONS, Letter()))
    subject = assemble.subject(kept)
    shown = assemble.listing(subject)[-1]
    assert shown.model_dump() == {
        "key": "letter", "label": "A letter", "about": "Nobody has heard of it",
        "default": False, "requires": "pipeline", "notice": "Read it first",
        "detail": "1 page", "bytes": 7, "refused": None}
    entries = assemble.build(subject, ["pipeline", "letter"])
    with zipfile.ZipFile(io.BytesIO(b"".join(stream(entries)))) as zf:
        assert zf.read("letter.txt") == b"Dear PI"
        assert "## The letter" in zf.read("README.md").decode()


def test_options_are_well_formed():
    keys = [o.key for o in OPTIONS]
    assert keys and len(set(keys)) == len(keys)
    by_key = {o.key: o for o in OPTIONS}
    for at, option in enumerate(OPTIONS):
        assert option.label and option.about
        if option.requires is not None:
            assert option.requires in keys[:at], f"{option.key} comes before what it requires"
            assert by_key[option.requires].default or not option.default


@pytest.mark.parametrize("path", [
    SERVICES / "services/download/assemble.py", SERVICES / "services/download/base.py",
    SERVICES / "routes/download.py",
    PACKAGES / "mendel-compiler/src/mendel_compiler/readme.py"])
def test_only_options_know_their_keys(path):
    """`pipeline` is also a word routes are tagged with, so it is looked for as a comparison."""
    text = path.read_text()
    keys = [o.key for o in OPTIONS if o.key != "pipeline"]
    assert [key for key in keys if re.search(rf"""["']{key}["']""", text)] == []
    assert not re.search(r"""(==|!=|\bin)\s*["']pipeline["']""", text)
