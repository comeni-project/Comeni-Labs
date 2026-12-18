"""What a registry release signs (#661): the layer's digest, and one digest per piece of code.

A registry piece (a codec, a format reader, a code measurer) is Python that runs on a lab's
server against people's files. The registry's release workflow builds this manifest at the
release's tag and signs it with Sigstore, keyless: the signature binds it to that workflow, in
that repository, at that tag (`signer_identity`). An installation verifies the signature when it
follows the release, then compares each piece's folder with its digest here before the piece runs.

**The bytes are canonical**: the model's own compact JSON, fields in their declared order and
pieces sorted by folder, so the signed bytes and the parsed manifest cannot disagree: `read`
refuses anything that is not exactly `canonical`.

Pure: it reads a layer's files and touches no network. Verification, which does, is
`mendel_api.services.registry_trust`; the registry's workflow writes the manifest with
`mendel manifest --registry <layer> --tag <tag> --commit <sha>`.
"""

from pathlib import Path

from pydantic import BaseModel, ConfigDict

from comeni_core.artifact.digest import digest_of_directory
from comeni_core.declared.layered import PIECE_DECLARATIONS, PIECE_DIR

SIGNER_ISSUER = "https://token.actions.githubusercontent.com"
"""GitHub Actions' OIDC issuer: the signature was made by a workflow run, not a person's key."""

SIGNER_WORKFLOW = (
    "https://github.com/comeni-project/Comeni-Registry/.github/workflows/sign-release.yml")
"""Spelled as the repository is named: a certificate's identity is compared exactly."""

MANIFEST = "layer-manifest.json"
BUNDLE = "layer-manifest.json.sigstore.json"


def signer_identity(tag: str) -> str:
    """Who may have signed release `tag`: the registry's signing workflow, run for that tag."""
    return f"{SIGNER_WORKFLOW}@refs/tags/{tag}"


class LayerManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tag: str
    commit: str
    layer: str
    """`digest_of_directory` of the whole layer."""
    pieces: dict[str, str]
    """Each piece folder (`measurers/<kind>/<id>`, relative to the layer) and its digest."""


def piece_folders(layer: Path) -> list[Path]:
    """Every folder of piece code: `measurers/<kind>/<id>` with a `piece/` beside a declaration."""
    base = layer / "measurers"
    if not base.is_dir():
        return []
    return sorted(
        folder for folder in base.glob("*/*")
        if (folder / PIECE_DIR).is_dir()
        and any((folder / name).is_file() for name in PIECE_DECLARATIONS)
    )


def build(layer: Path, tag: str, commit: str) -> LayerManifest:
    return LayerManifest(
        tag=tag, commit=commit, layer=digest_of_directory(layer),
        pieces={f.relative_to(layer).as_posix(): digest_of_directory(f)
                for f in piece_folders(layer)},
    )


def canonical(manifest: LayerManifest) -> bytes:
    ordered = manifest.model_copy(update={"pieces": dict(sorted(manifest.pieces.items()))})
    return ordered.model_dump_json().encode()


def read(raw: bytes) -> LayerManifest:
    """The manifest in `raw`, which must be exactly its canonical bytes."""
    parsed = LayerManifest.model_validate_json(raw)
    if canonical(parsed) != raw:
        raise ValueError("the manifest's bytes are not canonical JSON")
    return parsed
