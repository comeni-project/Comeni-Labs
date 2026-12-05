"""nf-core/modules as a catalogue source, read from a git clone.

**A blobless clone** (`--filter=blob:none`): every commit and tree, so one `git log` gives each
module's last change, but file contents only for the checked-out `modules/nf-core`. About 2,100
modules then cost one fetch, not one API call each (forge MVP design, answer 6).
"""

import logging
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from comeni_vendor.ops import PREFIX, REPOS

from mendel_forge.model import Problem, UpstreamModule
from mendel_forge.nfcore.parse import parse_module
from mendel_forge.source import Snapshot, SourceUnavailable, checkout
from mendel_forge.source import git as _git

log = logging.getLogger(__name__)

NAME = "nf-core"
CLONE = "nf-core-modules"
TEST_DATASETS = "https://github.com/nf-core/test-datasets"
TEST_DATA_BRANCH = "refs/heads/modules"


class NfCoreSource:
    name = NAME

    def __init__(self, url: str = REPOS[NAME], data_url: str | None = None) -> None:
        self.url = url
        self.data_url = data_url

    def sync(self, cache: Path) -> Snapshot:
        repo = cache / CLONE
        commit = checkout(self.url, repo, PREFIX[NAME])
        return Snapshot(source=NAME, commit=commit, root=repo,
                        test_data_commit=self._test_data_commit())

    def _test_data_commit(self) -> str | None:
        """The test data's newest commit. Never fails a sync: tests can wait, the catalogue not."""
        if self.data_url is None:
            return None
        try:
            said = _git(None, "ls-remote", self.data_url, TEST_DATA_BRANCH)
        except SourceUnavailable as error:
            log.warning("could not read the test data's commit: %s", error)
            return None
        return said.split()[0] if said else None

    def modules(self, snapshot: Snapshot) -> Iterator[UpstreamModule]:
        base = snapshot.root / PREFIX[NAME]
        paths = sorted(meta.parent.relative_to(base).as_posix() for meta in base.rglob("meta.yml"))
        changed = _last_changes(snapshot.root, set(paths))
        for path in paths:
            module = _read(base / path, path)
            yield module.model_copy(update={"upstream_changed": changed.get(path)})


def _read(folder: Path, path: str) -> UpstreamModule:
    """**The backstop**: a module the parser cannot read, for a reason it did not foresee, is
    kept with `MF0500` and logged as a parser bug, so one folder never fails a whole sync."""
    try:
        return parse_module(folder, path, source=NAME)
    except Exception as error:
        log.error("the nf-core parser failed on %s: %r", path, error)
        return UpstreamModule(source=NAME, path=path, name=path, problems=[
            Problem(code="MF0500", says=f"the module could not be read: {error!r}"),
        ])


def _last_changes(repo: Path, paths: set[str]) -> dict[str, datetime]:
    """Each module's newest commit date, from one pass over history (newest first).

    `--no-renames`: rename detection compares file contents, and in a blobless clone that means
    downloading blobs; a first sync spent 82 s of its 90 there (#450). Only which files a commit
    touched matters here, and the dates came out the same for every module without it."""
    history = _git(repo, "log", "--no-renames", "--format=%x00%cI", "--name-only", "--",
                   PREFIX[NAME])
    prefix = PREFIX[NAME] + "/"
    changed: dict[str, datetime] = {}
    for record in history.split("\0")[1:]:
        date, *files = record.strip().splitlines()
        when = datetime.fromisoformat(date)
        for file in files:
            module = _owner(file.removeprefix(prefix), paths)
            if module is not None:
                changed.setdefault(module, when)
    return changed


def _owner(file: str, paths: set[str]) -> str | None:
    """The deepest module folder holding `file` (`star/align/tests/x` → `star/align`)."""
    parts = file.split("/")
    owners = ["/".join(parts[:n]) for n in range(len(parts) - 1, 0, -1)]
    return next((owner for owner in owners if owner in paths), None)
