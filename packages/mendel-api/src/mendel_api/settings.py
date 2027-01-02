"""Env-driven config, in one place.

Every path the API reads is declared here rather than resolved at a call site, because a
second place that decides where the registry lives is a second answer to that question.
"""

import logging
import os
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from comeni_core.env_names import misspelled
from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

if TYPE_CHECKING:  # a settings module every route imports must not pull in a transport
    from comeni_ai import ModelAccess


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MENDEL_", extra="forbid")

    def model_post_init(self, _context) -> None:
        if "MENDEL_TRUSTED_LAYERS" in os.environ:
            logging.getLogger(__name__).warning(
                "MENDEL_TRUSTED_LAYERS is ignored: registry code runs only from the release in "
                "use, and only as its signature allows (MENDEL_REGISTRY_SIGNATURES, #661)")

    workspace_root: Path = Path("./workspace")
    registry_signatures: Literal["warn", "require"] = "require"
    """What registry code must show before it runs here (#661, `MENDEL_REGISTRY_SIGNATURES`):
    its release's Sigstore signature, made by the registry's own release workflow, and its files
    matching the signed manifest. **`require`** refuses anything else. **`warn`** runs it and
    says so: the escape for a developer's unsigned registry checkout, which production's Compose
    file never allows. Only the release in use (layer 0) ever brings code; `MENDEL_TRUSTED_LAYERS`,
    trust by position, is gone."""
    registry_root: Path = Path("./registry")
    """The layer. **One root** since Plan 5A — it used to be two, `registry_root` for the
    declarations and `source_root` for the module code they describe, on two release cadences
    in two repositories. `MD0104` exists to catch a contract drifting from its module and was
    comparing two things nothing kept in step."""
    registries_root: Path | None = None
    """Where fetched releases live (`MENDEL_REGISTRIES_ROOT`), one read-only folder each. Unset,
    the app runs `registry_root` as it always has: tests, the CLI, and an installation with no
    release yet. **Read the registry through `active_registry()`**, never `registry_root`."""
    own_layer: Path | None = None
    """This installation's own registry layer (`MENDEL_OWN_LAYER`), stacked above the release:
    where an approved learned rule is written (#462). Unset, `<workspace_root>/layer`. Stacked
    only once its `registry.yml` exists, so an installation that has learned nothing reads the
    release alone."""
    draft_root: Path = Path("./build/drafts")
    """Where `keep` writes a draft's `pipeline.yml`.

    **The API never receives this path** — invariant 15, and `routes/build.py` says so. A draft
    is addressed by an opaque id; this is where the server chooses to put the artifact it
    writes, which is a different fact from a client naming a file.
    """
    example_goal: Path = Path("./examples/rnaseq.yml")
    """The goal the builder opens on.

    **A setting rather than a constant, because a bare relative path resolves against the
    process's working directory** — which is the repository root under pytest and `/app` in a
    container. It shipped as a bare relative `Path("examples/…")`, passed every test, and answered
    500 the first time the stack came up. Checkpoint 1 is what found it.
    """
    data_roots: list[Path] = []
    """The folders Comeni may read a person's files from (`MENDEL_DATA_ROOTS`, a JSON list), each
    mounted read-only at the same absolute path in Mendel and in Wiener's worker (#511, #508).
    Files are read where they are, never copied. Empty: Data says no folder is configured."""
    reference_root: Path | None = None
    """Where standard references are downloaded, once per machine (`MENDEL_REFERENCE_ROOT`, #514).
    Writable by the worker that downloads; it is also one of the data roots, so a downloaded file
    is read and run like any other. `None` offers no download."""
    forge: bool = Field(default=False,
                        validation_alias=AliasChoices("COMENI_FORGE", "MENDEL_FORGE"))
    """**The forge is off unless switched on** (forge plan, slice 4): `COMENI_FORGE=on`, or
    `make dev FORGE=on`, read once at startup. Off, its proposal routes, its MCP tools and its
    background work are not registered, and the page hides the Forge. The catalogue stays, read
    from what was last synced, and its tables keep everything for when it is switched on."""
    forge_cache: Path = Path("./.run/forge")
    """Where the forge keeps its clone of each catalogue source between syncs, so a restart does
    not re-clone nf-core/modules. Only the worker that syncs reads it. `MENDEL_FORGE_CACHE`."""
    wiener_url: str = ""
    """Where forge tests run (`MENDEL_WIENER_URL`). Empty: tests show as unavailable and say why.
    The API reads it to say whether tests can run; only the worker calls Wiener."""
    wiener_token: SecretStr = SecretStr("")
    """Wiener's bearer token (`MENDEL_WIENER_TOKEN`), which permits running code. Never logged,
    shown, or sent to a model."""
    registry_repo: str = "comeni-project/comeni-registry"
    """Where forged tools are published (`MENDEL_REGISTRY_REPO`), so a first live run can use a
    test repository. Its token is `COMENI_FORGE_GITHUB_TOKEN`, a deploy secret on the worker."""
    database_url: str = "postgresql+psycopg://mendel:mendel@localhost:5432/mendel"
    redis_url: str = "redis://localhost:6379"

    ai_context_tokens: int = 32_000
    """What the configured model can hold. The dossier is budgeted against it, leaving room
    for the answer because a context window is shared between the prompt and the response."""

    family_step_from: int = 0
    """From how many declared types the first call picks a family before a type (#194).

    `0`, the default, means always: the type choice is two calls, the families and then each
    chosen family whole. A number above the vocabulary's size switches the family step off, and
    the want call is shown every type — which is how the benchmark (#198) compares one step with
    two without a code change. `MENDEL_FAMILY_STEP_FROM`."""

    ai_max_jobs: int = 1
    """How many provider calls the AI worker runs at once.

    **`COMENI_AI_MAX_CONCURRENT_JOBS` wins when it is set** — `access.py` declares that name as
    part of the shared configuration surface and says so on the constant: *read by the AI
    worker, not by this package. Declared here so a second consumer does not invent a second
    spelling.* `MENDEL_AI_MAX_JOBS` still works, and costs nothing to keep; an operator writing
    one `.env` for a lane writes `COMENI_AI_*` throughout.

    **One, and it is correct rather than conservative.** A local Ollama serves one request at a
    time, so a second concurrent call makes both slower rather than either faster; a hosted
    provider has a rate limit the worker cannot see. Raising it is an operator's decision about
    a limit they know, not a default worth tuning — and work waiting in a queue is visible,
    where work failing on a rate limit is a retry storm.
    """
    mcp_token: str = ""
    """The bearer token an MCP client presents (`MENDEL_MCP_TOKEN`, #463). Unset, MCP is off."""
    agent_max_steps: int = 24
    """The most model calls one builder-agent turn makes before it stops and says so (#463)."""
    agent_max_tokens: int = 200_000
    """The most tokens, in and out, one builder-agent turn spends before it stops (#463)."""
    ai_job_timeout_seconds: int = 900
    """The ceiling on one AI job, and the age at which a claimed adaptation is reclaimed.

    **One setting for both**, because two would have to be kept in a sensible relation by
    whoever edits them: a reclaim threshold below the job timeout sweeps rows that are still
    being worked on, and the symptom is a model call that completes into a row somebody else
    already failed.

    900s is the stub gate's cold-cache figure from `CLAUDE.md`, used here as the longest thing
    this system is known to legitimately wait for. A model fill was measured at 227s.

    **Distinct from `COMENI_AI_TIMEOUT_SECONDS`, which is one HTTP request to a provider.**
    This is the ceiling on a whole job — an analysis, an implementation and two repairs — and
    the age at which a claimed adaptation is reclaimed. Folding them would make a slow provider
    look like a dead worker.
    """

    @model_validator(mode="after")
    def _the_shared_name_wins(self) -> "Settings":
        """`COMENI_AI_MAX_CONCURRENT_JOBS` over `MENDEL_AI_MAX_JOBS` when both are set.

        An installation that sets both gets the shared name, which is the only direction that
        cannot silently un-migrate somebody.
        """
        shared = os.environ.get("COMENI_AI_MAX_CONCURRENT_JOBS", "").strip()
        if shared:
            try:
                object.__setattr__(self, "ai_max_jobs", int(shared))
            except ValueError:
                raise ValueError(f"COMENI_AI_MAX_CONCURRENT_JOBS must be a whole number, "
                                 f"not {shared!r}") from None
        return self

    @model_validator(mode="after")
    def _name_a_misspelling(self) -> "Settings":
        """A prefixed variable close to a setting and not one is named, not ignored (audit 5)."""
        for sentence in misspelled("MENDEL_", type(self).model_fields, os.environ,
                                   others=("MENDEL_TEST_DATABASE_URL",)):
            logging.getLogger(__name__).warning(sentence)
        return self


    @property
    def person_roots(self) -> list[Path]:
        """The data roots a person ticks folders in: all but the reference folder, whose files
        are chosen as standard references and are never anybody's samples (#514). The example's
        test data (onboarding, Run the example) sits inside the reference folder and is ticked
        like a person's own folder, so it is one while it exists."""
        roots = [root for root in self.data_roots if root != self.reference_root]
        example = self.reference_root / "comeni-example" if self.reference_root else None
        return [*roots, example] if example is not None and example.is_dir() else roots

    @model_validator(mode="after")
    def _the_forge_needs_git(self) -> "Settings":
        """The forge fetches modules and commits to registries with git, which the release image
        does not carry: switched on without it, the forge stays off and the log says why, rather
        than failing in the middle of an import."""
        if self.forge and shutil.which("git") is None:
            logging.getLogger(__name__).warning(
                "COMENI_FORGE is on, but git is not installed here, so the forge stays off. "
                "The forge needs a source install (or the image's `forge` target).")
            object.__setattr__(self, "forge", False)
        return self

    @model_validator(mode="after")
    def _references_are_a_data_root(self) -> "Settings":
        """The reference folder is read like any data root (#514): a downloaded genome is chosen,
        measured and run through the same path checks (`MI0221`) as a person's own file."""
        root = self.reference_root
        if root is not None and root not in self.data_roots:
            object.__setattr__(self, "data_roots", [*self.data_roots, root])
        return self


