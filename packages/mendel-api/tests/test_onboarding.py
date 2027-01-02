"""What the setup card reads: each fact about this install, answered where its data is."""

import httpx
import pytest
from fastapi.testclient import TestClient
from mendel_api.main import create_app
from mendel_api.services import onboarding
from mendel_api.services.installation import installation
from mendel_api.services.onboarding import FACTS, DataFiles, FactKey, RegistryNewest, Worker
from mendel_api.settings import settings


def test_every_fact_key_has_one_fact():
    assert [f.key for f in FACTS] == list(FactKey)


def test_files_one_level_down_count_and_hidden_do_not(tmp_path):
    (tmp_path / "run1").mkdir()
    (tmp_path / "run1" / "a.fastq.gz").write_bytes(b"x")
    assert DataFiles(roots=[tmp_path]).check() is True
    other = tmp_path / "hidden"
    other.mkdir()
    (other / ".DS_Store").write_bytes(b"x")
    assert DataFiles(roots=[other]).check() is False
    assert DataFiles(roots=[tmp_path / "missing"]).check() is False


def test_a_fact_that_cannot_be_answered_is_null(monkeypatch):
    def refuse(request):
        raise httpx.ConnectError("no route")

    monkeypatch.setattr(settings, "wiener_url", "http://wiener.invalid")
    assert Worker(transport=httpx.MockTransport(refuse)).check() is None
    monkeypatch.setattr(settings, "wiener_url", "")
    assert Worker().check() is None


def test_a_worker_here_is_read_from_wiener(monkeypatch):
    seen = []

    def answer(request):
        seen.append(request.url.path)
        return httpx.Response(200, json={"present": True})

    monkeypatch.setattr(settings, "wiener_url", "http://wiener.test")
    assert Worker(transport=httpx.MockTransport(answer)).check() is True
    assert seen == ["/api/wiener/workers"]


def test_registry_never_checked_is_null(monkeypatch):
    from mendel_api.services import registry_releases
    from mendel_api.services.registry_releases import Version, VersionsPage

    monkeypatch.setattr(registry_releases, "versions", lambda: VersionsPage())
    assert RegistryNewest().check() is None
    monkeypatch.setattr(registry_releases, "versions", lambda: VersionsPage(
        releases=[Version(tag="v2", in_use=False), Version(tag="v1", in_use=True)]))
    assert RegistryNewest().check() is False


def test_a_fact_that_raises_is_null_and_the_rest_still_answer(monkeypatch):
    class Broken(onboarding.Fact):
        key = FactKey.MODEL

        def check(self):
            raise RuntimeError("boom")

    facts = tuple(Broken() if f.key is FactKey.MODEL else f for f in FACTS)
    monkeypatch.setattr(onboarding, "FACTS", facts)
    monkeypatch.setattr(settings, "wiener_url", "")
    answered = onboarding.onboarding()
    assert answered.facts[FactKey.MODEL] is None
    assert set(answered.facts) == set(FactKey)


def test_the_card_and_tours_come_from_the_settings(monkeypatch):
    monkeypatch.setattr(settings, "wiener_url", "")
    assert onboarding.onboarding().card_shown is True
    installation().put("system.setup_card", False, by="test")
    installation().put("system.tours_finished", "how-comeni-works, ,the-forge", by="test")
    answered = onboarding.onboarding()
    assert answered.card_shown is False
    assert answered.tours_finished == ["how-comeni-works", "the-forge"]


def test_the_route_answers_every_fact(monkeypatch):
    monkeypatch.setattr(settings, "wiener_url", "")
    monkeypatch.setattr(onboarding, "FACTS", tuple(
        type("Fixed", (onboarding.Fact,), {"key": f.key, "check": lambda self: True})()
        for f in FACTS))
    body = TestClient(create_app()).get("/api/onboarding").json()
    assert body["facts"] == {k.value: True for k in FactKey}
    assert body["card_shown"] is True and body["tours_finished"] == []


