"""The catalogue over HTTP: filtered, searched, paged, counted (forge part 1 spec, §3 and §5)."""

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from mendel_agent.main import create_app
from mendel_api import jobs
from mendel_api.db import session_scope
from mendel_api.services import catalogue
from mendel_api_tests.catalogue import FakeSource
from mendel_api_tests.database import reachable

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")
ALL = ["fastqc", "star/align", "samtools/sort", "bwa/mem", "two-tools", "broken-meta"]


@pytest.fixture
def client() -> TestClient:
    with session_scope() as db:
        # A module's state reads the forge's pull requests too: one an earlier test left merged
        # made a module `merged_not_released` here.
        for table in ("forge_pull_request", "forge_test_run", "forge_proposal_event",
                      "forge_proposal_revision", "forge_proposal_item", "forge_proposal_sample",
                      "forge_proposal_piece",
                      "forge_proposal",
                      "catalogue_module", "catalogue_sync"):
            db.execute(sa.text(f"DELETE FROM {table}"))
    catalogue.run_sync(FakeSource(ALL))
    return TestClient(create_app())


def _page(client, **query) -> dict:
    answer = client.get("/api/forge/catalogue", params=query)
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_filters_by_state_and_counts(client):
    page = _page(client, state="imported")
    assert [row["path"] for row in page["rows"]] == ["star/align"]
    assert page["rows"][0]["contract_id"] == "nf-core/star/align@2.7.11b"
    updates = _page(client, state="update_available")
    assert sorted(row["path"] for row in updates["rows"]) == ["fastqc", "samtools/sort"]
    assert updates["rows"][0]["registry_version"] in ("0.12.1", "1.24")
    states = page["counts"]["states"]
    assert states["imported"] == 1 and states["update_available"] == 2
    assert states["not_imported"] == 3
    assert page["registry_at"]


def test_topics_are_any_of(client):
    aligned = {row["path"] for row in _page(client, topic="alignment")["rows"]}
    assert {"star/align", "bwa/mem"} <= aligned


def test_best_puts_held_modules_first(client):
    order = [row["state"] for row in _page(client)["rows"]]
    assert order[:3] == ["update_available", "update_available", "imported"]
    assert set(order[3:]) == {"not_imported"}


def test_search_matches_description_and_ranks(client):
    rows = _page(client, q="star")["rows"]
    assert rows, "star finds something"
    assert rows[0]["path"] == "star/align"


def test_search_wildcards_are_literal(client):
    assert _page(client, q="%")["rows"] == []
    assert _page(client, q="_")["total"] == 0
    assert client.get("/api/forge/catalogue", params={"q": "'"}).status_code == 200


def test_pages_are_stable(client):
    first = _page(client, limit=4)
    assert first["next_offset"] == 4
    second = _page(client, limit=4, offset=4)
    assert second["next_offset"] is None
    paths = [row["path"] for row in first["rows"] + second["rows"]]
    assert sorted(paths) == sorted(ALL)


def test_pull_request_states_are_present_as_zero(client):
    states = _page(client)["counts"]["states"]
    assert states["in_review"] == 0 and states["merged_not_released"] == 0


def test_a_module_s_detail(client):
    answer = client.get("/api/forge/catalogue/nf-core/star/align")
    assert answer.status_code == 200
    detail = answer.json()
    assert detail["row"]["state"] == "imported"
    assert detail["module"]["tools"][0]["name"] == "star"


def test_unknown_module_is_MF0503(client):
    answer = client.get("/api/forge/catalogue/nf-core/no/such")
    assert answer.status_code == 404
    assert answer.json()["detail"].startswith("MF0503")


def test_a_held_module_gone_upstream_is_listed(client):
    catalogue.run_sync(FakeSource([p for p in ALL if p != "star/align"], commit="c2"))
    rows = _page(client, state="gone_upstream")["rows"]
    assert [(row["path"], row["contract_id"]) for row in rows] == [
        ("star/align", "nf-core/star/align@2.7.11b")
    ]
    assert _page(client)["counts"]["states"]["gone_upstream"] == 1


def test_second_sync_request_says_already_queued(client, monkeypatch):
    async def refused(*args, **kwargs):
        return False

    monkeypatch.setattr(jobs, "enqueue", refused)
    answer = client.post("/api/forge/catalogue/sync")
    assert answer.status_code == 202
    assert answer.json() == {"queued": False}


def test_a_queue_that_cannot_be_reached_is_MF0502(client, monkeypatch):
    async def down(*args, **kwargs):
        raise ConnectionError("redis is down")

    monkeypatch.setattr(jobs, "enqueue", down)
    answer = client.post("/api/forge/catalogue/sync")
    assert answer.status_code == 503
    assert answer.json()["detail"].startswith("MF0502")


def test_last_sync_and_stale(client):
    catalogue.run_sync(FakeSource(["fastqc"], commit="c3", fail_after=0))
    page = _page(client)
    assert page["last"]["outcome"] == "failed" and page["last"]["stale"] is True
    assert page["last_good"]["commit"] == "c1"


def test_sync_now_while_a_sync_runs_starts_nothing(client, monkeypatch):
    from mendel_api.db import engine

    async def must_not_queue(*args, **kwargs):
        raise AssertionError("a second sync was queued")

    monkeypatch.setattr(jobs, "enqueue", must_not_queue)
    held = engine.connect()
    held.execute(sa.text("SELECT pg_advisory_lock(:k)"), {"k": catalogue.claim_key("nf-core")})
    try:
        answer = client.post("/api/forge/catalogue/sync")
    finally:
        held.invalidate()  # close the real connection: a pooled one would keep the lock
    assert answer.status_code == 202
    assert answer.json() == {"queued": False}


