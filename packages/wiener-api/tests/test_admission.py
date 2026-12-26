"""One set of checks decides what a run may be given, at submit, preview and launch (audit 4,
X18): the sheet said a run would go that the submit then refused, and the launch checked yet
another subset."""

import pytest
from wiener_api.services import admission


@pytest.mark.parametrize(("value", "code"), [("~/a.fq", "MW0113"), ("/etc/passwd", "MW0103")])
def test_submit_preview_and_launch_refuse_the_same_params(client, a_bundle, tmp_path, monkeypatch,
                                                          value, code):
    from wiener_api.settings import settings

    (tmp_path / "data").mkdir()
    monkeypatch.setattr(settings, "data_roots", [tmp_path / "data"])
    artifact = client.post("/api/artifacts", files={"bundle": ("p.zip", a_bundle)}).json()
    params = {"input": value, "fasta": "x"}
    submitted = client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                               "params": params})
    previewed = client.post("/api/wiener/runners/local/copies", json={"params": params}).json()
    launched = admission.admit(admission.AdmissionRequest(
        params=params, artifact_id=artifact["artifact_id"],
        roots=[tmp_path / "data", settings.artifact_root / artifact["artifact_id"]]))
    assert submitted.status_code == 422 and code in submitted.text
    assert [r["code"] for r in previewed["refusals"]] == [code]
    assert [r.code for r in launched] == [code]


def test_a_check_with_no_input_passes():
    """A preview has no artifact and no sources: the checks that need them pass."""
    assert admission.admit(admission.AdmissionRequest(params={"mode": "fast"})) == []