def test_opening_the_example_twice_gives_one_analysis(monkeypatch, tmp_path):
    from mendel_api.services import drafts

    monkeypatch.setattr(settings, "draft_root", tmp_path / "drafts")
    first = onboarding.open_example()
    assert onboarding.open_example() == first
    assert installation().get(onboarding.catalogue.EXAMPLE_ANALYSIS) == first
    [row] = [r for r in drafts.list_drafts()[0] if r.id == first]
    assert row.name == "Example: RNA-seq"
    assert onboarding.onboarding().example == first
    # The starter is built by the rules, with no model: the tour has steps to show.
    steps = {n["id"] for n in drafts.read(first).graph["nodes"]}
    assert "star_align" in steps, steps


def test_a_deleted_example_is_opened_again(monkeypatch, tmp_path):
    from mendel_api.services import deletion

    monkeypatch.setattr(settings, "draft_root", tmp_path / "drafts")
    first = onboarding.open_example()
    deletion.delete_draft(first)
    again = onboarding.open_example()
    assert again != first


def test_the_example_is_not_your_own_analysis(monkeypatch, tmp_path):
    from mendel_api.services import drafts

    monkeypatch.setattr(settings, "draft_root", tmp_path / "drafts")
    example = onboarding.open_example()
    others = [r for r in drafts.list_drafts(limit=500)[0] if r.id != example]
    assert onboarding.OwnAnalysis().check() is bool(others)


def test_the_tour_fact_reads_finished_tours(monkeypatch):
    monkeypatch.setattr(settings, "wiener_url", "")
    assert onboarding.onboarding().facts[FactKey.HOW_COMENI_WORKS] is False
    installation().put("system.tours_finished", "how-comeni-works", by="test")
    assert onboarding.onboarding().facts[FactKey.HOW_COMENI_WORKS] is True


def test_the_route_opens_the_example(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "draft_root", tmp_path / "drafts")
    client = TestClient(create_app())
    first = client.post("/api/onboarding/example").json()["draft_id"]
    assert client.post("/api/onboarding/example").json()["draft_id"] == first


def _tiny_set(monkeypatch, files: dict[str, bytes]):
    """An example data set of small files, served by a local transport."""
    import hashlib

    from comeni_core.declared.vocabulary import StandardSet
    from mendel_api.services import example_data

    entries = [{"type_id": "fastq.reads", "file": {
        "set": "rnaseq", "label": name, "url": f"https://example.test/{name}",
        "sha256": hashlib.sha256(body).hexdigest(), "size": len(body), "licence": "MIT"}}
        for name, body in files.items()]
    data = example_data.ExampleData(set=StandardSet(set="rnaseq", label="t", files=entries),
                                    measured_minutes=4, measured_on="a laptop")
    monkeypatch.setattr(example_data, "load", lambda: data)
    return data


def test_the_data_downloads_and_verifies_into_comeni_example(monkeypatch, tmp_path):
    files = {"a_1.fastq.gz": b"reads one", "a_2.fastq.gz": b"reads two"}
    _tiny_set(monkeypatch, files)
    monkeypatch.setattr(settings, "reference_root", tmp_path)
    transport = httpx.MockTransport(
        lambda r: httpx.Response(200, content=files[r.url.path.lstrip("/")]))
    onboarding.download_example_data(client=httpx.Client(transport=transport))
    folder = tmp_path / "comeni-example" / "rnaseq"
    assert (folder / "a_1.fastq.gz").read_bytes() == b"reads one"
    view = onboarding.example_data_view()
    assert view.status.state == "ready" and view.offered and view.minutes == 4
    assert view.measured_on == "a laptop"


def test_a_partial_file_is_never_treated_as_downloaded(monkeypatch, tmp_path):
    from mendel_api.services.data import standard

    files = {"a_1.fastq.gz": b"reads one"}
    _tiny_set(monkeypatch, files)
    monkeypatch.setattr(settings, "reference_root", tmp_path)
    transport = httpx.MockTransport(lambda r: httpx.Response(200, content=b"read"))
    with pytest.raises(standard.Failed):
        onboarding.download_example_data(client=httpx.Client(transport=transport))
    assert not (tmp_path / "comeni-example" / "rnaseq" / "a_1.fastq.gz").exists()
    assert onboarding.example_data_view().status.state != "ready"


def test_no_references_folder_means_no_offer(monkeypatch):
    _tiny_set(monkeypatch, {"a_1.fastq.gz": b"x"})
    monkeypatch.setattr(settings, "reference_root", None)
    assert onboarding.example_data_view().offered is False
    refused = TestClient(create_app()).post("/api/onboarding/example/data")
    assert refused.status_code == 409


