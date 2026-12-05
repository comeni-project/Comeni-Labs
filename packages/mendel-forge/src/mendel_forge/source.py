"""Where upstream modules come from: one interface, one implementation per source.

nf-core and pegi3s (#65) are two implementations of the same `Protocol`. **Nothing outside a
source knows its layout.**
"""

import os
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from mendel_forge.model import UpstreamModule


@dataclass(frozen=True)
class Snapshot:
    """One synced state of a source: the commit read, and where its files are on disk."""

    source: str
    commit: str
    root: Path
    test_data_commit: str | None = None
    """The `test-datasets` commit forge tests pin to, when the source has one and it was read."""


SHIPS_MODULE = frozenset({"nf-core"})
"""Sources whose tools come with a Nextflow module, which forging adapts. pegi3s ships container
images only: forging one of its tools needs a module generated first, which is not built, so the
forge refuses it (`MF0533`) rather than start an adaptation it cannot finish."""


class SourceUnavailable(Exception):
    """A sync could not reach or update its source. The message is the tool's own words."""


class CatalogueSource(Protocol):
    name: str

    def sync(self, cache: Path) -> Snapshot:
        """Bring the source's newest state into `cache` and say which state it is."""
        ...

    def modules(self, snapshot: Snapshot) -> Iterator[UpstreamModule]:
        """Every module in that state, read; one that cannot be read carries its problems."""
        ...


GIT_TIMEOUT = 900
"""Seconds any one git step may take. A stalled fetch otherwise holds the sync, and with it
*Sync now*, forever: the worker's job timeout cancels the coroutine, not this thread."""


def git(repo: Path | None, *args: str) -> str:
    command = ["git", *(["-C", str(repo)] if repo else []), *args]
    # Never prompt: a worker has nobody to type a password.
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        done = subprocess.run(command, check=True, capture_output=True, text=True, env=env,
                              timeout=GIT_TIMEOUT)
    except subprocess.TimeoutExpired as error:
        raise SourceUnavailable(f"`git {args[0]}` timed out after {GIT_TIMEOUT}s") from error
    except (OSError, subprocess.CalledProcessError) as error:
        said = getattr(error, "stderr", None) or str(error)
        raise SourceUnavailable(f"`git {args[0]}` failed: {said.strip()}") from error
    return done.stdout.strip()


def checkout(url: str, repo: Path, sparse: str) -> str:
    """Clone `url` into `repo` blobless, or bring an existing clone up to date, and check out
    only `sparse` at the remote's head. Returns the commit."""
    if not (repo / ".git").is_dir():
        repo.parent.mkdir(parents=True, exist_ok=True)
        git(None, "clone", "--quiet", "--filter=blob:none", "--no-checkout", url, str(repo))
    else:
        # Left by a git that was killed mid-sync. Safe to remove: one sync runs at a time
        # (the API claims the source before syncing).
        (repo / ".git" / "index.lock").unlink(missing_ok=True)
        git(repo, "remote", "set-url", "origin", url)
        git(repo, "fetch", "--quiet", "origin")
        git(repo, "remote", "set-head", "origin", "--auto")
    # Every time, not only after cloning: a first sync that stopped between the two steps
    # would otherwise leave a clone that checks out the whole repository.
    git(repo, "sparse-checkout", "set", sparse)
    git(repo, "checkout", "--quiet", "--detach", "origin/HEAD")
    return git(repo, "rev-parse", "HEAD")