def test_reads_and_makes_are_separate_sides(client):
    star = _page(client, reads="gff", makes="bam")
    assert [row["path"] for row in star["rows"]] == ["star/align"]
    assert _page(client, reads="bam", makes="gff")["total"] == 0


def test_a_facet_leaves_out_its_own_pick(client):
    page = _page(client, suite="samtools")
    assert page["total"] == 1
    assert page["counts"]["suites"]["star"] == 1
    assert page["counts"]["suites"]["samtools"] == 1


def test_a_module_with_no_topic_can_be_found(client):
    every = _page(client)
    assert every["counts"]["no_topic"] >= 0
    alone = _page(client, no_topic="true")
    assert alone["total"] == every["counts"]["no_topic"]
    assert all(not row["path"].startswith("star/") for row in alone["rows"])


def test_the_flow_joins_the_formats_on_show(client):
    links = client.get("/api/forge/catalogue/flow",
                       params={"show_reads": ["gff"], "show_makes": ["bam", "log"]}).json()
    assert {"reads": "gff", "makes": "bam", "modules": 1} in links
    assert links == sorted(links, key=lambda x: (-x["modules"], x["reads"], x["makes"]))


def test_a_modules_detail_says_what_fits_it_in_the_registry(client):
    answer = client.get("/api/forge/catalogue/nf-core/bwa/mem")
    assert answer.status_code == 200, answer.text
    fits = answer.json()["fits"]
    feeds = {f["path"]: f["via"] for f in fits["feeds"]}
    assert feeds["samtools/sort"] == "bam", "each fit names the format the two tools share (board)"
    assert "bwa/mem" not in feeds and "bwa/mem" not in {f["path"] for f in fits["takes_from"]}
    assert isinstance(answer.json()["row"]["topics"], list)


def test_states_combine(client):
    """Registry · Tools' filter panel ticks several states at once (2026-11-17)."""
    page = _page(client, state=["imported", "update_available"])
    assert sorted(row["path"] for row in page["rows"]) == ["fastqc", "samtools/sort", "star/align"]


class _Pegi3sFixture:
    """`Pegi3sSource` reading the forge's pegi3s fixture in place of a clone: no network."""

    def __new__(cls):
        from pathlib import Path

        from mendel_forge.pegi3s import Pegi3sSource
        from mendel_forge.source import Snapshot

        forge_tests = Path(__file__).resolve().parents[3] / "mendel-forge" / "tests"
        root = forge_tests / "fixtures" / "pegi3s"
        source = Pegi3sSource()
        source.sync = lambda cache: Snapshot(source="pegi3s", commit="fixture", root=root)
        return source


def test_pegi3s_is_a_second_source_listed_but_not_forgeable(client):
    """pegi3s read from its metadata (#65): its tools are listed like nf-core's and filtered by
    source, but only a source that ships a Nextflow module can be forged from."""
    catalogue.run_sync(_Pegi3sFixture())
    page = _page(client, source="pegi3s", limit=200)
    assert sorted(row["path"] for row in page["rows"]) == ["fastqc", "mafft", "oldtool"]
    assert not any(row["forgeable"] for row in page["rows"])
    assert page["counts"]["sources"]["pegi3s"] == page["total"]
    nf = _page(client, source="nf-core", limit=200)
    assert nf["rows"] and all(row["forgeable"] for row in nf["rows"])
    both = _page(client, source=["nf-core", "pegi3s"], limit=200)
    assert both["total"] == page["total"] + nf["total"]
    mafft = next(row for row in _page(client, q="mafft")["rows"] if row["source"] == "pegi3s")
    assert mafft["tool_version"] == "7.526" and mafft["formats_in"] == ["fasta"]


def test_forging_a_pegi3s_tool_is_refused_with_its_reason(client, monkeypatch):
    from mendel_api.settings import settings

    monkeypatch.setattr(settings, "forge", True)
    catalogue.run_sync(_Pegi3sFixture())
    answer = client.post("/api/forge/proposals",
                         json={"kind": "import", "source": "pegi3s", "path": "mafft"})
    assert answer.status_code == 422, answer.text
    assert "MF0533" in answer.text


def test_the_flow_follows_the_source_filter(client):
    shown = {"show_reads": ["gff"], "show_makes": ["bam", "log"]}
    assert client.get("/api/forge/catalogue/flow", params=shown).json(), "nf-core has these"
    none = client.get("/api/forge/catalogue/flow", params={**shown, "source": "pegi3s"}).json()
    assert none == [], "no pegi3s tool joins them"


def test_opening_the_registry_refreshes_what_is_a_day_old(client, monkeypatch):
    """The page asks on opening; the server decides. The catalogue syncs only when a source is
    due, and the installation checks for a newer registry release each time."""
    from datetime import UTC, datetime, timedelta

    queued = []

    async def enqueue(name, **kwargs):
        queued.append(name)
        return True

    monkeypatch.setattr(jobs, "enqueue", enqueue)
    monkeypatch.setattr(catalogue, "SOURCES", ("nf-core",))
    assert client.post("/api/forge/catalogue/refresh").json() == {"syncing": False}
    assert queued == ["follow_registry_releases"]
    queued.clear()
    later = datetime.now(UTC) + timedelta(days=2)
    monkeypatch.setattr(catalogue, "_now", lambda: later)
    assert client.post("/api/forge/catalogue/refresh").json() == {"syncing": True}
    assert sorted(queued) == ["follow_registry_releases", "sync_catalogue_job"]