def test_the_data_route_reads_from_disk_and_queues_the_download(monkeypatch, tmp_path):
    queued = []
    _tiny_set(monkeypatch, {"a_1.fastq.gz": b"x"})
    monkeypatch.setattr(settings, "reference_root", tmp_path)

    async def enqueue(name, *args, **kwargs):
        queued.append((name, kwargs.get("job_id")))

    from mendel_api import jobs
    monkeypatch.setattr(jobs, "enqueue", enqueue)
    client = TestClient(create_app())
    assert client.get("/api/onboarding/example/data").json()["status"]["state"] == "absent"
    assert client.post("/api/onboarding/example/data").status_code == 202
    assert queued == [("download_example_data", "example-data")]


def test_the_example_folder_is_a_persons_folder_while_it_exists(tmp_path):
    from mendel_api.settings import Settings

    data, refs = tmp_path / "data", tmp_path / "refs"
    data.mkdir()
    refs.mkdir()
    here = Settings(data_roots=[data], reference_root=refs)
    assert here.person_roots == [data]
    (refs / "comeni-example").mkdir()
    assert here.person_roots == [data, refs / "comeni-example"]


def test_reference_files_are_not_the_persons_data(monkeypatch, tmp_path):
    from mendel_api.services import reports

    data, refs = tmp_path / "data", tmp_path / "refs"
    data.mkdir()
    refs.mkdir()
    (refs / "genome.fasta").write_text(">chr1\n")
    monkeypatch.setattr(settings, "data_roots", [data, refs])
    monkeypatch.setattr(settings, "reference_root", refs)
    assert DataFiles().check() is False
    assert reports.REPORTERS["system.data_folders"]() == [{"folder": str(data)}]


def _counting_check(monkeypatch, result):
    from mendel_api.services import publishing_access as github_publisher

    calls = []

    def check(**_):
        calls.append(1)
        return result

    monkeypatch.setattr(github_publisher, "check", check)
    onboarding.forget_publishing()
    return calls


def test_forge_facts_are_null_with_the_forge_off(monkeypatch):
    from mendel_api.services.publishing_access import Check

    monkeypatch.setattr(settings, "forge", False)
    monkeypatch.setattr(settings, "wiener_url", "")
    calls = _counting_check(monkeypatch, Check(says="x", can_write=True, reachable=True))
    facts = onboarding.onboarding().facts
    assert facts[FactKey.FORGE_TOKEN] is None and facts[FactKey.REGISTRY_REPO] is None
    assert facts[FactKey.FORGE_TOURED] is None
    assert calls == []


def test_a_token_that_can_write_ticks_both(monkeypatch):
    from mendel_api.services.publishing_access import Check

    monkeypatch.setattr(settings, "forge", True)
    monkeypatch.setattr(settings, "wiener_url", "")
    _counting_check(monkeypatch, Check(says="x", can_write=True, reachable=True))
    facts = onboarding.onboarding().facts
    assert facts[FactKey.FORGE_TOKEN] is True and facts[FactKey.REGISTRY_REPO] is True
    assert facts[FactKey.FORGE_TOURED] is False


def test_github_away_is_null_and_answers_are_cached(monkeypatch):
    from mendel_api.services.publishing_access import Check

    monkeypatch.setattr(settings, "forge", True)
    monkeypatch.setattr(settings, "wiener_url", "")
    calls = _counting_check(monkeypatch, Check(says="GitHub could not be reached.", can_write=None))
    first = onboarding.onboarding().facts
    onboarding.onboarding()
    assert first[FactKey.FORGE_TOKEN] is None and first[FactKey.REGISTRY_REPO] is None
    assert len(calls) == 1


def test_a_new_token_is_asked_about_again(monkeypatch):
    from mendel_api.services import publishing_access as github_publisher
    from mendel_api.services.publishing_access import Check

    monkeypatch.setattr(settings, "forge", True)
    monkeypatch.setattr(settings, "wiener_url", "")
    calls = _counting_check(monkeypatch, Check(says="x", can_write=False, reachable=True))
    monkeypatch.setattr(github_publisher, "token_digest", lambda: "one")
    onboarding.onboarding()
    monkeypatch.setattr(github_publisher, "token_digest", lambda: "two")
    onboarding.onboarding()
    assert len(calls) == 2
