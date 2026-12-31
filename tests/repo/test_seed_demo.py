"""The demo seeder opens its draft through the routes it calls, and guards its fake-run writes."""

import argparse
import sys
from types import SimpleNamespace

import pytest
from support.paths import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import seed_demo  # noqa: E402


class _RecordingApi:
    """Records each request and answers as Mendel would; the requests are then checked against
    the real routes, so a seed that sends what the API no longer takes fails here."""

    sent: list = []

    def __init__(self, base, timeout):
        pass

    def request(self, method, path, body=None):
        _RecordingApi.sent.append((method, path, body))
        if (method, path) == ("GET", "/pipeline/drafts"):
            return {"drafts": _RecordingApi.drafts}
        if (method, path) == ("POST", "/pipeline/drafts/import"):
            return {"draft_id": "abc123", "session_id": "s1", "kept": False,
                    "differences": ["a starter always differs from its build"]}
        if (method, path) == ("POST", "/pipeline/drafts/abc123/keep"):
            return {"path": "/app/drafts/abc123/pipeline.yml"}
        raise AssertionError((method, path, body))


def _seed(monkeypatch, drafts):
    _RecordingApi.sent, _RecordingApi.drafts = [], drafts
    monkeypatch.setattr(seed_demo, "Api", _RecordingApi)
    return seed_demo.seed(argparse.Namespace(
        api="http://api/api", web="http://web", starter=ROOT / "examples" / "rnaseq.yml",
        name="RNA-seq demo", fresh=False, keep=True, timeout=1))


def test_every_seed_request_matches_the_api(monkeypatch):
    from mendel_agent.main import create_app
    from support.api_contract import RequestChecker

    result = _seed(monkeypatch, drafts=[])
    assert _RecordingApi.sent, "the seed sent nothing"
    checker = RequestChecker(create_app())
    for method, path, body in _RecordingApi.sent:
        checker.check(method, path, body)
    assert result["action"] == "created"
    assert result["draft_id"] == "abc123"
    assert result["builder_url"] == "http://web/build?draft=abc123"
    assert result["artifact"] == "/app/drafts/abc123/pipeline.yml"


def test_a_named_demo_draft_is_found_not_made_again(monkeypatch):
    result = _seed(monkeypatch, drafts=[{"id": "abc123", "name": "RNA-seq demo"}])
    assert result["action"] == "found"
    assert ("POST", "/pipeline/drafts/import") not in [(m, p) for m, p, _ in _RecordingApi.sent]


def test_the_checker_sees_routes():
    from mendel_agent.main import create_app
    from support.api_contract import RequestChecker
    from support.api_routes import routes_of

    app = create_app()
    assert any("POST" in route.methods and route.body_field is not None
               for _, route in routes_of(app))
    with pytest.raises(AssertionError, match="refuses the body"):
        RequestChecker(app).check("POST", "/pipeline/drafts", {"graph": {}})
    with pytest.raises(AssertionError, match="no route"):
        RequestChecker(app).check("POST", "/pipeline/nowhere", {})


def test_the_starter_is_a_pipeline_file():
    from mendel_api.services import imported

    assert imported.parse((ROOT / "examples" / "rnaseq.yml").read_text()) is not None


def test_fake_run_seeding_is_idempotent_for_a_named_run():
    class ExistingApi:
        def request(self, method, path):
            assert (method, path) == ("GET", "/runs?limit=200")
            return {"runs": [{"name": "RNA-seq demo"}]}

        def upload(self, bundle, name, analysis=""):
            raise AssertionError("an existing demo run must not upload another artifact")

    assert seed_demo.seed_fake_runs(ExistingApi(), "draft-1", "RNA-seq demo", []) == []


def test_fake_runs_are_events_wiener_reads_and_no_sql():
    """Audit 4, X14: demo runs wrote phases and task statuses in SQL, around Wiener's fold."""
    from wiener_api.demo import DemoRuns
    from wiener_core.state import RunPhase, replay

    steps = [{"id": "align", "process": "STAR_ALIGN"}, {"id": "count", "process": "COUNT"}]
    runs = DemoRuns.model_validate(seed_demo.demo_runs("draft-1", "a" * 32, steps))
    assert [replay(r.events).phase for r in runs.runs] == [
        RunPhase.SUCCEEDED, RunPhase.SUCCEEDED, RunPhase.SUCCEEDED, RunPhase.FAILED]
    going = DemoRuns.model_validate(seed_demo.demo_runs("draft-1", "a" * 32, steps, running=True))
    assert [replay(r.events).phase for r in going.runs] == [RunPhase.RUNNING]
    assert "INSERT INTO" not in (ROOT / "tools/seed_demo.py").read_text()
    # A finished demo run lasts as its tasks did, minutes, not the seconds its events numbered.
    lasted = [replay(r.events).ended_at_ms - replay(r.events).started_at_ms for r in runs.runs]
    assert min(lasted) > 5 * 60_000


def test_a_demo_pipeline_is_uploaded_with_its_analysis(monkeypatch):
    """#536: Wiener lists a run under the analysis that sent it. Uploaded without one, every
    analysis built from the same example showed the same runs (the 0.1.5 seed on the branch)."""
    sent = {}

    class Wiener:
        def request(self, method, path):
            return {"runs": []}

        def upload(self, bundle, name, analysis=""):
            sent["analysis"] = analysis
            return {"artifact_id": "a1"}

    monkeypatch.setattr(seed_demo, "bundle_of", lambda draft_id: b"zip")
    monkeypatch.setattr(seed_demo.subprocess, "run",
                        lambda *a, **k: type("Done", (), {"returncode": 0})())
    seed_demo.seed_fake_runs(Wiener(), "draft-7", "demo", [{"process": "STAR"}])
    assert sent["analysis"] == "draft-7"


def test_fake_run_seeding_says_why_wiener_refused(monkeypatch):
    class EmptyApi:
        def request(self, method, path):
            return {"runs": []}

        def upload(self, bundle, name, analysis=""):
            return {"artifact_id": "a" * 32}

    monkeypatch.setattr(seed_demo, "bundle_of", lambda draft_id: b"bundle")
    monkeypatch.setattr(seed_demo.subprocess, "run", lambda command, **kwargs: SimpleNamespace(
        returncode=1, stderr=b"no such service: wiener-api"))
    with pytest.raises(RuntimeError, match="no such service"):
        seed_demo.seed_fake_runs(EmptyApi(), "draft-1", "RNA-seq demo",
                                 [{"id": "align", "process": "STAR_ALIGN"}])


def test_an_upload_with_an_analysis_says_an_analysis_sent_it(monkeypatch):
    """Keys and one source: Wiener refuses an analysis id without `sent_by=analysis`, and an
    empty one; a demo pipeline uploaded for an analysis says both, one without says neither."""
    sent = []

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b'{"artifact_id": "a1"}'

    monkeypatch.setattr(seed_demo, "urlopen",
                        lambda request, timeout: sent.append(request.data) or Answer())
    api = seed_demo.Api("http://wiener/api", 5)
    api.upload(b"zip", "demo", "draft-7")
    api.upload(b"zip", "hand")
    assert b'name="sent_by"\r\n\r\nanalysis' in sent[0]
    assert b'name="analysis"\r\n\r\ndraft-7' in sent[0]
    assert b'name="analysis"' not in sent[1] and b'name="sent_by"' not in sent[1]
