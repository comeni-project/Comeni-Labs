"""A download holds what was chosen, and the run's own zip is left alone."""

import csv
import hashlib
import io
import json
import zipfile

import pytest
from comeni_core.zipstream import CHECKSUMS
from mendel_api.services import bundle
from mendel_api.services.data import bindings
from mendel_api.services.data.bindings import Bindings, Missing
from mendel_api.settings import settings
from mendel_api_tests.kept import kept as kept  # noqa: F401
from mendel_compiler.emit import entry_params

ALWAYS = {"README.md", "samplesheet-template.csv", CHECKSUMS}


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from mendel_agent.main import create_app

    return TestClient(create_app(), raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def data(monkeypatch, tmp_path, kept):  # noqa: F811
    """The analysis's data: every input answered by a file under one data folder."""
    root = tmp_path / "lab"
    root.mkdir()
    monkeypatch.setattr(settings, "data_roots", [root])
    from mendel_compiler import pipeline_file
    pipeline = pipeline_file.load(tmp_path / kept / "pipeline.yml")
    reads = [c for ch in pipeline.channels if ch.grain.value == "sample" for c in ch.columns]
    params = {}
    for name in entry_params(pipeline):
        if name == "input":
            row = {"sample": "S1"}
            for column in reads:
                (root / f"S1_{column}.fq.gz").write_bytes(column.encode() * 50)
                row[column] = str(root / f"S1_{column}.fq.gz")
            params[name] = [row]
        else:
            (root / f"{name}.txt").write_bytes(name.encode() * 50)
            params[name] = str(root / f"{name}.txt")
    bound = Bindings(params=params)
    monkeypatch.setattr(bindings, "for_draft", lambda draft_id: (pipeline, bound))
    from mendel_api.services import drafts
    monkeypatch.setattr(drafts, "up_to_date", lambda draft_id: True)
    return bound


def _get(client, kept, *include):  # noqa: F811
    return client.get(f"/api/pipeline/drafts/{kept}/download",
                      params=[("include", key) for key in include])


def _held(answer) -> dict[str, bytes]:
    assert answer.status_code == 200, answer.text
    with zipfile.ZipFile(io.BytesIO(answer.content)) as zf:
        assert zf.testzip() is None
        return {name: zf.read(name) for name in zf.namelist()}


def _bundled(kept) -> set[str]:  # noqa: F811
    with zipfile.ZipFile(io.BytesIO(bundle.of(kept))) as zf:
        return set(zf.namelist())


def test_defaults_are_the_bundle_and_the_wrapper(client, kept):  # noqa: F811
    answer = _get(client, kept)
    held = _held(answer)
    assert set(held) == _bundled(kept) | ALWAYS | {"run.sh"}
    assert answer.headers["content-type"] == "application/zip"
    assert f"pipeline-{kept[:8]}.zip" in answer.headers["content-disposition"]
    assert "bash run.sh" in held["README.md"].decode()


def test_the_run_bundle_gains_nothing(kept):  # noqa: F811
    names = _bundled(kept)
    assert not names & {"run.sh", "params.json", "samplesheet-template.csv", CHECKSUMS}


def test_report_only(client, kept):  # noqa: F811
    assert set(_held(_get(client, kept, "report"))) == {"report.html", CHECKSUMS}


def test_markdown_report(client, kept):  # noqa: F811
    held = _held(_get(client, kept, "report_md"))
    assert held["report.md"].decode().startswith("#")


def test_the_pipeline_alone_mentions_nothing_left_out(client, kept):  # noqa: F811
    held = _held(_get(client, kept, "pipeline"))
    assert "run.sh" not in held and "report.html" not in held
    text = held["README.md"].decode()
    assert "run.sh" not in text and "report.html" not in text


def test_data_travels_whole(client, kept, data, tmp_path):  # noqa: F811
    held = _held(_get(client, kept, "pipeline", "docker", "samples", "references"))
    params = json.loads(held["params.json"])
    assert set(params) == set(data.params)
    [row] = csv.DictReader(io.StringIO(held[params["input"]].decode()))
    assert len(row) > 1
    for column, at in row.items():
        if column != "sample":
            assert held[at] == column.encode() * 50
    for name, at in params.items():
        if name != "input":
            assert hashlib.sha256(held[at]).digest() == hashlib.sha256(name.encode() * 50).digest()
    for name, body in held.items():
        assert str(tmp_path).encode() not in body, f"{name} says where the data was"
    readme = held["README.md"].decode()
    assert "-params-file params.json" in readme and "sample names" in readme


def test_docker_names_what_is_left(client, kept, data):  # noqa: F811
    held = _held(_get(client, kept, "pipeline", "docker", "samples"))
    assert set(json.loads(held["params.json"])) == {"input"}
    left = sorted(set(data.params) - {"input"})
    assert left and f"NEEDS='{' '.join(left)}'" in held["run.sh"].decode()


def test_options_count_and_size(client, kept, data):  # noqa: F811
    got = client.post(f"/api/pipeline/drafts/{kept}/download/options").json()
    shown = {o["key"]: o for o in got}
    assert [k for k, o in shown.items() if o["default"]] == ["pipeline", "docker", "report"]
    assert shown["samples"]["detail"].startswith("1 sample, ")
    assert shown["samples"]["bytes"] > 0 and shown["references"]["bytes"] > 0
    assert "sample names" in shown["samples"]["notice"]


@pytest.mark.parametrize("include, says", [
    (["nonsense"], "nonsense"), (["docker"], "Pipeline"), (["samples", "report"], "Pipeline")])
def test_a_choice_that_cannot_stand_is_422(client, kept, include, says):  # noqa: F811
    answer = _get(client, kept, *include)
    assert answer.status_code == 422 and says in answer.text


def test_refused_data_is_422_before_any_byte(client, kept, data):  # noqa: F811
    data.missing.append(Missing(channel="gtf", type_id="t", why="no reference is annotation.gtf"))
    shown = client.post(f"/api/pipeline/drafts/{kept}/download/options").json()
    [samples] = [o for o in shown if o["key"] == "samples"]
    assert samples["refused"] == "Not every input is given yet. Run shows what is missing."
    assert samples["bytes"] == 0
    answer = _get(client, kept, "pipeline", "samples")
    assert answer.status_code == 422 and "Run shows what is missing" in answer.text
    assert _get(client, kept, "pipeline", "docker").status_code == 200


def test_nothing_kept_is_404(client):
    assert _get(client, "never-kept").status_code == 404


def test_a_draft_that_does_not_exist_is_404(client, monkeypatch):
    from mendel_api.services import drafts

    def gone(draft_id):
        raise KeyError(draft_id)

    monkeypatch.setattr(drafts, "up_to_date", gone)
    assert client.post("/api/pipeline/drafts/nobody/download/options").status_code == 404
