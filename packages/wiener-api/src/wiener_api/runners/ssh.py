"""A cluster or server reached over SSH, as a `Runner` (#618).

**Nextflow's head runs there**, because Nextflow has no SSH executor: from the remote host it
submits each step to the cluster's scheduler (Slurm, PBS Pro, LSF, SGE), or runs it there
(`local`). So this runner differs from the batch runners in three ways, each a hook of `Runner`:
the run's folder is mirrored to `<remote_root>/runs/<run>/`; the process Wiener spawns is an SSH
session (`ssh_session`) rather than Nextflow; and the head's events come back through a reverse
tunnel to the ingest app alone (safety audit D2).

**Read in place, copy only what the cluster cannot see** (operator, 2026-12-07): sequencing data
is large. A file under the shared folder (`shared_here`, visible on the cluster as
`shared_there`) is referenced at its remote path and never copied. Any other file is `rsync`ed to
the run's `inputs/` folder, to the place planned for it. A file that must have another name is a
symlink in the run's folder to its remote path, which `rsync -a` carries as a link.

The private key reaches the session through its environment and goes into a per-run
`ssh-agent`, never a file; the host key is pinned (audit D3). Every value written into a config
or a command line is validated by pattern first.
"""

import json
import os
import sys
from pathlib import Path, PurePosixPath
from typing import ClassVar, Literal
from urllib.parse import urlsplit

from comeni_core.runtime import Runtime
from comeni_core.settings import catalogue
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from wiener_api.models import Run
from wiener_api.runners.base import Problem, Runner, Staged
from wiener_api.runners.destination import OnCluster
from wiener_api.runners.home import Homecoming

SESSION, INPUTS, KNOWN_HOSTS = "ssh-session.json", OnCluster.LIST, "known_hosts"
KEY_ENV = "COMENI_SSH_KEY"
SUBMIT = {"slurm": "sbatch", "pbspro": "qsub", "lsf": "bsub", "sge": "qsub", "local": None}
"""Each scheduler, Nextflow's own executor name, and the command that submits to it."""
SCHEDULER_LABEL: dict[str, str] = {
    o.value: o.label
    for o in next(f for f in catalogue.RUNNERS.fields if f.key == "runner.scheduler").options}
"""Each scheduler's name, as the settings form offers it: one wording (audit 4, X15)."""

_PATH = r"^/[A-Za-z0-9._/-]*$"


class SshConfig(BaseModel):
    """One SSH runner, as Settings stores it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["ssh"] = "ssh"
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")
    label: str = Field(default="Cluster", min_length=1, max_length=80)
    at_once: int | None = Field(default=None, ge=1, le=100)
    """How many of this place's runs launch or run at once; `None` for no limit."""
    host: str = Field(pattern=r"^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")
    port: int = Field(default=22, ge=1, le=65535)
    user: str = Field(pattern=r"^[a-z_][a-z0-9_.-]{0,31}$")
    runtime: Runtime | None = None
    """What runs each step's container there; the installation's when unset (audit 5)."""

    @field_validator("runtime", mode="before")
    @classmethod
    def _unset(cls, value: object) -> object:
        """The form's *Same as this machine* is an empty choice."""
        return None if value == "" else value

    host_key: str = Field(pattern=r"^\S+ (ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)) "
                                   r"[A-Za-z0-9+/=]{40,}$")
    """One `known_hosts` line: no host is trusted on first use."""
    private_key: SecretStr
    remote_root: str = Field(pattern=_PATH)
    scheduler: Literal["slurm", "pbspro", "lsf", "sge", "local"] = "slurm"
    queue: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.@-]{1,64}$")
    shared_here: str | None = Field(default=None, pattern=_PATH)
    """A folder on this machine the cluster also sees, e.g. `/mnt/lab`."""
    shared_there: str | None = Field(default=None, pattern=_PATH)
    """The same folder as the cluster sees it, e.g. `/shared/lab`."""

    @field_validator("private_key")
    @classmethod
    def _a_private_key(cls, value: SecretStr) -> SecretStr:
        text = value.get_secret_value().strip()
        if not (text.startswith("-----BEGIN") and "PRIVATE KEY-----" in text):
            raise ValueError("this is not a private key in OpenSSH or PEM form")
        return SecretStr(text + "\n")

    @model_validator(mode="after")
    def _a_shared_folder_is_a_pair(self) -> "SshConfig":
        if (self.shared_here is None) != (self.shared_there is None):
            raise ValueError("a shared folder needs both its path here and its path on the "
                             "cluster")
        return self


