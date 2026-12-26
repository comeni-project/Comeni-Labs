"""A runner kind's label, fields, destination and words live on its class (audit 4, X15): the
browser kept four tables of kinds and labels, and the route asked `isinstance` for a
destination."""

from comeni_core.settings import catalogue
from wiener_api import runners
from wiener_api.runners import KINDS, configured
from wiener_api.runners.aws import AwsBatchConfig, AwsBatchRunner
from wiener_api.runners.local import LocalRunner
from wiener_api.runners.ssh import SCHEDULER_LABEL, SshConfig, SshRunner
from wiener_api.runners.store import MemoryStore

AWS = dict(name="lab-aws", region="eu-west-1", queue="comeni-queue", bucket="lab-bucket",
           access_key_id="AKIAIOSFODNN7EXAMPLE", secret_access_key="x" * 40)
SSH = dict(name="lab-hpc", host="login.hpc.example.org", user="ana",
           host_key="login.hpc.example.org ssh-ed25519 " + "A" * 68,
           private_key=("-----BEGIN OPENSSH PRIVATE KEY-----\nx\n"
                        "-----END OPENSSH PRIVATE KEY-----\n"),
           remote_root="/scratch/ana/comeni")


def _field(name: str):
    return next((f for f in catalogue.RUNNERS.fields if f.key == f"runner.{name}"), None)


def test_every_kind_names_its_config_fields():
    configs = [k for k in KINDS.values() if k.config is not None]
    assert configs
    for kind in configs:
        assert set(kind.fields) == set(kind.config.model_fields) - {"name", "label", "kind"}
        assert all(_field(name) is not None for name in kind.fields), kind.fields


def test_a_runner_answers_where_it_copies_to():
    aws = AwsBatchRunner(AwsBatchConfig(**AWS), store=MemoryStore("s3://lab-bucket/comeni"),
                         batch_client=object())
    assert aws.destination_uri() == "s3://lab-bucket/comeni/"
    cluster = SshRunner(SshConfig(**SSH))
    assert cluster.destination_uri() == "login.hpc.example.org:/scratch/ana/comeni"
    assert LocalRunner().destination_uri() == ""
    assert [k for k, v in KINDS.items() if not v.runner.remote] == ["local"]


def test_ssh_detail_is_its_scheduler():
    detail = SshRunner(SshConfig(**SSH)).detail()
    assert detail and " · " not in detail
    assert {o.value: o.label for o in _field("scheduler").options} == SCHEDULER_LABEL


def test_an_unknown_kind_is_unusable():
    built = configured([{"name": "lab-nomad", "kind": "nomad"}])
    assert "lab-nomad" in built.problems and set(built.runners) == {runners.LOCAL}
