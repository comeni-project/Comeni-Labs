"""A data source gives Nextflow its own keys, and its kind's words live on its class (audit 4,
X15): this machine's runner built each kind's environment in an `if kind ==` chain."""

import pytest
from wiener_api.runners.local import LocalRunner
from wiener_api.runners.store import MemoryStore
from wiener_api.sources import (
    SOURCE_KINDS,
    AzureSource,
    AzureSourceConfig,
    DataSource,
    S3Source,
    S3SourceConfig,
)

S3 = S3Source(S3SourceConfig(name="lab-s3", region="eu-west-1", bucket="lab-bucket",
                             access_key_id="AKIAIOSFODNN7EXAMPLE", secret_access_key="s" * 40),
              store=MemoryStore("s3://lab-bucket"))
AZ = AzureSource(AzureSourceConfig(name="lab-az", storage_account="labdata",
                                   storage_account_key="k" * 40, container="reads"),
                 store=MemoryStore("az://reads"))


def test_a_source_gives_its_own_keys():
    assert set(S3.environment()) == {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
                                     "AWS_DEFAULT_REGION"}
    assert set(AZ.environment()) == {"AZURE_STORAGE_ACCOUNT_NAME", "AZURE_STORAGE_ACCOUNT_KEY"}
    assert LocalRunner().source_environment([S3, AZ]) == {**S3.environment(), **AZ.environment()}


def test_a_source_kind_without_keys_cannot_be_built():
    class Keyless(DataSource):
        kind = "keyless"
        kind_label = "Keyless"

        def uri_root(self):
            return "x://"

    with pytest.raises(TypeError):
        Keyless(S3.config, S3.store)


def test_every_source_kind_has_words_and_fields():
    assert SOURCE_KINDS
    for kind in SOURCE_KINDS.values():
        assert kind.source.kind_label and kind.source.says
        assert set(kind.fields) == set(kind.config.model_fields) - {"name", "label", "kind"}
