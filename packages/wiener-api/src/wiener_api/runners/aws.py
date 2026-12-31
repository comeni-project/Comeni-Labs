"""AWS Batch, as a `Runner` (#618).

Configured in Settings → Running as one item of `running.runners`. The secret access key is
stored sealed and opened only by Wiener's worker at launch; it reaches Nextflow through the
process environment, never `site.config`, `params.json` or a log (audit D3). The key should
belong to an IAM user limited to one bucket prefix and one queue: the how-to gives the policy.

Every value that is written into `site.config` is validated by pattern first, so a value typed
in Settings cannot become Groovy in the run's config.
"""

from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from wiener_api.keys import aws_environment
from wiener_api.models import Run
from wiener_api.runners.base import Problem
from wiener_api.runners.batch import BatchRunner
from wiener_api.runners.store import ObjectStore


class AwsBatchConfig(BaseModel):
    """One AWS Batch runner, as Settings stores it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["awsbatch"] = "awsbatch"
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")
    label: str = Field(default="AWS Batch", min_length=1, max_length=80)
    at_once: int | None = Field(default=None, ge=1, le=100)
    """How many of this place's runs launch or run at once; `None` for no limit."""
    region: str = Field(pattern=r"^[a-z]{2}(-[a-z]+)+-\d$")
    queue: str = Field(pattern=r"^(arn:aws[a-z-]*:batch:[a-z0-9-]+:\d{12}:job-queue/)?"
                               r"[A-Za-z0-9_-]{1,128}$")
    bucket: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    prefix: str = Field(default="comeni", pattern=r"^[A-Za-z0-9!_.*'()/-]{0,200}$")
    cli_path: str = Field(default="/home/ec2-user/miniconda/bin/aws",
                          pattern=r"^/[A-Za-z0-9._/-]+$")
    """Where the AWS CLI is on the compute environment's instances: Nextflow stages task files
    with it."""
    access_key_id: str = Field(pattern=r"^[A-Z0-9]{16,128}$")
    secret_access_key: SecretStr


class AwsBatchRunner(BatchRunner):
    kind: ClassVar[str] = "awsbatch"
    kind_label: ClassVar[str] = "AWS Batch"
    says: ClassVar[str] = "Run on Amazon's cloud. Files are copied there for each run."
    reads: ClassVar[frozenset[str]] = frozenset({"s3"})

    def __init__(self, config: AwsBatchConfig, store: ObjectStore | None = None,
                 batch_client=None):
        if store is None:
            from wiener_api.runners.s3 import S3Store

            store = S3Store(config.bucket, config.prefix, region=config.region,
                            access_key_id=config.access_key_id,
                            secret_access_key=config.secret_access_key.get_secret_value())
        super().__init__(config.name, config.label, store)
        self.config = config
        self._batch = batch_client

    def site_config(self, run: Run) -> str:
        c = self.config
        return (
            "// AWS Batch: the tasks run there; this machine runs Nextflow's head.\n"
            f"process.queue = '{c.queue}'\n"
            "aws {\n"
            f"    region = '{c.region}'\n"
            f"    batch {{ cliPath = '{c.cli_path}' }}\n"
            "}\n"
        )

    def summary(self) -> str:
        return f"{self.config.region} · queue {self.config.queue}"

    def reads_pattern(self, source) -> str | None:
        """S3, with this runner's own key, which must be able to read the bucket."""
        return None if source.kind in self.reads else f"{self.label} reads S3 data only"

    def reads_bucket(self, source) -> bool:
        """The steps read S3 themselves, with this runner's key."""
        return source.kind in self.reads

    def environment(self) -> dict[str, str]:
        c = self.config
        return aws_environment(c.access_key_id, c.secret_access_key, c.region)

    def _client(self):
        if self._batch is None:
            import boto3

            self._batch = boto3.session.Session(**{
                "aws_access_key_id": self.config.access_key_id,
                "aws_secret_access_key": self.config.secret_access_key.get_secret_value(),
                "region_name": self.config.region,
            }).client("batch")
        return self._batch

    def check_service(self) -> list[Problem]:
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            found = self._client().describe_job_queues(jobQueues=[self.config.queue])
        except ClientError as refused:
            code = refused.response.get("Error", {}).get("Code", "error")
            return [Problem(f"AWS Batch refused to describe queue {self.config.queue}: {code}")]
        except BotoCoreError as failed:
            return [Problem(f"AWS Batch could not be reached: {type(failed).__name__}")]
        queues = found.get("jobQueues", [])
        if not queues:
            return [Problem(f"AWS Batch has no queue {self.config.queue} in "
                            f"{self.config.region}")]
        queue = queues[0]
        if queue.get("state") != "ENABLED" or queue.get("status") != "VALID":
            return [Problem(f"queue {self.config.queue} is {queue.get('state')} and "
                            f"{queue.get('status')}; it must be ENABLED and VALID")]
        return []
