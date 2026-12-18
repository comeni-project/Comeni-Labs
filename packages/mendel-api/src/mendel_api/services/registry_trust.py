"""Whether a registry release is the registry's (#661): its Sigstore bundle, then its files.

A release carries `layer-manifest.json` (`comeni_core.registry_manifest`) and its Sigstore
bundle, made by the registry's own release workflow, keyless. **Trusted means three things**:
the bundle verifies against Sigstore's public trust root for exactly one signer (the registry's
`sign-release.yml`, run for this release's tag, through GitHub's OIDC issuer); the manifest's
bytes are canonical and name this tag; and the files on disk match the manifest's digests.

Sigstore is reached here, in an adapter, never from a pure package. Tests pass a stub `verify`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from comeni_core import registry_manifest as rm
from comeni_core.artifact.digest import digest_of_directory


class Untrusted(Exception):
    """Why a release, or a piece of it, cannot be shown to be the registry's."""


class Verify(Protocol):
    def __call__(self, data: bytes, bundle: bytes, identity: str, issuer: str) -> None: ...


def sigstore_verify(data: bytes, bundle: bytes, identity: str, issuer: str, *,
                    trusted_root: Path | None = None) -> None:
    """Sigstore's own check: the certificate chain, the transparency log and the signer.
    `trusted_root` is for tests, which verify a recorded bundle offline against a recorded trust
    root; production fetches Sigstore's current one."""
    from sigstore.errors import Error as SigstoreError
    from sigstore.models import Bundle, TrustedRoot
    from sigstore.verify import Verifier, policy

    try:
        parsed = Bundle.from_json(bundle)
    except Exception as error:  # noqa: BLE001 — any unreadable bundle is simply not a signature
        raise Untrusted(f"the signature is not a Sigstore bundle: {error}") from None
    try:
        verifier = (Verifier(trusted_root=TrustedRoot.from_file(str(trusted_root)))
                    if trusted_root else Verifier.production())
        verifier.verify_artifact(
            data, parsed, policy.Identity(identity=identity, issuer=issuer))
    except (SigstoreError, policy.VerificationError) as error:
        raise Untrusted(f"the signature does not verify for {identity}: {error}") from None
    except Exception as error:  # noqa: BLE001 — a check that cannot run vouches for nothing
        # Sigstore's trust root could not be fetched or kept (no network, no writable cache):
        # recorded as the reason, never raised, so following releases carries on.
        raise Untrusted(f"the signature could not be checked: {error}") from None


def verified(manifest: bytes, bundle: bytes, tag: str,
             verify: Verify = sigstore_verify) -> rm.LayerManifest:
    """The manifest of release `tag`, once its signature and its bytes are shown to be the
    registry's. `Untrusted` otherwise."""
    verify(manifest, bundle, rm.signer_identity(tag), rm.SIGNER_ISSUER)
    try:
        found = rm.read(manifest)
    except ValueError as error:
        raise Untrusted(f"the signed manifest cannot be read: {error}") from None
    if found.tag != tag:
        raise Untrusted(f"the signed manifest is for {found.tag}, not {tag}")
    return found


def check_layer(layer: Path, manifest: rm.LayerManifest) -> list[str]:
    """What on disk differs from the manifest: the layer as a whole, and each piece folder."""
    problems = []
    if digest_of_directory(layer) != manifest.layer:
        problems.append("the layer's files differ from the signed manifest")
    on_disk = {f.relative_to(layer).as_posix(): f for f in rm.piece_folders(layer)}
    for name in sorted(set(on_disk) | set(manifest.pieces)):
        if name not in manifest.pieces:
            problems.append(f"{name} is not in the signed manifest")
        elif name not in on_disk:
            problems.append(f"{name} is signed but missing")
        elif digest_of_directory(on_disk[name]) != manifest.pieces[name]:
            problems.append(f"{name} differs from the signed manifest")
    return problems
