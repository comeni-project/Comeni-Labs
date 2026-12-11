"""nf-core/modules' history, read from the forge's blobless clone.

`git show` of a file the clone has not fetched downloads that blob from the remote on demand:
this is an adapter, and the network it may reach is nf-core's, as the sync's is. `--no-renames`
as in `_last_changes`: rename detection would download every blob it compares (#450).
"""

from datetime import datetime
from pathlib import Path

from comeni_vendor.ops import PREFIX

from mendel_forge.history import CommitNote, FileChange, ModuleDiff
from mendel_forge.nfcore.source import NAME, _owner
from mendel_forge.source import SourceUnavailable, git


class NfCoreHistory:
    available = True

    def __init__(self, repo: Path) -> None:
        self.repo = repo

    def _folder(self, module: str) -> str:
        return f"{PREFIX[NAME]}/{module}"

    def files_at(self, module: str, commit: str) -> dict[str, str]:
        folder = self._folder(module)
        listed = git(self.repo, "ls-tree", "-r", "--name-only", commit, "--", folder + "/")
        return {path.removeprefix(folder + "/"): git(self.repo, "show", f"{commit}:{path}")
                for path in sorted(listed.splitlines()) if path}

    def diff(self, module: str, from_commit: str, to_commit: str) -> ModuleDiff:
        folder = self._folder(module)
        names = git(self.repo, "diff", "--no-renames", "--name-only", from_commit, to_commit,
                    "--", folder + "/")
        files = tuple(
            FileChange(path=path.removeprefix(folder + "/"),
                       unified=git(self.repo, "diff", "--no-renames", from_commit, to_commit,
                                   "--", path))
            for path in sorted(names.splitlines()) if path)
        log = git(self.repo, "log", "--no-renames", "--format=%H%x00%cI%x00%s",
                  f"{from_commit}..{to_commit}", "--", folder + "/")
        commits = tuple(
            CommitNote(sha=sha, at=datetime.fromisoformat(at), subject=subject)
            for sha, at, subject in (line.split("\0", 2) for line in log.splitlines() if line))
        return ModuleDiff(module=module, from_commit=from_commit, to_commit=to_commit,
                          files=files, commits=commits)

    def heads(self, paths: set[str]) -> dict[str, tuple[str, datetime]]:
        """Each module's newest commit and its date, from one pass over history, newest first
        (as `_last_changes`, with the commit too): what the update policy compares."""
        log = git(self.repo, "log", "--no-renames", "--format=%x00%H %cI", "--name-only", "--",
                  PREFIX[NAME])
        prefix = PREFIX[NAME] + "/"
        found: dict[str, tuple[str, datetime]] = {}
        for record in log.split("\0")[1:]:
            head, *files = record.strip().splitlines()
            sha, date = head.split(" ", 1)
            for file in files:
                module = _owner(file.removeprefix(prefix), paths)
                if module is not None:
                    found.setdefault(module, (sha, datetime.fromisoformat(date)))
        return found

    def changed_since(self, module: str, held: str) -> tuple[str, datetime] | None:
        """The newest commit after `held` that touched the module, with its date; `None` when
        nothing touched it since, or when the clone does not know `held`. **The registry pins a
        repository commit**, often newer than the module's own last change (final review), so
        "changed" is "touched since the pin", never "its newest commit differs from the pin"."""
        try:
            line = git(self.repo, "log", "--no-renames", "-1", "--format=%H %cI",
                       f"{held}..HEAD", "--", self._folder(module) + "/")
        except SourceUnavailable:
            return None
        if not line:
            return None
        sha, date = line.split(" ", 1)
        return sha, datetime.fromisoformat(date)
