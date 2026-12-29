"""Read reproducible registry-layer locators from local Git metadata.

Layers outside Git or without a usable network remote produce partial locator evidence rather
than guessed provenance. Credentials are removed from recorded remote URLs.
"""

import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

from comeni_core import yaml_strict
from comeni_core.artifact.lockfile import Locator, LockedLayer
from comeni_core.declared.layer import layer_name
from comeni_core.diagnostics import coded
from comeni_core.spell.marks import LayerName, RepoUrl
from pydantic import TypeAdapter, ValidationError

_URL = TypeAdapter(RepoUrl)

INSTALLATION_FILE = "INSTALLATION"
"""Inside an installation's own layer (#462): it is local, held by no repository, even when a
checkout happens to enclose the folder."""

RELEASE_FILE = "release.yml"
"""Beside a fetched release's layer: what it is. A fetched folder has no git metadata."""


def _git(layer: Path, *args: str) -> str | None:
    """Git's answer, or `None`: also when git is not installed, as in the release image (the
    forge needs a source install), where a layer records nothing rather than stopping a build."""
    try:
        done = subprocess.run(["git", "-C", str(layer), *args], capture_output=True, text=True)
    except OSError:
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def _without_credentials(url: str) -> str:
    """`https://bot:token@host/x` as `https://host/x`; an ssh user without a password stays."""
    scheme, found, rest = url.partition("://")
    if not found:
        return url
    host, slash, path = rest.partition("/")
    user, at, bare = host.rpartition("@")
    if at and (scheme != "ssh" or ":" in user):
        host = bare if scheme != "ssh" else f"{user.partition(':')[0]}@{bare}"
    return f"{scheme}://{host}{slash}{path}"


def _source(layer: Path) -> str | None:
    url = _git(layer, "remote", "get-url", "origin")
    if not url:
        return None
    try:
        return _URL.validate_python(_without_credentials(url))
    except ValidationError:
        return None  # a local path or `file://`: somebody's machine, not a source


_UNPLACED = object()
"""`locate` was not told where the layer sits: it works it out."""


def place(layer: Path) -> str | None:
    """Where a layer sits in its git checkout: its folder there (`""` at the top), or `None` when
    no checkout holds it. A fact about the path, so a caller may work it out once (#590)."""
    if _git(layer, "rev-parse", "--show-toplevel") is None:
        return None
    return (_git(layer, "rev-parse", "--show-prefix") or "").rstrip("/")


def locate(layer: Path, *, placed: object = _UNPLACED) -> Locator:
    """The layer's remote, commit, folder in the repository, and whether it has uncommitted
    edits under it. A fetched release says so itself.

    `placed` is `place(layer)` when the caller already has it; left out, it is worked out here.
    The remote, the commit and the edits are always read now: each can change with no file of
    the layer changing."""
    marker = layer.parent / RELEASE_FILE
    if marker.is_file():
        said = yaml_strict.load(marker)
        return Locator(source=said["repository"], commit=said["commit"], dirty=False,
                       release=said["tag"])
    if (layer / INSTALLATION_FILE).is_file():
        return Locator()
    folder = place(layer) if placed is _UNPLACED else placed
    if folder is None:
        return Locator()
    return Locator(source=_source(layer), commit=_git(layer, "rev-parse", "HEAD"),
                   dirty=bool(_git(layer, "status", "--porcelain", "--", ".")),
                   path=folder or None)


def locators(layers: Sequence[Path],
             places: Mapping[Path, str | None] | None = None) -> dict[LayerName, Locator]:
    return {layer_name(layer): locate(layer, placed=(places or {}).get(layer, _UNPLACED))
            for layer in layers}


def findings(layers: Sequence[LockedLayer]) -> list[str]:
    """What a built file cannot do on its own, one coded sentence each (MD0231, MD0232): said by
    the CLI on `build` and `upgrade`, and by keep and preview in the app (review #3)."""
    said = []
    for layer in layers:
        if layer.source is None:
            said.append(coded("MD0231", f"layer {layer.name} has no network source in git; "
                              "this pipeline cannot be rebuilt from its file alone"))
        if layer.dirty:
            held = (f"commit {layer.commit[:12]} does not hold what was built" if layer.commit
                    else "it has no commit yet")
            said.append(coded("MD0232", f"layer {layer.name} has uncommitted edits; {held}"))
    return said
