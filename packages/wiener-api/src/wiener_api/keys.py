"""The environment variables Nextflow reads cloud keys from, spelled once (audit 4, X15): a data
source and a batch runner on the same cloud give the same ones."""

from pydantic import SecretStr


def aws_environment(access_key_id: str, secret_access_key: SecretStr, region: str
                    ) -> dict[str, str]:
    """The keys Nextflow reads S3 with, from its environment. The one spelling of them: a source
    and an AWS Batch runner both give these (audit 4, X15)."""
    return {"AWS_ACCESS_KEY_ID": access_key_id,
            "AWS_SECRET_ACCESS_KEY": secret_access_key.get_secret_value(),
            "AWS_DEFAULT_REGION": region}


def azure_environment(storage_account: str, storage_account_key: SecretStr) -> dict[str, str]:
    """The keys Nextflow reads Azure Blob with, from its environment."""
    return {"AZURE_STORAGE_ACCOUNT_NAME": storage_account,
            "AZURE_STORAGE_ACCOUNT_KEY": storage_account_key.get_secret_value()}
