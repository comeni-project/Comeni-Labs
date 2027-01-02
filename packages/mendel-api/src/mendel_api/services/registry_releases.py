"""The app follows registry releases (forge MVP 6, spec §3).

`follow`, on the worker's cron, reads what is published, fetches what it wants into a read-only
folder of its own, and switches `current` only to a release that **loads**. Each release's
signature is checked too (#661): `signature.json` beside it says `verified`, `unsigned` or why it
is untrusted, and a verified release keeps its signed manifest beside it, which every piece is
checked against before it runs. In `warn` mode a release that is not verified is still used.
Everything else stays as it was: offline keeps the newest it has, a pinned installation never
moves, and with no release at all the configured root runs. `status.json` is how the other
services learn why.
"""

import logging
import os
import shutil
import stat
from datetime import UTC, datetime
from pathlib import Path

import yaml
from comeni_core import registry_manifest as rm
from comeni_core.artifact.digest import digest_of_directory
from comeni_core.settings import catalogue
from comeni_core.settings.installation import Offer
from mendel_compiler.locate import RELEASE_FILE
from mendel_forge.releases import Release, ReleaseUnavailable, newest_first
from mendel_resolver import layers
from pydantic import BaseModel

from mendel_api.services import registry_trust
from mendel_api.services.github_releases import source
from mendel_api.services.installation import installation
from mendel_api.settings import CURRENT, settings

log = logging.getLogger(__name__)

STATUS = "status.json"
SIGNATURE = "signature.json"
VERIFIED, UNSIGNED = "verified", "unsigned"

verify: registry_trust.Verify = registry_trust.sigstore_verify
"""Sigstore's check; a module attribute so tests stand a stub in for it."""
LATEST = "latest"


class FollowStatus(BaseModel):
    using: str | None = None
    """The tag in use, or `None` for the configured root."""
    wanted: str = LATEST
    checked_at: datetime | None = None
    problem: str | None = None
    """Why the app is not on what it wants, when it is not."""
    refused: dict[str, str] = {}
    """Releases that failed to fetch or load, by tag, and why."""
    signature: str | None = None
    """What the release in use showed (#661): `verified`, `unsigned`, or `untrusted: <why>`."""
    published: list[Release] = []
    """What was published at the last check, newest first, with its notes: Versions reads it here,
    so a look at the page never asks GitHub."""


def _wanted() -> str:
    said = installation().get(catalogue.REGISTRY_RELEASE)
    return said.strip() if isinstance(said, str) and said.strip() else LATEST


def status() -> FollowStatus:
    path = _root() / STATUS if settings.registries_root else None
    if path is None or not path.is_file():
        return FollowStatus(wanted=_wanted())
    return FollowStatus.model_validate_json(path.read_text())


def _root() -> Path:
    return Path(settings.registries_root)


def _write_status(found: FollowStatus) -> None:
    temporary = _root() / f"{STATUS}.new"
    temporary.write_text(found.model_dump_json())
    temporary.replace(_root() / STATUS)


def _using() -> str | None:
    current = _root() / CURRENT
    return current.read_text().strip() if current.is_file() else None


def _switch(tag: str) -> None:
    temporary = _root() / f"{CURRENT}.new"
    temporary.write_text(tag)
    temporary.replace(_root() / CURRENT)  # atomic: a reader sees one tag or the other


def _fetched(tag: str) -> Path:
    return _root() / tag / "layer"


def _fetch(tag: str) -> Path:
    """The release's layer on disk, fetched once, read-only, with its `release.yml` beside it."""
    layer = _fetched(tag)
    if layer.is_dir():
        return layer
    _discard(tag)
    partial = _root() / f".{tag}.partial"
    commit = source().download(tag, partial / "layer")
    (partial / RELEASE_FILE).write_text(yaml.safe_dump({
        "repository": f"https://github.com/{_repository()}", "tag": tag, "commit": commit,
        "digest": str(digest_of_directory(partial / "layer")),
    }))
    _read_only(partial)
    os.chmod(partial, stat.S_IRWXU)
    partial.rename(_root() / tag)
    return layer