def _quote(value: str) -> str:
    return "'" + value.replace("'", "'\\''") + "'"


class SshRunner(Runner):
    kind: ClassVar[str] = "ssh"
    kind_label: ClassVar[str] = "Cluster over SSH"
    says: ClassVar[str] = "Run on a university or lab cluster you can log into."

    def __init__(self, config: SshConfig):
        super().__init__(config.name, config.label)
        self.config = config

    # ---- where things are ---------------------------------------------------------------------

    def remote_dir(self, run: Run) -> str:
        return str(PurePosixPath(self.config.remote_root) / "runs" / run.id)

    def tunnel_port(self, run: Run) -> int:
        """The tunnel's port on the remote host: from the run's id, so every hook agrees, in a
        range no well-known service uses. A taken port fails the run loudly
        (`ExitOnForwardFailure`), never posts elsewhere."""
        return 40000 + int(run.id[:8], 16) % 20000

    @property
    def profile(self) -> str | None:
        return None

    @property
    def runtime(self) -> Runtime:
        return self.config.runtime or super().runtime

    def work_uri(self, run: Run, workdir: Path) -> str:
        return f"{self.remote_dir(run)}/work"

    def site_config(self, run: Run) -> str:
        lines = ["// On the cluster: Nextflow runs there and submits each step.",
                 f"process.executor = '{self.config.scheduler}'"]
        if self.config.queue:
            lines.append(f"process.queue = '{self.config.queue}'")
        return "\n".join(lines) + "\n"

    def ingest_url(self, run: Run, base: str) -> str:
        return f"http://127.0.0.1:{self.tunnel_port(run)}"

    def environment(self) -> dict[str, str]:
        return {KEY_ENV: self.config.private_key.get_secret_value()}

    # ---- the inputs: read in place, copy the rest ---------------------------------------------

    def shared(self, path: str) -> str | None:
        """Where the cluster sees this file, when it is in the shared folder."""
        return self._shared(os.path.realpath(path)) or self._shared(path)

    def _shared(self, path: str) -> str | None:
        here, there = self.config.shared_here, self.config.shared_there
        if here and there and (path == here or path.startswith(here.rstrip("/") + "/")):
            return there.rstrip("/") + path[len(here.rstrip("/")):]
        return None

    def summary(self) -> str:
        where = f"{self.config.user}@{self.config.host}"
        return f"{where} · {SCHEDULER_LABEL[self.config.scheduler]}"

    def destination_uri(self) -> str:
        return f"{self.config.host}:{self.config.remote_root}"

    def detail(self) -> str:
        return SCHEDULER_LABEL[self.config.scheduler]

    def how_it_runs(self) -> str:
        return (f"Nextflow runs on {self.config.user}@{self.config.host} and submits each step "
                f"({SCHEDULER_LABEL[self.config.scheduler]}).")

    def reads_pattern(self, source) -> str | None:
        """Cloud files reach the cluster as signed links (#652); a pattern cannot be one, and no
        key is sent to a cluster."""
        return ("this saved pipeline reads samples by a pattern, which needs keys on the "
                f"cluster; rebuild it so {self.label} reads them through links")

    def reads_in_place(self, path: str) -> bool:
        return self.shared(path) is not None

    def destination(self, run: Run, workdir: Path, sources=None) -> OnCluster:
        return OnCluster(self, run, workdir, sources, self.remote_dir(run))

    def stage(self, run: Run, params: dict[str, object], workdir: Path, sources=None,
              known=()) -> Staged:
        """As every runner stages, then any path into the run's own folder (a samplesheet the
        template wrote) named as the cluster sees it."""
        staged = super().stage(run, params, workdir, sources, known)
        local, remote = str(workdir), self.remote_dir(run)
        return staged._replace(params={
            name: (remote + value[len(local):] if isinstance(value, str)
                   and value.startswith(local + "/") else value)
            for name, value in staged.params.items()})

    # ---- the session --------------------------------------------------------------------------

    def wrap(self, argv: list[str], run: Run, workdir: Path) -> list[str]:
        """Nextflow's command as the cluster runs it, in `ssh-session.json` with everything the
        session needs but the key; then the session, in Nextflow's place."""
        from wiener_api.settings import settings

        local, remote = str(workdir), self.remote_dir(run)
        there = [remote + a[len(local):] if a.startswith(local) else a for a in argv]
        ingest = urlsplit(settings.ingest_base_url)
        (workdir / KNOWN_HOSTS).write_text(self._known_hosts_line() + "\n")
        if not (workdir / INPUTS).exists():  # a run with no inputs delivers none
            (workdir / INPUTS).write_text("[]")
        Homecoming(state="away").write(workdir)
        (workdir / SESSION).write_text(json.dumps({
            "host": self.config.host, "port": self.config.port, "user": self.config.user,
            "remote_dir": remote, "tunnel_port": self.tunnel_port(run),
            "ingest_host": ingest.hostname or "127.0.0.1",
            "ingest_port": ingest.port or (443 if ingest.scheme == "https" else 80),
            "command": "cd " + _quote(remote) + " && exec " + " ".join(_quote(a) for a in there),
        }, indent=2, sort_keys=True))
        return [sys.executable, "-m", "wiener_api.runners.ssh_session", local]

    def _known_hosts_line(self) -> str:
        """The pinned key under the name `ssh` will look up: `[host]:port` off port 22."""
        _, kind, key = self.config.host_key.split(" ", 2)
        who = (self.config.host if self.config.port == 22
               else f"[{self.config.host}]:{self.config.port}")
        return f"{who} {kind} {key}"

    # ---- afterwards ---------------------------------------------------------------------------

    def _remote(self, command: str) -> tuple[int, str]:
        from wiener_api.runners import ssh_session

        return ssh_session.once(self.config.host, self.config.port, self.config.user,
                                self._known_hosts_line(),
                                self.config.private_key.get_secret_value(), command)

    def fetch_results(self, run: Run, workdir: Path) -> None:
        from wiener_api.runners import ssh_session

        self.wrap(["true"], run, workdir)  # the session's facts, as they are now
        ssh_session.fetch(workdir, self.config.private_key.get_secret_value())

    def clean(self, run: Run) -> None:
        from wiener_api.runners.store import StoreError

        code, said = self._remote("rm -rf " + _quote(self.remote_dir(run)))
        if code != 0:
            raise StoreError(f"{self.config.host} did not delete the run's folder: {said[:200]}")

    def check(self) -> list[Problem]:
        submit = SUBMIT[self.config.scheduler]
        root = _quote(self.config.remote_root)
        probe = (f"mkdir -p {root} && test -w {root} || echo 'remote_root is not writable'; "
                 "command -v nextflow >/dev/null || echo 'nextflow is not on the path'; "
                 "command -v rsync >/dev/null || echo 'rsync is not on the path'"
                 + (f"; command -v {submit} >/dev/null || echo '{submit} is not on the path'"
                    if submit else ""))
        code, said = self._remote(probe)
        if code == 255:
            return [Problem(f"could not connect to {self.config.user}@{self.config.host}: "
                            f"{said.strip()[:200]}")]
        return [Problem(line) for line in said.splitlines() if line.strip()]
