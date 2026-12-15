"""Before a piece runs on this server, its files are checked against the release's signed
manifest (#661). `require` leaves out a piece that differs, or that no verified release vouches
for; `warn`, for now, keeps it and logs why."""

import logging
import shutil

import pytest
from comeni_core import registry_manifest as rm
from mendel_api.services import measurers, registry, registry_releases
from mendel_api.settings import CURRENT, settings
from support.paths import REGISTRY

FASTQ = "measurers/formats/fastq"


@pytest.fixture
def release(tmp_path, monkeypatch):
    """A followed, verified release `v0.9.0`: a copy of the shipped registry and its manifest."""
    root = tmp_path / "registries"
    layer = root / "v0.9.0" / "layer"
    shutil.copytree(REGISTRY, layer, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    (root / "v0.9.0" / rm.MANIFEST).write_bytes(rm.canonical(rm.build(layer, "v0.9.0", "a" * 40)))
    (root / "v0.9.0" / registry_releases.SIGNATURE).write_text(registry_releases.VERIFIED)
    (root / CURRENT).write_text("v0.9.0")
    monkeypatch.setattr(settings, "registries_root", root)
    return layer


def _change_fastq(layer):
    code = next((layer / FASTQ / "piece").glob("*.py"))
    code.write_text(code.read_text() + "\n# changed after signing\n")


def test_a_piece_matching_the_manifest_is_usable(release, monkeypatch):
    monkeypatch.setattr(settings, "registry_signatures", "require")
    assert "fastq" in measurers.usable_pieces(registry.stack()).formats


def test_a_changed_piece_is_left_out_in_require_mode(release, monkeypatch):
    monkeypatch.setattr(settings, "registry_signatures", "require")
    _change_fastq(release)
    usable = measurers.usable_pieces(registry.stack())
    assert usable.formats, "the other formats still run"
    assert "fastq" not in usable.formats


def test_a_changed_piece_is_logged_and_kept_in_warn_mode(release, monkeypatch, caplog):
    monkeypatch.setattr(settings, "registry_signatures", "warn")
    monkeypatch.setattr(measurers, "_warned", set())  # logged once per process
    _change_fastq(release)
    with caplog.at_level(logging.WARNING):
        assert "fastq" in measurers.usable_pieces(registry.stack()).formats
    assert any(FASTQ in r.getMessage() and "differs" in r.getMessage() for r in caplog.records)


def test_an_unsigned_root_is_left_out_in_require_mode_and_kept_in_warn_mode(monkeypatch):
    """No release followed: the configured root, which nothing signed."""
    monkeypatch.setattr(settings, "registries_root", None)
    monkeypatch.setattr(settings, "registry_signatures", "warn")
    assert "fastq" in measurers.usable_pieces(registry.stack()).formats
    monkeypatch.setattr(settings, "registry_signatures", "require")
    usable = measurers.usable_pieces(registry.stack())
    assert usable.formats == {} and usable.codecs == {} and usable.measurers == {}
