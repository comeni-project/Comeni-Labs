"""The example's test data: a pinned standard set that fills every input of the example pipeline."""

import re

import yaml
from mendel_api.services import example_data
from mendel_api.services.onboarding import EXAMPLE


def test_the_manifest_parses_into_a_standard_set():
    data = example_data.load()
    assert data.set.set == "rnaseq" and data.set.files


def test_its_files_fill_every_input_of_the_example_pipeline():
    inputs = {i["type_id"] for i in yaml.safe_load(EXAMPLE.read_text())["facts"]["inputs"]}
    assert inputs, "the example declares no inputs: this test measures nothing"
    assert inputs <= {f.type_id for f in example_data.load().set.files}


def test_every_file_is_pinned():
    files = example_data.load().set.files
    assert len(files) >= 4
    for f in files:
        assert re.search(r"/[0-9a-f]{40}/", f.file.url), f.file.url
        assert re.fullmatch(r"[0-9a-f]{64}", f.file.sha256)
        assert f.file.size > 0


def test_the_run_time_was_measured():
    data = example_data.load()
    assert data.measured_minutes > 0 and data.measured_on
