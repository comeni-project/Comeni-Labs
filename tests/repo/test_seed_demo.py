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


# **Seeded runs are whole runs** (usability part 2): every step of the kept pipeline runs, once
# per sample where its input is per sample, within the cores and memory of the place.

_CHANNELS = [{"name": "reads", "grain": "sample"}, {"name": "fasta", "grain": "study"},
             {"name": "gtf", "grain": "study"}]
_STEPS = [
    {"id": "trimgalore", "process": "TRIMGALORE", "inputs": [{"channel": "reads", "source": None}]},
    {"id": "star_genomegenerate", "process": "STAR_GENOMEGENERATE",
     "inputs": [{"channel": "fasta", "source": None}, {"channel": "gtf", "source": None}]},
    {"id": "star_align", "process": "STAR_ALIGN",
     "inputs": [{"channel": None, "source": "trimgalore.reads"},
                {"channel": None, "source": "star_genomegenerate.index"}]},
    {"id": "subread_featurecounts", "process": "SUBREAD_FEATURECOUNTS",
     "inputs": [{"channel": None, "source": "star_align.bam", "gather": True}]},
]
_SAMPLES = ("sample_01", "sample_02", "sample_03")


def _traces(run, kind="process_completed"):
    return [e["trace"] for e in run["events"] if e["kind"] == kind]


def _runs(running=False):
    return seed_demo.demo_runs("d1", "a1", _STEPS, _CHANNELS, running=running, samples=_SAMPLES,
                               cores=20, memory_gb=32)["runs"]


def _finished_ok(runs):
    return [r for r in runs if any(e["kind"] == "completed" and e["manifest"]["success"]
                                   for e in r["events"])]


def test_a_finished_demo_run_reaches_every_step():
    runs = _finished_ok(_runs())
    assert runs, "no successful finished run"
    for run in runs:
        assert {t["process"] for t in _traces(run)} == {s["process"] for s in _STEPS}


def test_per_sample_steps_run_once_per_sample():
    run = _finished_ok(_runs())[0]
    by_step: dict[str, list] = {}
    for t in _traces(run):
        by_step.setdefault(t["process"], []).append(t["tag"])
    assert sorted(by_step["TRIMGALORE"]) == list(_SAMPLES)
    assert sorted(by_step["STAR_ALIGN"]) == list(_SAMPLES)
    assert by_step["STAR_GENOMEGENERATE"] == [None]
    assert by_step["SUBREAD_FEATURECOUNTS"] == [None]


def test_reservations_never_exceed_the_place():
    for run in _runs():
        spans = [(t["start_ms"], t["complete_ms"], t["cpus"], t["memory_bytes"])
                 for t in _traces(run) + [t for t in _traces(run, "process_failed")]]
        assert spans
        for at, *_ in spans:
            now = [s for s in spans if s[0] <= at < s[1]]
            assert sum(s[2] for s in now) <= 20
            assert sum(s[3] for s in now) <= 32 * 1024**3


def test_peak_memory_stays_under_what_was_asked():
    traces = [t for run in _runs() for t in _traces(run)]
    assert traces
    assert all(t["peak_rss_bytes"] <= t["memory_bytes"] for t in traces)


def test_the_failed_demo_run_stops_where_a_step_failed():
    failed = [r for r in _runs() if any(e["kind"] == "completed" and not e["manifest"]["success"]
                                         for e in r["events"])]
    assert len(failed) == 1
    statuses = [t["status"] for t in _traces(failed[0])]
    assert statuses.count("FAILED") == 1
