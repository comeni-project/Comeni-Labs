"""Azure Batch, as a `Runner` (#618).

The same template as AWS (`BatchRunner`): Nextflow's head runs here, inputs go to Blob storage
under `runs/<run>/inputs/`, and the work directory is `az://<container>/<prefix>/runs/<run>/work`.
What differs is only Azure's: Nextflow's `azurebatch` executor, named in `site.config` because the
emitted pipeline carries no Azure profile; auto pools, deleted when the run ends so an idle pool
costs nothing; and both account keys in the process environment, which Nextflow reads
(`AZURE_BATCH_ACCOUNT_KEY`, `AZURE_STORAGE_ACCOUNT_KEY`), never a file (audit D3). Nextflow
installs `azcopy` on the pool itself, so there is nothing like AWS's CLI path to configure.

Every value written into `site.config` is validated by pattern first.
"""

from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from wiener_api.keys import azure_environment
from wiener_api.models import Run
from wiener_api.runners.base import Problem
from wiener_api.runners.batch import BatchRunner
from wiener_api.runners.store import ObjectStore

_ACCOUNT = r"^[a-z0-9]{3,24}$"


class AzureBatchConfig(BaseModel):
    """One Azure Batch runner, as Settings stores it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["azurebatch"] = "azurebatch"
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")
    label: str = Field(default="Azure Batch", min_length=1, max_length=80)
    location: str = Field(pattern=r"^[a-z][a-z0-9]{1,29}$")
    """The Batch account's region, e.g. `westeurope`."""
    batch_account: str = Field(pattern=_ACCOUNT)
    batch_account_key: SecretStr
    storage_account: str = Field(pattern=_ACCOUNT)
    storage_account_key: SecretStr
    container: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")
    """Azure's container rule: 3 to 63 lowercase letters, digits and single dashes."""
    prefix: str = Field(default="comeni", pattern=r"^[A-Za-z0-9!_.*'()/-]{1,200}$")
    """The folder in the container Comeni may use. Never empty: Nextflow refuses a work directory
    at a container's root."""
    at_once: int | None = Field(default=None, ge=1, le=100)
    """How many of this place's runs launch or run at once; `None` for no limit."""

    @field_validator("container")
    @classmethod
    def _single_dashes(cls, value: str) -> str:
        if "--" in value:
            raise ValueError("a container name has no two dashes in a row")
        return value


class AzureBatchRunner(BatchRunner):
    kind: ClassVar[str] = "azurebatch"
    kind_label: ClassVar[str] = "Azure Batch"
    says: ClassVar[str] = "Run on Microsoft's cloud. Files are copied there for each run."
    reads: ClassVar[frozenset[str]] = frozenset({"azure"})

    def __init__(self, config: AzureBatchConfig, store: ObjectStore | None = None,
                 batch_client=None):
        if store is None:
            from wiener_api.runners.azure_blob import AzureBlobStore

            store = AzureBlobStore(config.storage_account, config.container, config.prefix,
                                   account_key=config.storage_account_key.get_secret_value())
        super().__init__(config.name, config.label, store)
        self.config = config
        self._batch = batch_client

    @property
    def profile(self) -> str | None:
        return None

    def site_config(self, run: Run) -> str:
        return (
            "// Azure Batch: the tasks run there; this machine runs Nextflow's head.\n"
            "process.executor = 'azurebatch'\n"
            "azure {\n"
            "    batch {\n"
            f"        location = '{self.config.location}'\n"
            "        autoPoolMode = true\n"
            "        allowPoolCreation = true\n"
            "        deletePoolsOnCompletion = true\n"
            "        deleteJobsOnCompletion = true\n"
            "    }\n"
            "}\n"
        )

    def summary(self) -> str:
        return f"{self.config.location} · Batch account {self.config.batch_account}"

    def reads_bucket(self, source) -> bool:
        """The steps read Blob data in this runner's own storage account themselves."""
        return self.reads_pattern(source) is None

    def reads_pattern(self, source) -> str | None:
        """Blob data in this runner's own storage account, whose key Nextflow already has."""
        if source.kind not in self.reads:
            return f"{self.label} reads Azure Blob data only"
        if source.config.storage_account != self.config.storage_account:
            return (f"{self.label} reads Blob data in its own storage account "
                    f"({self.config.storage_account}) only")
        return None

    def environment(self) -> dict[str, str]:
        c = self.config
        return {"AZURE_BATCH_ACCOUNT_NAME": c.batch_account,
                "AZURE_BATCH_ACCOUNT_KEY": c.batch_account_key.get_secret_value(),
                **azure_environment(c.storage_account, c.storage_account_key)}

    def _client(self):
        if self._batch is None:
            from azure.batch import BatchClient
            from azure.core.credentials import AzureNamedKeyCredential

            c = self.config
            self._batch = BatchClient(
                f"https://{c.batch_account}.{c.location}.batch.azure.com",
                AzureNamedKeyCredential(c.batch_account, c.batch_account_key.get_secret_value()))
        return self._batch

    def check_service(self) -> list[Problem]:
        """The Batch account answers with this key: listing its pools is the cheapest call that
        proves it, and auto pools mean none need exist yet."""
        from azure.core.exceptions import AzureError, ClientAuthenticationError, HttpResponseError

        account = self.config.batch_account
        try:
            next(iter(self._client().list_pools()), None)
        except ClientAuthenticationError:
            return [Problem(f"Azure Batch refused the key for account {account}")]
        except HttpResponseError as refused:
            code = getattr(refused, "error_code", None) or refused.status_code
            return [Problem(f"Azure Batch account {account} answered {code}")]
        except AzureError as failed:
            return [Problem(f"Azure Batch account {account} could not be reached in "
                            f"{self.config.location}: {type(failed).__name__}")]
        return []