def _signed(tag: str) -> str:
    """Check release `tag`'s signature and its files, once; look again while it is unsigned,
    since the registry's workflow attaches the signature just after the release is published."""
    folder = _root() / tag
    said = folder / SIGNATURE
    if said.is_file():
        found = said.read_text().strip()
        if found != UNSIGNED:
            return found
    found, manifest = _check_signature(tag, folder / "layer")
    if manifest is not None:
        (folder / rm.MANIFEST).write_bytes(manifest)
    said.write_text(found)
    return found


def _check_signature(tag: str, layer: Path) -> tuple[str, bytes | None]:
    where = source()
    manifest, bundle = where.asset(tag, rm.MANIFEST), where.asset(tag, rm.BUNDLE)
    if manifest is None or bundle is None:
        return UNSIGNED, None
    try:
        found = registry_trust.verified(manifest, bundle, tag, verify=verify)
    except registry_trust.Untrusted as error:
        return f"untrusted: {error}", None
    problems = registry_trust.check_layer(layer, found)
    if problems:
        return f"untrusted: {'; '.join(problems)}", None
    return VERIFIED, manifest


def manifest_of(layer: Path) -> rm.LayerManifest | None:
    """The signed manifest of the release whose layer is `layer`, when it was verified; `None`
    for an unsigned or untrusted release and for the configured root."""
    folder = layer.parent
    said = folder / SIGNATURE
    if not said.is_file() or said.read_text().strip() != VERIFIED:
        return None
    return rm.read((folder / rm.MANIFEST).read_bytes())


def _read_only(folder: Path) -> None:
    for path in sorted(folder.rglob("*"), reverse=True):
        path.chmod(path.stat().st_mode & ~0o222)


def _writable(folder: Path) -> None:
    folder.chmod(folder.stat().st_mode | stat.S_IRWXU)
    for path in folder.rglob("*"):
        path.chmod(path.stat().st_mode | stat.S_IRWXU)


def _discard(tag: str) -> None:
    """Whatever a failed fetch left: a folder that holds no release must not look like one."""
    partial = _root() / f".{tag}.partial"
    if partial.exists():
        _writable(partial)
        shutil.rmtree(partial)


def _usable(tag: str, refused: dict[str, str]) -> bool:
    try:
        layers.load([_fetch(tag)])
    except (ValueError, OSError, ReleaseUnavailable) as error:
        log.warning("registry release %s is not usable: %s", tag, error)
        refused[tag] = str(error).splitlines()[0]
        _discard(tag)
        return False
    signed = _signed(tag)
    if signed == VERIFIED:
        return True
    if settings.registry_signatures == "require":
        log.warning("registry release %s is refused: %s", tag, signed)
        refused[tag] = f"not shown to be the registry's ({signed})"
        return False
    log.warning("registry release %s is used, but %s", tag, signed)
    return True


def follow() -> str | None:
    """One look at what is published. Returns the tag in use, or `None` for the configured root."""
    if not settings.registries_root:
        return None
    _root().mkdir(parents=True, exist_ok=True)
    wanted, problem, refused = _wanted(), None, {}
    try:
        published = newest_first(source().releases())
    except ReleaseUnavailable as error:
        published, problem = _on_disk(), f"keeping what is here: {error}"
    chosen = _choose(wanted, published, refused)
    if chosen is not None and chosen != _using():
        _switch(chosen)
    if chosen is None and wanted != LATEST:
        problem = problem or f"release {wanted} is not available; nothing changed"
    elif refused and problem is None:
        problem = _refusals(refused, _using())
    using = _using()
    signature = (_root() / using / SIGNATURE) if using else None
    _write_status(FollowStatus(using=using, wanted=wanted, checked_at=datetime.now(UTC),
                               problem=problem, refused=refused, published=published,
                               signature=signature.read_text().strip()
                               if signature and signature.is_file() else None))
    return _using()


