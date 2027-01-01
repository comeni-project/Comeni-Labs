"""What the setup card reads: each fact about this install, answered where its data is."""

import httpx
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