settings = Settings()

CURRENT = "current"
"""The file under `registries_root` naming the release in use."""


def active_registry() -> Path:
    """The registry this installation reads now: the current release, else the configured root.
    **Asked each time**, so a switch reaches every reader, and `registry.stack()`'s digest key
    moves with it."""
    if settings.registries_root is None:
        return settings.registry_root
    current = Path(settings.registries_root) / CURRENT
    if not current.is_file():
        return settings.registry_root
    return Path(settings.registries_root) / current.read_text().strip() / "layer"


def own_layer() -> Path:
    """Where this installation's own layer is, whether or not it exists yet."""
    return settings.own_layer if settings.own_layer is not None else (
        settings.workspace_root / "layer")


def registry_roots() -> list[Path]:
    """The layer stack the installation builds with: the release, then its own layer when it
    has one. **Every reader that builds or digests reads this**; the forge, which publishes to
    the shared registry, reads `active_registry()` alone."""
    own = own_layer()
    return [active_registry(), *([own] if (own / "registry.yml").is_file() else [])]


def model_access(agent: str | None = None, purpose: str | None = None) -> "ModelAccess | None":
    """How to reach the model for one call, or `None` when none is configured.

    **One spelling for the whole lane, and it is `comeni-ai`'s.** `mendel-api` declared
    `MENDEL_AI_MODEL` and `MENDEL_AI_BASE_URL` of its own while `comeni_ai.access` declared
    `COMENI_AI_MODEL`, `COMENI_AI_API_KEY` and `COMENI_AI_BASE_URL` as *the* shared surface —
    two answers to "which model", with an operator's `.env` obliged to know which consumer read
    which. That is the drift the package rename was for, arriving one layer up.

    **It is also what makes the hosted lane a configuration change rather than a code change**
    (invariant 13): a key belongs to a provider and a base URL to a local endpoint, and
    `from_env` is the one place both are read. A `MENDEL_AI_API_KEY` would have been a *third*
    home for a credential, on a settings object that is printed in a traceback.

    **`os.environ` at call time, not at import.** A worker holding one would ignore a changed
    environment on restart, which is the one moment an operator most expects it to be read —
    the argument `_client` already makes about not caching a module global.

    **Per purpose since 14.7.5.4.** `agent` and `purpose` name the call (`"builder"`, `"ask"`)
    and Settings → Models says which model answers it; with neither, the question is *is any
    model configured*. `services/models.py` holds the map and the fallback order, which ends at
    the environment exactly as this function read it before settings existed.
    """
    from mendel_api.services.installation import installation
    from mendel_api.services.models import access_for

    return access_for(installation(), os.environ, agent, purpose)