def _refusals(refused: dict[str, str], using: str | None) -> str:
    """Which releases this installation cannot use, and why, so a person can act (#535): it said
    only "4 release(s) could not be used"."""
    tags = newest_first([Release(tag=tag) for tag in refused]) or [
        Release(tag=tag) for tag in sorted(refused)]
    named = "; ".join(f"{r.tag}: {refused[r.tag]}" for r in tags[:3])
    more = f"; and {len(tags) - 3} more" if len(tags) > 3 else ""
    # Every refused one is newer than the one in use: following the newest stops at the first
    # this Mendel can read, and a release a person pinned that fails says so another way.
    held = f"Using {using}, the newest release this Mendel can read. " if using else ""
    return (f"{held}This Mendel cannot use {len(tags)} published release"
            f"{'' if len(tags) == 1 else 's'} ({named}{more}). Update Mendel to use "
            f"{'it' if len(tags) == 1 else 'them'}.")


def _choose(wanted: str, published: list[Release], refused: dict[str, str]) -> str | None:
    if wanted != LATEST:
        here = wanted in {r.tag for r in published} or _fetched(wanted).is_dir()
        return wanted if here and _usable(wanted, refused) else None
    return next((r.tag for r in published if _usable(r.tag, refused)), None)


def _on_disk() -> list[Release]:
    folders = [p.name for p in _root().iterdir() if (p / "layer").is_dir()]
    return newest_first([Release(tag=name) for name in folders])


def describe() -> str:
    """What Settings says about the release in use, in short plain sentences (#701)."""
    found = status()
    if not found.using:
        said = ["Using the tool folder this install was set up with."]
    elif found.wanted == LATEST:
        said = [f"Using {found.using}.", "Newer versions are picked up as they come out."]
    else:
        said = [f"Staying on {found.using}."]
    if found.using and found.signature and found.signature != VERIFIED:
        said.append("Its code is not signed by the registry." if found.signature == UNSIGNED
                    else f"Its code is not trusted: {found.signature.removeprefix('untrusted: ')}.")
    if found.problem:
        said.append(found.problem)
    return " ".join(said)


def offers() -> list[Offer]:
    """The one button the version row offers (#701): stay on the release in use while following
    the latest, or follow the latest again once pinned. Nothing until a release is in use."""
    found = status()
    if not found.using:
        return []
    if found.wanted == LATEST:
        return [Offer(label="Stop updating", value=found.using)]
    return [Offer(label="Update again", value=LATEST)]



class Version(BaseModel):
    tag: str
    published_at: datetime | None = None
    notes: str = ""
    in_use: bool = False
    signature: str | None = None
    """What its signature showed once fetched (`verified`, `unsigned`, `untrusted: …`); none
    before."""
    compare_url: str | None = None
    """Its changes on GitHub against the release before it; none for the oldest listed."""


class VersionsPage(BaseModel):
    using: str | None = None
    wanted: str = LATEST
    checked_at: datetime | None = None
    problem: str | None = None
    releases: list[Version] = []


def _repository() -> str:
    from mendel_api.services.publishing_access import repository

    return repository()


def versions() -> VersionsPage:
    """**Versions, for everyone** (usability part 6): what the last check found published, with
    its notes, which is in use and what its signature showed. Read from the status the check
    wrote, never from GitHub."""
    found = status()
    tags = [r.tag for r in found.published]

    def signature(tag: str) -> str | None:
        said = _root() / tag / SIGNATURE if settings.registries_root else None
        return said.read_text().strip() if said and said.is_file() else None

    repo = f"https://github.com/{_repository()}"
    return VersionsPage(
        using=found.using, wanted=found.wanted, checked_at=found.checked_at, problem=found.problem,
        releases=[Version(tag=r.tag, published_at=r.published_at, notes=r.notes,
                          in_use=r.tag == found.using, signature=signature(r.tag),
                          compare_url=(f"{repo}/compare/{tags[i + 1]}...{r.tag}"
                                       if i + 1 < len(tags) else None))
                  for i, r in enumerate(found.published)])
