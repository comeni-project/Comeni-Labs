"""The SSH session a run on a cluster is (#618): what Wiener spawns in Nextflow's place.

`python -m wiener_api.runners.ssh_session <run folder>`, under the run's terminal, so Run →
Console shows each stage:

1. an `ssh-agent` for this run alone, holding the key read from `COMENI_SSH_KEY` (dropped from
   the environment at once); the key is never written to a file or a command line;
2. the run's folder mirrored to the cluster (`rsync -a`, links kept as links), and the inputs
   the cluster cannot see copied to its `inputs/`;
3. Nextflow run there over `ssh -tt`, with a reverse tunnel to the ingest app alone, failing
   rather than running without it (`ExitOnForwardFailure`);
4. the results copied home;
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

from wiener_api.runners.ssh import INPUTS, KEY_ENV, KNOWN_HOSTS, SESSION

SKIPPED = [SESSION, INPUTS, KNOWN_HOSTS, "console.log", "results/"]
"""Never sent: the session's own files, the terminal's copy, and the results, which come home."""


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


def main(workdir: Path) -> int:
    session = json.loads((workdir / SESSION).read_text())
    copies = json.loads((workdir / INPUTS).read_text())
    key = os.environ.pop(KEY_ENV, "")
    target = f"{session['user']}@{session['host']}"
    remote = session["remote_dir"]
    options = ssh_options(session["port"], workdir / KNOWN_HOSTS)
    rsync_ssh = "ssh " + " ".join(shlex.quote(o) for o in options)
    running: list[subprocess.Popen] = []

    def hang_up(signum, frame):  # Cancel: the remote head gets a hang-up through -tt
        for child in running:
            child.terminate()

    signal.signal(signal.SIGTERM, hang_up)
    try:
        agent = Agent(key)
    except (RuntimeError, OSError, subprocess.CalledProcessError) as failed:
        say(f"could not start: {failed}")
        return 255

    def step(argv: list[str]) -> int:
        child = subprocess.Popen(argv, env=agent.env)
        running.append(child)
        code = child.wait()
        running.remove(child)
        return code

    try:
        say(f"preparing {remote} on {session['host']}")
        if step(["ssh", *options, target, f"mkdir -p {shlex.quote(remote + '/inputs')}"]):
            say("could not reach the cluster")
            return 255
        say("sending the run's folder")
        excluded = [arg for name in SKIPPED for arg in ("--exclude", name)]
        if step(["rsync", "-a", *excluded, "-e", rsync_ssh, f"{workdir}/", f"{target}:{remote}/"]):
            say("the run's folder could not be sent")
            return 255
        if copies:
            say(f"copying {len(copies)} input file(s) the cluster cannot see")
        for local, key_name in copies:
            destination = f"{remote}/inputs/{key_name}"
            parent = destination.rsplit("/", 1)[0]
            if step(["rsync", "-a", "--mkpath", "-e", rsync_ssh, local,
                     f"{target}:{shlex.quote(parent)}/"]):
                say(f"could not copy {Path(local).name}")
                return 255
        say("running Nextflow on the cluster")
        tunnel = f"{session['tunnel_port']}:{session['ingest_host']}:{session['ingest_port']}"
        code = step(["ssh", "-tt", *options, "-o", "ExitOnForwardFailure=yes", "-R", tunnel,
                     target, session["command"]])
        say("bringing the results home")
        (workdir / "results").mkdir(exist_ok=True)
        step(["rsync", "-a", "-e", rsync_ssh, f"{target}:{remote}/results/", f"{workdir}/results/"])
        return code
    finally:
        agent.stop()


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
