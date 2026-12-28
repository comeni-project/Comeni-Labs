"""Env-driven config. Prefix `WIENER_`, so nothing here can collide with `MENDEL_`."""

import logging
import os
from pathlib import Path

from comeni_core.env_names import misspelled
from comeni_core.runtime import Runtime
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WIENER_", extra="forbid")

    database_url: str = "postgresql+psycopg://wiener:wiener@localhost:5432/wiener"
    redis_url: str = "redis://localhost:6379/1"
    artifact_root: Path = Path("./var/wiener/artifacts")
    """Where an uploaded pipeline directory lands. **Server-chosen, never client-supplied** —
    the same restraint `mendel_api.services.gates._directory` takes, for the same reason."""
    work_root: Path = Path("./var/wiener/work")
    data_roots: list[Path] = []
    """The folders a run's inputs may come from (`WIENER_DATA_ROOTS`, a JSON list): Mendel's data
    roots, mounted read-only at the same path in the worker (#511, #508)."""
    ingest_base_url: str = "http://127.0.0.1:8099"
    """Where the head process posts its events. Loopback — spec §4."""
    api_token: str = ""
    """The one credential the public API accepts, as a bearer token.

    **§12.1's trust boundary is *who may submit*, because Wiener executes what it is handed** —
    running a pipeline is running code, and every design has that property. So this is a real
    check rather than a promise, and it is deliberately the smallest one that is real: one
    token, no user table, no session, no reset flow.

    **Empty means open**, which is right for a laptop and wrong for anything else — so the API
    says so at startup rather than leaving somebody to find out. OAuth is issue #83.

    **The ingest app never reads this.** Nextflow cannot be given a bearer header, and the
    per-run secret in its URL is its credential — §13.1.
    """
    lab_id: str = "local"
    """**Server-chosen, never client-supplied — A178.** §7.1 puts `lab_id` on every table from
    day one and §12.1 makes authentication a W1 requirement that phases 0–2 do not satisfy. A
    tenant column a request can set is not a boundary, so until there is an authenticated
    principal to derive it from, one deployment is one laboratory and this is where it is
    named. The route handlers never read a `lab_id` out of a body or a query string; the day
    authentication lands, this default is replaced by the principal and nothing else moves."""
    container_profile: Runtime = Runtime.DOCKER
    """Which container runtime this site has, named as one of the artifact's own profiles.

    **A run needs two profiles, not one.** The emitted config separates the executor
    (`local`, `k8s`, `awsbatch`) from the runtime (`docker`, `singularity`), and its `k8s`
    profile says so in a comment: `nextflow run . -profile k8s,docker -c site.config`. The
    launcher passed only the executor, so every process would have run without a container and
    every tool would have had to be on the host's PATH.

    Named rather than restated: the artifact already defines what `docker` means, including the
    `-u $(id -u):$(id -g)` that keeps work directories from being root-owned. Site facts say
    *which*, never *what* — `docs/design/execution-boundary.md` §6.
    """
    lost_after_ms: int = 30 * 60 * 1000
    """How long Nextflow may say nothing before a run is called lost — §17, and **blunt on
    purpose**: it must exceed the slowest single task, because a six-hour STAR align emits
    nothing while it runs and looks identical to a dead head process."""
    otlp_endpoint: str = ""
    """Where spans and metrics go. **Empty means no exporter is constructed at all** — not one
    that quietly drops, which would be a lens that lies about being off.

    Off by default is `CLAUDE.md`'s standing rule for telemetry and §8's for this one: spans
    reaching a hosted vendor are an undeclared egress path, and worse than the model one because
    telemetry is fire-and-forget. `ops/telemetry/README.md` is how to point it somewhere."""
    stream_maxlen: int = 10_000
    """§7.2, and a starting number rather than a measurement — §17 carries it."""
    stream_ttl_seconds: int = 3600
    """How long a run's live tail outlives the run (issue 274). Postgres is the record and a
    reader pages it before it subscribes, so a finished run's tail is only for a console that
    was watching as it ended."""

    @field_validator("container_profile", mode="before")
    @classmethod
    def _runtime_as_written(cls, value: object) -> object:
        """`Docker` or `docker ` in `.env` mean docker; anything else is still refused."""
        return value.strip().lower() if isinstance(value, str) else value

    @model_validator(mode="after")
    def _name_a_misspelling(self) -> "Settings":
        """A prefixed variable close to a setting and not one is named, not ignored (audit 5)."""
        for sentence in misspelled("WIENER_", type(self).model_fields, os.environ,
                                   others=("WIENER_TEST_DATABASE_URL",)):
            logging.getLogger(__name__).warning(sentence)
        return self


settings = Settings()
