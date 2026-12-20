"""Every place a run can be sent, each read back as its tasks would (audit 2, 2026-12-20).

No cloud and no cluster: the batch runners upload to a store in memory, and the cluster is a folder
of this machine reached by a stand-in `ssh` that runs what it is asked **in a real shell, with the
real rsync**, so names, quoting and links meet the programs a cluster has.
"""

import os
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RUN_ID = "ab12cd34ab12cd34ab12cd34ab12cd34"

PROGRAMS = {
    "ssh": """#!{python}
import os, sys
args, value = sys.argv[1:], {{"-p", "-o", "-R", "-i", "-l"}}
while args and args[0].startswith("-"):
    args = args[2 if args[0] in value else 1:]
if os.path.exists(os.environ["CLUSTER_DOWN"]):
    sys.exit(255)
os.execvp("sh", ["sh", "-c", " ".join(args[1:])])
""",
    "ssh-agent": """#!/bin/sh
echo 'SSH_AUTH_SOCK=/tmp/none; export SSH_AUTH_SOCK; SSH_AGENT_PID=1; export SSH_AGENT_PID;'
""",
    "ssh-add": "#!/bin/sh\ncat > /dev/null\n",
}

KEY = "-----BEGIN OPENSSH PRIVATE KEY-----\nnot-a-key\n-----END OPENSSH PRIVATE KEY-----"
HOST_KEY = "login.example.org ssh-ed25519 " + "A" * 68


class Place:
    """One destination: its runner, and how a task there opens an address."""

    name = ""
    kind = ""

    def __init__(self, tmp_path: Path):
        self.workdir = tmp_path / "work"
        self.workdir.mkdir()
        self.run = SimpleNamespace(id=RUN_ID, ingest_secret="s", runner="r")
        self.runner = self.made(tmp_path)

    def made(self, tmp_path: Path):
        raise NotImplementedError

    def send(self, params: dict, known=()) -> dict:
        """The parameters as the tasks read them, every file delivered."""
        return self.runner.stage(self.run, params, self.workdir, None, known).params

    def read(self, address: str) -> bytes:
        return Path(address).read_bytes()

    def matching(self, folder: str) -> list[str]:
        """Every file a pattern over `folder` reads, by address."""
        return sorted(str(p) for p in Path(folder).iterdir())


class Here(Place):
    name = "this machine"
    kind = "local"

    def made(self, tmp_path):
        from wiener_api.runners.local import LocalRunner

        return LocalRunner()


class _Cloud(Place):
    base = ""

    def made(self, tmp_path):
        from wiener_api.runners.store import MemoryStore

        self.store = MemoryStore(self.base)
        return self.built()

    def read(self, address: str) -> bytes:
        if address.startswith("/"):
            return super().read(address)  # the samplesheet, which the head reads here
        return self.store.objects[address.removeprefix(self.base + "/")]

    def matching(self, folder: str) -> list[str]:
        under = folder.removeprefix(self.base + "/") + "/"
        return sorted(f"{self.base}/{key}" for key in self.store.objects if key.startswith(under))


class OnAws(_Cloud):
    name = "AWS Batch"
    kind = "awsbatch"
    base = "s3://lab/comeni"

    def built(self):
        from wiener_api.runners.aws import AwsBatchConfig, AwsBatchRunner

        return AwsBatchRunner(AwsBatchConfig(
            name="aws", region="eu-west-1", queue="q", bucket="lab-bucket",
            access_key_id="AKIAIOSFODNN7EXAMPLE", secret_access_key="x"), store=self.store,
            batch_client=object())


class OnAzure(_Cloud):
    name = "Azure Batch"
    kind = "azurebatch"
    base = "az://lab/comeni"

    def built(self):
        from wiener_api.runners.azure import AzureBatchConfig, AzureBatchRunner

        return AzureBatchRunner(AzureBatchConfig(
            name="azure", location="westeurope", batch_account="labbatch",
            batch_account_key="x", storage_account="labstore", storage_account_key="x",
            container="lab"), store=self.store, batch_client=object())


class OverSsh(Place):
    name = "a cluster, every file copied"
    kind = "ssh"
    shared = False

    def made(self, tmp_path):
        from wiener_api.runners.ssh import SshConfig, SshRunner

        there = tmp_path / "cluster"
        there.mkdir()
        folder = {}
        if self.shared:
            # The same folder, mounted somewhere else there.
            (tmp_path / "mounted").symlink_to(tmp_path / "data")
            folder = {"shared_here": str(tmp_path / "data"),
                      "shared_there": str(tmp_path / "mounted")}
        return SshRunner(SshConfig(name="hpc", host="login.example.org", user="ana",
                                   host_key=HOST_KEY, private_key=KEY, remote_root=str(there),
                                   scheduler="local", **folder))

    def send(self, params, known=()):
        from wiener_api.runners import ssh_session

        read = super().send(params, known)
        self.runner.wrap(["true"], self.run, self.workdir)
        os.environ["COMENI_SSH_KEY"] = KEY
        assert ssh_session.main(self.workdir) == 0
        shutil.move(self.workdir, self.workdir.with_name("gone"))  # nothing here is read there
        return read


class OverSshShared(OverSsh):
    name = "a cluster that sees the data"
    shared = True


PLACES = (Here, OnAws, OnAzure, OverSsh, OverSshShared)


def programs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The stand-in programs first on the path. Making the file it returns takes the cluster
    down."""
    folder = tmp_path / "programs"
    folder.mkdir()
    for name, text in PROGRAMS.items():
        (folder / name).write_text(text.format(python=sys.executable) if "{python}" in text
                                   else text)
        (folder / name).chmod(0o755)
    down = tmp_path / "cluster-is-down"
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("CLUSTER_DOWN", str(down))
    return down
