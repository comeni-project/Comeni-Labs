"""The manifest a registry release signs (#661): the layer's digest and one per piece of code."""

import json
from pathlib import Path

import pytest
from comeni_core import registry_manifest as rm
from comeni_core.artifact.digest import digest_of_directory


def _layer(root: Path) -> Path:
    (root / "registry.yml").write_text("name: test\n")
    for kind, piece, declared in (("formats", "fastq", "format.yml"),
                                  ("measures", "read_length", "measurer.yml")):
        code = root / "measurers" / kind / piece / "piece"
        code.mkdir(parents=True)
        (code / "main.py").write_text(f"# {piece}\n")
        (root / "measurers" / kind / piece / declared).write_text(f"id: {piece}\n")
    (root / "measurers" / "formats" / "README.md").write_text("not a piece\n")
    (root / "measurers" / "codecs" / "plain").mkdir(parents=True)  # no piece/: no code
    return root


def test_build_names_every_piece_folder(tmp_path):
    layer = _layer(tmp_path)
    found = rm.build(layer, "v0.9.0", "abc123")
    assert found.pieces, "no pieces: the check below would assert nothing"
    assert sorted(found.pieces) == ["measurers/formats/fastq", "measurers/measures/read_length"]
    assert found.pieces["measurers/formats/fastq"] == digest_of_directory(
        layer / "measurers" / "formats" / "fastq")
    assert found.layer == digest_of_directory(layer)
    assert (found.tag, found.commit) == ("v0.9.0", "abc123")


def test_canonical_round_trips(tmp_path):
    made = rm.build(_layer(tmp_path), "v0.9.0", "abc123")
    raw = rm.canonical(made)
    assert rm.read(raw) == made
    assert b" " not in raw and list(json.loads(raw)["pieces"]) == sorted(made.pieces)


def test_read_refuses_non_canonical_bytes(tmp_path):
    made = rm.build(_layer(tmp_path), "v0.9.0", "abc123")
    loose = json.dumps(made.model_dump(), indent=2).encode()
    with pytest.raises(ValueError):
        rm.read(loose)


def test_signer_identity_names_the_registry_workflow_and_the_tag():
    """The repository's own spelling, `Comeni-Registry`: a certificate's identity is compared
    exactly, and GitHub writes the name as the repository has it (found signing v0.9.0)."""
    assert rm.signer_identity("v0.9.0") == (
        "https://github.com/comeni-project/Comeni-Registry/.github/workflows/"
        "sign-release.yml@refs/tags/v0.9.0")
    assert rm.SIGNER_ISSUER == "https://token.actions.githubusercontent.com"
