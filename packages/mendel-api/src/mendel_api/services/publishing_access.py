"""**Where the forge publishes, and with what** (onboarding part 4): the registry repository,
the one reader of the forge's GitHub token, and GitHub's answer about the two. Kept apart from
the publisher itself, which only the publish service holds: Settings, the setup card and the
releases page ask here instead.
"""

import os

import httpx
from pydantic import BaseModel


def repository() -> str:
    """Where forged tools are proposed and releases published: Settings › Publishing, the
    environment (`MENDEL_REGISTRY_REPO`) winning."""
    from comeni_core.settings import catalogue

    from mendel_api.services.installation import installation

    return str(installation().get(catalogue.PUBLISHING_REPOSITORY))


def read_token() -> str:
    """**The only reader of the forge's token.** The worker's environment wins
    (`COMENI_FORGE_GITHUB_TOKEN`); otherwise the one kept encrypted in Settings."""
    from comeni_core.settings import catalogue

    from mendel_api.services.installation import installation

    got = installation().get(catalogue.PUBLISHING_TOKEN)
    return got.get_secret_value().strip() if got is not None else ""


def token_digest() -> str:
    """A digest of the token, to tell one token from another without holding it."""
    import hashlib

    return hashlib.sha256(read_token().encode()).hexdigest()


def token_set() -> bool:
    """Whether a token is there to publish with: kept in Settings, or in the worker's
    environment (which the API knows by Compose's word, `COMENI_FORGE_GITHUB_TOKEN_SET`)."""
    from comeni_core.settings import catalogue

    from mendel_api.services.installation import installation

    if os.environ.get("COMENI_FORGE_GITHUB_TOKEN_SET", "").strip() == "set":
        return True
    return installation().resolved(catalogue.PUBLISHING_TOKEN).value is not None


class Check(BaseModel):
    """What GitHub said of the token and the repository, in a sentence."""

    says: str
    can_write: bool | None
    """`None` when GitHub could not be asked; `False` for any refusal."""
    reachable: bool | None = None
    """Whether the repository was found."""


def check(*, transport: httpx.BaseTransport | None = None) -> Check:
    """Ask GitHub whether the token can write to the repository: one request."""
    repo, token = repository(), read_token()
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
