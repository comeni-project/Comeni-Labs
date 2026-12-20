"""The SSH session a run on a cluster is (#618): what Wiener spawns in Nextflow's place.

`python -m wiener_api.runners.ssh_session <run folder>`, under the run's terminal, so Run →
Console shows each stage:

1. an `ssh-agent` for this run alone, holding the key read from `COMENI_SSH_KEY` (dropped from
   the environment at once); the key is never written to a file or a command line;
2. the run's folder mirrored to the cluster (`rsync -a`, links kept as links), and the inputs
   the cluster cannot see copied to its `inputs/`;
3. Nextflow run there over `ssh -tt`, with a reverse tunnel to the ingest app alone, failing
   rather than running without it (`ExitOnForwardFailure`);
4. the results copied home, and compared with what the run published there (`home`);
5. the agent stopped, however the session ends. A SIGTERM (Cancel) hangs up the remote head
   first.

Its exit code is Nextflow's, or 255 when the cluster could not be reached.
"""

import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

from wiener_api.runners.home import FILE, Homecoming, compared
from wiener_api.runners.ssh import INPUTS, KEY_ENV, KNOWN_HOSTS, SESSION

SKIPPED = [SESSION, INPUTS, KNOWN_HOSTS, FILE, "manifest.json", "console.log", "results/"]
"""Never sent: the session's own files, the run's record of its data, the terminal's copy, and the
results, which come home."""


def say(text: str) -> None:
    print(f"[comeni] {text}", flush=True)


class Agent:
    """One `ssh-agent`, for one session: started, given the key on stdin, and stopped."""

    def __init__(self, key: str):
        out = subprocess.run(["ssh-agent", "-s"], capture_output=True, text=True, check=True)
        self.env = dict(os.environ)
        for part in out.stdout.replace("\n", ";").split(";"):
            name, _, value = part.strip().partition("=")
            if name in ("SSH_AUTH_SOCK", "SSH_AGENT_PID"):
                self.env[name] = value
        self.env.pop(KEY_ENV, None)
        added = subprocess.run(["ssh-add", "-q", "-"], input=key, text=True, env=self.env,
                               capture_output=True)
        if added.returncode != 0:
            self.stop()
            raise RuntimeError("the key could not be loaded: " + added.stderr.strip()[:200])

    def stop(self) -> None:
        subprocess.run(["ssh-agent", "-k"], env=self.env, capture_output=True)


def ssh_options(port: int, known_hosts: Path) -> list[str]:
    """Every connection: the pinned host key only, no prompt, no agent forwarding."""
    return ["-p", str(port), "-o", "StrictHostKeyChecking=yes",
            "-o", f"UserKnownHostsFile={known_hosts}", "-o", "BatchMode=yes",
            "-o", "ForwardAgent=no", "-o", "ConnectTimeout=20"]


def once(host: str, port: int, user: str, known_hosts_line: str, key: str,
         command: str) -> tuple[int, str]:
    """One command on the host, with its own agent: for cleaning and checking. Exit code and
    what it printed."""
    with tempfile.TemporaryDirectory() as tmp:
        known = Path(tmp) / KNOWN_HOSTS
        known.write_text(known_hosts_line + "\n")
        try:
            agent = Agent(key)
        except (RuntimeError, OSError, subprocess.CalledProcessError) as failed:
            return 255, str(failed)
        try:
            done = subprocess.run(["ssh", *ssh_options(port, known), f"{user}@{host}", command],
                                  env=agent.env, capture_output=True, text=True, timeout=120)
            return done.returncode, done.stdout + done.stderr
        except subprocess.TimeoutExpired:
            return 255, "the host did not answer within two minutes"
        finally:
            agent.stop()


