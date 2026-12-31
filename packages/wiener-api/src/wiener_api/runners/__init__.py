"""Where runs execute (#618): the factory that turns Settings into `Runner`s.

**`KINDS` is the one place a runner kind is registered.** A new place to run (Azure Batch, SSH)
is a config class, a runner class and one line here; nothing else in Wiener changes.

`LocalRunner` is always there, as `local`. A configured runner that cannot be built (an unknown
kind, a missing or unreadable secret, a value its config refuses) is left out and reported,
never half-built.
"""

from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError

from wiener_api.runners.aws import AwsBatchConfig, AwsBatchRunner
from wiener_api.runners.azure import AzureBatchConfig, AzureBatchRunner
from wiener_api.runners.base import Problem, Runner
from wiener_api.runners.local import LocalRunner
from wiener_api.runners.ssh import SshConfig, SshRunner

LOCAL = "local"


_OWN = {"name", "label", "kind"}


@dataclass(frozen=True)
class Kind:
    """How one kind of runner is configured, and the class that runs it. `config` is `None` for
    this machine, which is always there and set up by nobody."""

    config: type[BaseModel] | None
    runner: type[Runner]

    @property
    def fields(self) -> tuple[str, ...]:
        """The settings a place of this kind takes, in its config's order, as the form shows
        them: read from the config, so a field added there reaches the form."""
        return tuple(f for f in (self.config.model_fields if self.config else ()) if f not in _OWN)


KINDS: dict[str, Kind] = {
    LocalRunner.kind: Kind(None, LocalRunner),
    "awsbatch": Kind(AwsBatchConfig, AwsBatchRunner),
    "azurebatch": Kind(AzureBatchConfig, AzureBatchRunner),
    "ssh": Kind(SshConfig, SshRunner),
}


def runner_class(kind: str) -> type[Runner] | None:
    """The class for a run's `executor` (its runner's kind), without building one: what the
    terminal asks before it opens a shell beside a run (audit D6)."""
    found = KINDS.get(kind)
    return found.runner if found else None


@dataclass(frozen=True)
class Configured:
    runners: dict[str, Runner]
    problems: dict[str, list[Problem]] = field(default_factory=dict)
    """Configured runners that could not be built, by name, and why."""


def _why(refused: ValidationError) -> str:
    first = refused.errors()[0]
    where = ".".join(str(part) for part in first["loc"]) or "the record"
    return f"{where}: {first['msg']}"


def configured(records: list[dict] | None, here_at_once: int | None = None) -> Configured:
    """Runners from `running.runners` records, as `Installation.get` returns them: secrets
    already opened as `SecretStr`, or `None` when they cannot be. `here_at_once` is this
    computer's limit of runs at once, from its own setting."""
    here = LocalRunner()
    here.at_once = here_at_once
    runners: dict[str, Runner] = {LOCAL: here}
    problems: dict[str, list[Problem]] = {}
    for record in records or []:
        if not record:
            continue
        name = str(record.get("name") or "?")
        kind = KINDS.get(str(record.get("kind")))
        if kind is None or kind.config is None:
            problems[name] = [Problem(f"{record.get('kind')!r} is not a kind of runner here")]
            continue
        given = {k: v for k, v in record.items()
                 if k in kind.config.model_fields and v not in (None, "")}
        try:
            config = kind.config.model_validate(given)
            runner = kind.runner(config)
        except ValidationError as refused:
            problems[name] = [Problem(_why(refused))]
            continue
        runner.at_once = getattr(config, "at_once", None)
        if runner.name == LOCAL or runner.name in runners:
            problems[name] = [Problem(f"the name {runner.name!r} is already taken")]
            continue
        runners[runner.name] = runner
    return Configured(runners, problems)


def of_installation() -> Configured:
    """This installation's runners, read now: a change on the menu reaches the next launch."""
    from comeni_core.settings import catalogue

    from wiener_api.services.installation import installation

    chosen = str(installation().get(catalogue.AT_ONCE_HERE))
    return configured(installation().get(catalogue.RUNNERS),
                      here_at_once=int(chosen) if chosen.isdigit() else None)


__all__ = ["KINDS", "LOCAL", "Configured", "Problem", "Runner", "configured", "of_installation",
           "runner_class"]
