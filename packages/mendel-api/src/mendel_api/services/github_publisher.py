"""`comeni-registry` on GitHub: a working clone and the REST API (forge MVP 5, spec §2).

**Only `forge_publish` holds one**, and a guard says so. The token is read from the environment by
an askpass script git runs, so it is never in a command line, a remote URL or `.git/config`, and
the API client carries it only as a header.
"""

import os
import stat
import subprocess
from pathlib import Path

import httpx
from mendel_forge.publishing import (
    GITHUB_API,
    Change,
    PublishUnavailable,
    PullRequest,
    PullRequestState,
    RegistryPublisher,
    checks_of,
)
from mendel_forge.releases import Release
from pydantic import BaseModel

from mendel_api.settings import settings

CLONE = "registry-publish"
GIT_TIMEOUT = 300
TOKEN_VARIABLE = "COMENI_FORGE_PUSH_TOKEN"
ASKPASS = f'#!/bin/sh\nprintf %s "${TOKEN_VARIABLE}"\n'
AUTHOR = ["-c", "user.name=Comeni forge", "-c", "user.email=forge@comeni.invalid"]


class GitHubPublisher:
    def __init__(self, repo: str, token: str, cache: Path, *, remote: str | None = None,
                 client: httpx.Client | None = None) -> None:
        self.repo, self._token, self.cache = repo, token, cache
        self.remote = remote or f"https://x-access-token@github.com/{repo}.git"
        self._client = client or httpx.Client(timeout=60.0)
        self._client.base_url = GITHUB_API
        self._client.headers.update({"Authorization": f"Bearer {token}",
                                     "Accept": "application/vnd.github+json"})

    @property
    def _clone(self) -> Path:
        return self.cache / CLONE

    def _git(self, *args: str, where: Path | None = None) -> str:
        askpass = self.cache / "askpass.sh"
        if not askpass.exists():
            askpass.write_text(ASKPASS)
            askpass.chmod(stat.S_IRWXU)
        env = {**os.environ, "GIT_ASKPASS": str(askpass), "GIT_TERMINAL_PROMPT": "0",
               TOKEN_VARIABLE: self._token}
        try:
            done = subprocess.run(["git", *args], cwd=where, env=env, check=True, text=True,
                                  capture_output=True, timeout=GIT_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise PublishUnavailable(f"`git {args[0]}` timed out") from None
        except (OSError, subprocess.CalledProcessError) as error:
            said = (getattr(error, "stderr", "") or str(error)).strip()
            raise PublishUnavailable(f"`git {args[0]}` failed: {self._safe(said)}") from None
        return done.stdout.strip()

    def _safe(self, text: str) -> str:
        return text.replace(self._token, "***") if self._token else text

    def checkout(self) -> Path:
        self.cache.mkdir(parents=True, exist_ok=True)
        if not (self._clone / ".git").is_dir():
            self._git("clone", "--quiet", self.remote, str(self._clone))
        self._git("fetch", "--quiet", "--prune", "origin", where=self._clone)
        self._git("checkout", "--quiet", "--detach", "origin/main", where=self._clone)
        self._git("clean", "-fdq", where=self._clone)
        self._git("reset", "--quiet", "--hard", "origin/main", where=self._clone)
        return self._clone

    def open_pull_request(self, change: Change) -> PullRequest:
        self._git("checkout", "--quiet", "-B", change.branch, where=self._clone)
        self._git("add", "--all", where=self._clone)
        self._git(*AUTHOR, "commit", "--quiet", "-m",
                  f"{change.title}\n\nForged by {change.author}", where=self._clone)
        self._git("push", "--quiet", "--force", "origin", f"HEAD:{change.branch}",
                  where=self._clone)
        opened = self._call("POST", f"/repos/{self.repo}/pulls", json={
            "title": change.title, "body": change.body, "head": change.branch, "base": "main"})
        return PullRequest(number=opened["number"], url=opened["html_url"], branch=change.branch)

    def _call(self, method: str, path: str, **kw) -> dict:
        try:
            answer = self._client.request(method, path, **kw)
        except httpx.HTTPError as error:
            raise PublishUnavailable(f"GitHub could not be reached: {type(error).__name__}") \
                from None
        if answer.status_code >= 400:
            raise PublishUnavailable(self._safe(
                f"GitHub refused {method} {path}: {answer.status_code} {answer.text[:300]}"))
        return answer.json()

    def state(self, number: int) -> PullRequestState:
        pull = self._call("GET", f"/repos/{self.repo}/pulls/{number}")
        head = pull["head"]["sha"]
        state = "merged" if pull.get("merged") else pull["state"]
        runs = self._call("GET", f"/repos/{self.repo}/commits/{head}/check-runs",
                          params={"per_page": 100})["check_runs"]
        checks, says = checks_of(runs)
        return PullRequestState(state=state, head=head, checks=checks, says=says)

    def merge(self, number: int, head: str) -> None:
        self._call("PUT", f"/repos/{self.repo}/pulls/{number}/merge",
                   json={"sha": head, "merge_method": "merge"})

    def close(self, number: int) -> None:
        self._call("PATCH", f"/repos/{self.repo}/pulls/{number}", json={"state": "closed"})

    def cut_release(self, version: str, notes: str, commit: str) -> Release:
        done = self._call("POST", f"/repos/{self.repo}/releases", json={
            "tag_name": version, "target_commitish": commit, "name": version, "body": notes})
        return Release(tag=done["tag_name"], notes=done.get("body") or "")


def repository() -> str:
    """Where forged tools are proposed and releases published: Settings › Publishing, the
    environment (`MENDEL_REGISTRY_REPO`) winning."""
    from comeni_core.settings import catalogue

    from mendel_api.services.installation import installation

    return str(installation().get(catalogue.PUBLISHING_REPOSITORY))


def _token() -> str:
    """**The only reader of the forge's token.** The worker's environment wins
    (`COMENI_FORGE_GITHUB_TOKEN`); otherwise the one kept encrypted in Settings."""
    from comeni_core.settings import catalogue

    from mendel_api.services.installation import installation

    got = installation().get(catalogue.PUBLISHING_TOKEN)
    return got.get_secret_value().strip() if got is not None else ""


def token_digest() -> str:
    """A digest of the token, to tell one token from another without holding it."""
    import hashlib

    return hashlib.sha256(_token().encode()).hexdigest()


def token_set() -> bool:
    """Whether a token is there to publish with: kept in Settings, or in the worker's
    environment (which the API knows by Compose's word, `COMENI_FORGE_GITHUB_TOKEN_SET`)."""
    from comeni_core.settings import catalogue

    from mendel_api.services.installation import installation

    if os.environ.get("COMENI_FORGE_GITHUB_TOKEN_SET", "").strip() == "set":
        return True
    return installation().resolved(catalogue.PUBLISHING_TOKEN).value is not None


def publisher() -> RegistryPublisher | None:
    """The installation's publisher, or `None` with no token: publishing says so."""
    token = _token()
    if not token:
        return None
    return GitHubPublisher(repository(), token, settings.forge_cache)


class Check(BaseModel):
    """What GitHub said of the token and the repository, in a sentence."""

    says: str
    can_write: bool | None
    """`None` when GitHub could not be asked; `False` for any refusal."""
    reachable: bool | None = None
    """Whether the repository was found."""


def check(*, transport: httpx.BaseTransport | None = None) -> Check:
    """Ask GitHub whether the token can write to the repository: one request."""
    repo, token = repository(), _token()
    headers = {"Accept": "application/vnd.github+json",
               **({"Authorization": f"Bearer {token}"} if token else {})}
    try:
        with httpx.Client(base_url="https://api.github.com", timeout=5.0, transport=transport,
                          headers=headers) as client:
            answer = client.get(f"/repos/{repo}")
    except httpx.HTTPError:
        return Check(says="GitHub could not be reached.", can_write=None)
    if answer.status_code in (401, 403):
        return Check(says="GitHub does not accept this token.", can_write=False)
    if answer.status_code == 404:
        return Check(says=f"{repo} was not found.", can_write=False, reachable=False)
    if answer.status_code != 200:
        return Check(says=f"GitHub answered {answer.status_code}.", can_write=None)
    push = bool(answer.json().get("permissions", {}).get("push"))
    if not token:
        return Check(says=f"{repo} can be reached. No token is set yet.", can_write=False,
                     reachable=True)
    if push:
        return Check(says=f"GitHub accepts this token and it can write to {repo}.",
                     can_write=True, reachable=True)
    return Check(says=f"GitHub accepts this token, but it cannot write to {repo}.",
                 can_write=False, reachable=True)