class Session:
    """The connection to one run's cluster, with its own agent."""

    def __init__(self, workdir: Path, key: str) -> None:
        self.workdir = workdir
        self.facts = json.loads((workdir / SESSION).read_text())
        self.remote = self.facts["remote_dir"]
        self.target = f"{self.facts['user']}@{self.facts['host']}"
        self.options = ssh_options(self.facts["port"], workdir / KNOWN_HOSTS)
        self._rsync = "ssh " + " ".join(shlex.quote(o) for o in self.options)
        self._running: list[subprocess.Popen] = []
        self.agent = Agent(key)

    def hang_up(self, signum=None, frame=None) -> None:
        """Cancel: the remote head gets a hang-up through `-tt`."""
        for child in self._running:
            child.terminate()

    def step(self, argv: list[str]) -> int:
        child = subprocess.Popen(argv, env=self.agent.env)
        self._running.append(child)
        code = child.wait()
        self._running.remove(child)
        return code

    def ssh(self, command: str, *more: str) -> int:
        return self.step(["ssh", *more, *self.options, self.target, command])

    def rsync(self, *args: str) -> int:
        # `-s`: a name with a space or a quote reaches the other side as it is.
        return self.step(["rsync", "-a", "-s", *args[:-2], "-e", self._rsync, *args[-2:]])

    def there(self, path: str) -> str:
        return f"{self.target}:{path}"

    def published(self) -> dict[str, int] | None:
        """Every file under the run's results there, with its size; `None` if it cannot be read."""
        found = subprocess.run(
            ["ssh", *self.options, self.target,
             f"cd {shlex.quote(self.remote)} && mkdir -p results && "
             "find -L results -type f -printf '%s %P\\0'"],
            env=self.agent.env, capture_output=True)
        if found.returncode != 0:
            return None
        lines = [line.partition(" ") for line in os.fsdecode(found.stdout).split("\0") if line]
        return {name: int(size) for size, _, name in lines}

    def bring_home(self) -> None:
        """The results copied here, tried twice, and compared with what was published. The run's
        outcome is Nextflow's own; this says only whether its results are here."""
        say("bringing the results home")
        results = self.workdir / "results"
        results.mkdir(exist_ok=True)
        for _ in range(2):
            # `-L`: what Nextflow published as a link is its file, not a name for nothing here.
            code = self.rsync("-L", self.there(f"{self.remote}/results/"), f"{results}/")
            if code == 0:
                break
        listed = self.published()
        if listed is None:
            found = Homecoming(state="incomplete", problem=(
                f"{self.facts['host']} could not be asked what the run published"))
        elif missing := compared(listed, results):
            found = Homecoming(state="incomplete", missing=missing, published=len(listed), problem=(
                f"{missing} of {len(listed)} files did not arrive from {self.facts['host']}"))
        elif code != 0:
            found = Homecoming(state="incomplete", published=len(listed), problem=(
                f"the copy from {self.facts['host']} stopped with an error (rsync {code})"))
        else:
            found = Homecoming(published=len(listed))
        found.write(self.workdir)
        if found.state != "home":
            say(f"the results are not all here: {found.problem}")


def fetch(workdir: Path, key: str) -> None:
    """Only the results, for a run whose first copy failed."""
    try:
        session = Session(workdir, key)
    except (RuntimeError, OSError, subprocess.CalledProcessError) as failed:
        Homecoming(state="incomplete", problem=str(failed)[:200]).write(workdir)
        return
    try:
        session.bring_home()
    finally:
        session.agent.stop()


def main(workdir: Path) -> int:
    copies = json.loads((workdir / INPUTS).read_text())
    try:
        session = Session(workdir, os.environ.pop(KEY_ENV, ""))
    except (RuntimeError, OSError, subprocess.CalledProcessError) as failed:
        say(f"could not start: {failed}")
        return 255
    signal.signal(signal.SIGTERM, session.hang_up)
    remote = session.remote
    try:
        say(f"preparing {remote} on {session.facts['host']}")
        if session.ssh(f"mkdir -p {shlex.quote(remote + '/inputs')}"):
            say("could not reach the cluster")
            return 255
        say("sending the run's folder")
        excluded = [arg for name in SKIPPED for arg in ("--exclude", name)]
        if session.rsync(*excluded, f"{workdir}/", session.there(f"{remote}/")):
            say("the run's folder could not be sent")
            return 255
        if copies:
            say(f"copying {len(copies)} input file(s) the cluster cannot see")
        for local, place in copies:
            # To the place planned for it, not to a folder: the tasks look for that name.
            if session.rsync("-L", "--mkpath", local, session.there(f"{remote}/inputs/{place}")):
                say(f"could not copy {Path(local).name}")
                return 255
        say("running Nextflow on the cluster")
        facts = session.facts
        tunnel = f"{facts['tunnel_port']}:{facts['ingest_host']}:{facts['ingest_port']}"
        code = session.ssh(facts["command"], "-tt", "-o", "ExitOnForwardFailure=yes", "-R", tunnel)
        session.bring_home()
        return code
    finally:
        session.agent.stop()


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
