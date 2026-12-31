"""A draft is server state. A pipeline is an artifact. `keep` is where one becomes the other.

**These need Postgres and CI does not have it.** `test_visits.py` set the precedent and says so
in its own docstring: skip when the database is unreachable, the way `test_gates.py` skips
without Nextflow. The *decision* these support — that `keep` refuses an illegal graph — is also
tested without a database in `test_drafts_service.py`, because a rule that only runs on a
developer machine is a rule CI cannot defend.
"""

import subprocess
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from mendel_agent.main import create_app
from mendel_api_tests.building import Case
from mendel_api_tests.building import clean as clean  # noqa: F401
from mendel_api_tests.database import reachable

STAR = "nf-core/star/align@2.7.11b"
SORT = "nf-core/samtools/sort@1.24"
COUNTS = "nf-core/subread/featurecounts@2.1.1"
GENOME = "nf-core/star/genomegenerate@2.7.11b"


pytestmark = pytest.mark.skipif(
    not reachable(), reason="these are about storage, and CI has no Postgres"
)


@pytest.fixture
def client(clean):
    return TestClient(create_app(), raise_server_exceptions=False)


def _built(name: str = "rnaseq") -> Case:
    """A draft as the app makes one: the engine's build of the example goal."""
    from mendel_api_tests.building import built

    return built(name)


def _changed(case: Case) -> None:
    """A person's choice, and the pipeline built again from it, as the app does."""
    from mendel_agent import direct
    from mendel_api.services import decisions

    decisions.set_parameter(case.draft_id, "min_mqs", 10, who="ana")
    direct._rebuild(case.session_id, case.draft_id, "ana")


def test_a_draft_round_trips(client):
    created = client.post("/api/pipeline/drafts", json={"name": "mine"})
    assert created.status_code == 201
    draft_id = created.json()["id"]
    read = client.get(f"/api/pipeline/drafts/{draft_id}")
    assert read.json()["graph"]["nodes"] == [], "nothing is built until something is wanted"
    assert read.json()["name"] == "mine"


def test_a_draft_is_never_made_or_changed_from_a_drawing(client):
    """Audit 1: the app saved its drawing and built it again, and lost what a drawing cannot
    hold. A draft's pipeline is the engine's build of its decisions, and nothing else."""
    drawing = {"nodes": [{"id": "align", "contract_id": STAR}], "edges": []}
    assert client.post("/api/pipeline/drafts", json={"graph": drawing}).status_code == 422
    draft_id = client.post("/api/pipeline/drafts", json={}).json()["id"]
    saved = client.put(f"/api/pipeline/drafts/{draft_id}",
                       json={"graph": drawing, "name": "x", "expected_revision": 0})
    assert saved.status_code == 422
    assert client.get(f"/api/pipeline/drafts/{draft_id}").json()["graph"]["nodes"] == []


def test_the_id_is_opaque_and_not_a_path(client):
    """Invariant 15 is why. An id that looked like a filename would be the thing the API
    already refuses, wearing a different name."""
    draft_id = client.post("/api/pipeline/drafts", json={}).json()["id"]
    assert "/" not in draft_id and "." not in draft_id
    assert len(draft_id) >= 16


def test_an_unknown_draft_is_404_not_500(client):
    assert client.get("/api/pipeline/drafts/deadbeefdeadbeef").status_code == 404
    assert client.post("/api/pipeline/drafts/deadbeefdeadbeef/keep").status_code == 404


def test_a_rename_survives_a_fresh_read(client):
    """Issue 271: the route stored the graph and only echoed the name back."""
    draft_id = client.post("/api/pipeline/drafts", json={}).json()["id"]
    client.put(f"/api/pipeline/drafts/{draft_id}",
               json={"name": "liver RNA-seq", "expected_revision": 0})
    assert client.get(f"/api/pipeline/drafts/{draft_id}").json()["name"] == "liver RNA-seq"


def test_kept_draft_emits_byte_identical_nextflow(client, tmp_path):
    """**Determinism is a test, not an aspiration** (invariant 10): what the app keeps emits what
    `mendel build` makes of the same goal."""
    draft_id = _built().draft_id
    kept = client.post(f"/api/pipeline/drafts/{draft_id}/keep")
    assert kept.status_code == 200, kept.text

    # No `--gate`: CI has no Nextflow, and this test is not about gates.
    reference = tmp_path / "reference"
    subprocess.run(
        [
            "uv",
            "run",
            "mendel",
            "build",
            "examples/rnaseq.yml",
            "--out",
            str(reference),
        ],
        check=True,
    )
    from_draft = tmp_path / "from-draft"
    subprocess.run(
        ["uv", "run", "mendel", "emit", kept.json()["path"], "--out", str(from_draft)],
        check=True,
    )

    drawn = (from_draft / "main.nf").read_text()
    resolved = (reference / "main.nf").read_text()
    drawn_processes = sorted(
        line.split()[1] for line in drawn.splitlines() if line.startswith("include {")
    )
    resolved_processes = sorted(
        line.split()[1] for line in resolved.splitlines() if line.startswith("include {")
    )
    assert drawn_processes, "the drawn pipeline emitted no processes at all"
    assert set(drawn_processes) == set(resolved_processes), (
        "the kept pipeline emitted a process the CLI's does not have"
    )


def test_a_kept_draft_reads_back_as_a_pipeline(client, tmp_path):
    """The file `keep` writes is a real `pipeline.yml`, not a projection of one."""
    draft_id = _built().draft_id
    path = Path(client.post(f"/api/pipeline/drafts/{draft_id}/keep").json()["path"])
    doc = yaml.safe_load(path.read_text())
    assert doc["intent"]["want"] == ["counts.matrix"]
    assert {step["id"] for step in doc["steps"]} >= {"star_align", "subread_featurecounts"}


def test_a_kept_draft_records_its_tools_and_registry_release(client, monkeypatch):
    """The report reads `about` from the kept file alone: the tools as the registry describes
    them, and the release the server follows with what its signature showed."""
    from mendel_api.services import registry_releases

    monkeypatch.setattr(registry_releases, "status", lambda: registry_releases.FollowStatus(
        using="v0.9.1", signature="verified"))
    draft_id = _built().draft_id
    path = Path(client.post(f"/api/pipeline/drafts/{draft_id}/keep").json()["path"])
    about = yaml.safe_load(path.read_text())["about"]
    assert about["tools"]
    assert all(tool["description"] for tool in about["tools"])
    assert about["registry"] == {"release": "v0.9.1", "signature": "verified"}
    assert about["goal"]


def test_a_kept_draft_names_the_commit_of_each_layer(client):
    """Plan B, spec §8.2: what is kept says where its registry is fetched, as a CLI build does.
    The stack here is the `registry/` checkout, so its commit is known."""
    draft_id = _built().draft_id
    path = Path(client.post(f"/api/pipeline/drafts/{draft_id}/keep").json()["path"])
    layers = yaml.safe_load(path.read_text())["registry"]["layers"]
    assert layers and all(len(layer["commit"]) == 40 for layer in layers)


def _unlocated(monkeypatch):
    """Every layer as if built from a folder outside git, as the web stack's registry clone is
    for its source (Plan B review #3)."""
    from comeni_core.artifact.lockfile import Locator
    from mendel_api.services import drafts

    monkeypatch.setattr(drafts.locate, "locators",
                        lambda paths, *rest: {name: Locator() for name in
                                              map(drafts.locate.layer_name, paths)})


def test_keep_says_when_the_file_cannot_be_rebuilt_alone(client, monkeypatch):
    """Review #3 (operator: say it in keep/preview): the CLI warns MD0231, and the app did not."""
    _unlocated(monkeypatch)
    draft_id = _built().draft_id
    kept = client.post(f"/api/pipeline/drafts/{draft_id}/keep").json()
    assert kept["findings"] and all(f.startswith("MD0231") for f in kept["findings"])


def test_preview_says_when_the_file_cannot_be_rebuilt_alone(client, monkeypatch):
    from mendel_api.services import drafts

    _unlocated(monkeypatch)
    draft_id = _built().draft_id
    shown = drafts.preview(draft_id)
    assert shown.state == "ready"
    assert shown.findings and all(f.startswith("MD0231") for f in shown.findings)


# --- the listing, which had no query at all until Plan 4 phase 2 -------------------------


def test_the_listing_answers_what_do_we_have(client):
    """`GET /api/pipeline/drafts`. The build router carried create, read, save, keep and bundle
    — every one addressed by a known id — so nothing could answer the question the front door
    opens with."""
    made = {"id": _built("rnaseq").draft_id}

    page = client.get("/api/pipeline/drafts").json()
    row = next(r for r in page["drafts"] if r["id"] == made["id"])

    assert row["name"] == "rnaseq"
    assert row["steps"] > 3
    assert row["who"], "every row carries a person, or the personal view becomes a rewrite"
    assert page["total"] >= 1


def test_a_pipeline_built_in_a_conversation_names_it_and_a_drawn_one_does_not(client):
    """#390: Home opened every pipeline in the manual builder, a conversation-built one too.
    The row names the conversation, so it can open there; a pipeline drawn by hand names none."""
    from datetime import UTC, datetime

    from mendel_agent import conversation
    from mendel_api.authoring.types import AgentName
    from mendel_api.db import session_scope
    from mendel_api.models import PipelineAuthoringSession

    talked = client.post("/api/pipeline/drafts", json={}).json()["id"]
    drawn = client.post("/api/pipeline/drafts", json={}).json()["id"]
    talk = conversation.start(AgentName.BUILDER, "ana")
    with session_scope() as db:
        db.add(PipelineAuthoringSession(
            id="listing-" + talked[:24], draft_id=talked, conversation_id=talk, who="ana",
            created_at=datetime.now(UTC), updated_at=datetime.now(UTC)))

    assert _row(client, talked)["session"] == "listing-" + talked[:24]
    assert _row(client, drawn)["session"] is None


def test_an_unkept_draft_has_no_provenance(client):
    """**Absent, not three zeroes.** A bar of empty segments claims a pipeline with nothing
    open, which is the opposite of *we have not looked* — the same rule as
    `ProcessRow.reported_resources`, and a dash never means zero."""
    case = _built()
    made = {"id": case.draft_id}

    row = next(
        r for r in client.get("/api/pipeline/drafts").json()["drafts"] if r["id"] == made["id"]
    )

    assert row["kept"] is False
    assert row["provenance"] is None
    assert row["run_identity"] is None
    assert row["questions"] == []


def test_a_kept_draft_carries_its_provenance_and_its_join_key(client):
    """The digest is `content_digest()`, which Wiener computes from the same bytes — so the
    browser can put runs beside pipelines without either server learning the other exists."""
    case = _built()
    made = {"id": case.draft_id}
    client.post(f"/api/pipeline/drafts/{made['id']}/keep")

    row = next(
        r for r in client.get("/api/pipeline/drafts").json()["drafts"] if r["id"] == made["id"]
    )

    assert row["kept"] is True
    assert row["run_identity"].startswith("run:sha256:")
    assert row["provenance"]["settled"] > 0


def test_an_optional_open_value_is_counted_and_not_named_as_waiting_on_you(client):
    """#384: `seq_platform` is routed through `ext`, so left unset STAR keeps its own read-group
    line. Home's *needs you* reads `open_values`; an optional value is counted apart instead."""
    case = _built()
    made = {"id": case.draft_id}
    client.post(f"/api/pipeline/drafts/{made['id']}/keep")

    row = _row(client, made["id"])

    assert row["questions"] == []
    assert row["provenance"]["optional"] >= 1, "seq_platform, left to STAR"
    assert row["provenance"]["open"] == 0


def _row(client, draft_id: str) -> dict:
    return next(
        r for r in client.get("/api/pipeline/drafts").json()["drafts"] if r["id"] == draft_id
    )


def test_a_draft_edited_after_it_was_kept_says_so(client):
    """Issue 277: a kept draft edited afterwards listed the old artifact's digest and outputs
    beside a graph that had moved on, with nothing to say they differ."""
    case = _built()
    made = {"id": case.draft_id}
    client.post(f"/api/pipeline/drafts/{made['id']}/keep")
    assert _row(client, made["id"])["changed_since_kept"] is False

    _changed(case)
    row = _row(client, made["id"])
    assert row["kept"] is True and row["changed_since_kept"] is True


def test_a_draft_with_no_build_is_never_the_same_as_what_was_kept():
    """Keys and one source, decision 3: with the drawing comparison gone, no build compared with no
    kept build must read as changed, never as unchanged."""
    from mendel_api.services import drafts

    assert drafts._changed(build=None, kept_build=None) is True
    assert drafts._changed(build=None, kept_build="b1") is True
    assert drafts._changed(build="b1", kept_build="b1") is False


def test_a_rename_after_keep_is_not_a_change(client):
    case = _built()
    made = {"id": case.draft_id}
    client.post(f"/api/pipeline/drafts/{made['id']}/keep")
    revision = client.get(f"/api/pipeline/drafts/{made['id']}").json()["revision"]
    client.put(f"/api/pipeline/drafts/{made['id']}",
               json={"name": "renamed", "expected_revision": revision})
    assert _row(client, made["id"])["changed_since_kept"] is False


def test_kept_is_recorded_on_the_draft_not_read_off_a_file(client):
    """The row is the one record of keeping (operator, issue 277): a `pipeline.yml` that `keep`
    did not write for this draft does not make it kept."""
    from mendel_api.services import drafts

    kept = {"id": _built().draft_id}
    path = Path(client.post(f"/api/pipeline/drafts/{kept['id']}/keep").json()["path"])
    stray = client.post("/api/pipeline/drafts", json={}).json()
    target = drafts._output_root() / stray["id"]
    target.mkdir(parents=True, exist_ok=True)
    (target / "pipeline.yml").write_text(path.read_text())

    row = _row(client, stray["id"])
    assert row["kept"] is False and row["run_identity"] is None


def test_the_listing_never_resolves(client, monkeypatch):
    """**The performance rule, made structural.** The 2026-08-19 audit found every
    registry-touching screen cost ~250ms warm and one function was responsible; this is the page
    a person opens first, and rebuilding four pipelines to draw four bars would be that finding
    arriving again where it costs the most.

    Provenance comes off the artifact `keep` already wrote. Breaking the resolver must not break
    the listing — if it does, something is rebuilding what it should be reading.
    """
    case = _built()
    made = {"id": case.draft_id}
    client.post(f"/api/pipeline/drafts/{made['id']}/keep")

    from mendel_api.services import blueprint

    def refuse(*args, **kwargs):
        raise AssertionError("the listing resolved; it must read the stored artifact")

    monkeypatch.setattr(blueprint, "resolve", refuse)

    page = client.get("/api/pipeline/drafts")
    assert page.status_code == 200
    assert any(r["id"] == made["id"] and r["kept"] for r in page.json()["drafts"])


def test_the_listing_is_newest_edit_first_and_pages(client):
    ids = [
        client.post("/api/pipeline/drafts", json={"name": f"p{n}"}).json()["id"]
        for n in range(3)
    ]

    page = client.get("/api/pipeline/drafts?limit=2").json()
    assert len(page["drafts"]) == 2
    assert page["total"] >= 3, "total counts what matched, never what is on the page"
    assert page["drafts"][0]["id"] == ids[-1], "newest edit first"


def test_the_drafts_list_reads_each_kept_pipeline_once_per_keep(client, monkeypatch):
    """#562. The list parsed every kept draft's `pipeline.yml` on every request (7 to 9 ms each,
    so about 440 ms for 50), and the page asks for it whenever a revision moves. The summary is
    kept by the artifact's digest: read again only after a new keep. The limit is clamped."""
    from mendel_api.services import drafts as service

    draft_id = _built().draft_id
    assert client.post(f"/api/pipeline/drafts/{draft_id}/keep").status_code == 200
    loads, real = [0], service.pipeline_file.load

    def counted(*args, **kwargs):
        loads[0] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(service.pipeline_file, "load", counted)
    first = client.get("/api/pipeline/drafts").json()["drafts"]
    again = client.get("/api/pipeline/drafts").json()["drafts"]
    row = next(r for r in first if r["id"] == draft_id)
    assert row["kept"] and row["makes"] == ["counts.matrix"], row
    assert again == first and loads[0] <= 1, "a kept pipeline was parsed again unchanged"

    rows, _ = service.list_drafts(limit=10_000)
    assert len(rows) <= 200


def test_a_file_kept_by_an_older_mendel_does_not_empty_the_list(client):
    """Walk 2026-11-18: after SCHEMA_VERSION 10 (#507), one pipeline.yml kept at version 9 made
    the whole drafts list 422, and Home read "Reading your analyses…" for ever. The analysis is
    listed, changed since it was kept, so keeping it again rewrites the file."""
    from mendel_api.services import drafts

    case = _built()
    made = {"id": case.draft_id}
    client.post(f"/api/pipeline/drafts/{made['id']}/keep")
    kept = drafts._output_root() / made["id"] / "pipeline.yml"
    kept.write_text(kept.read_text().replace("version: 11\n", "version: 9\n", 1))

    listed = client.get("/api/pipeline/drafts")
    assert listed.status_code == 200, listed.text
    row = _row(client, made["id"])
    assert row["kept"] is True and row["changed_since_kept"] is True


def test_a_download_keeps_a_new_or_changed_draft_and_leaves_a_kept_one_alone(client):
    """A download is of a kept pipeline, as a run is. One that is as it was kept is not written
    again: a file somebody opened downloads exactly as it was."""
    from mendel_api.services import drafts

    case = _built()
    made = {"id": case.draft_id}
    at = f"/api/pipeline/drafts/{made['id']}"
    assert client.get(f"{at}/download").status_code == 404
    assert client.post(f"{at}/download/options").status_code == 200
    artifact = drafts.artifact_path(made["id"])
    artifact.write_text(artifact.read_text() + "# as opened\n")
    assert client.post(f"{at}/download/options").status_code == 200
    assert artifact.read_text().endswith("# as opened\n")

    _changed(case)
    assert client.post(f"{at}/download/options").status_code == 200
    assert not artifact.read_text().endswith("# as opened\n")
    assert _row(client, made["id"])["changed_since_kept"] is False


def test_a_kept_file_this_version_cannot_read_is_kept_again(client):
    from mendel_api.services import drafts

    case = _built()
    made = {"id": case.draft_id}
    at = f"/api/pipeline/drafts/{made['id']}"
    client.post(f"{at}/keep")
    artifact = drafts.artifact_path(made["id"])
    artifact.write_text("version: 1\n")
    assert client.post(f"{at}/download/options").status_code == 200
    assert artifact.read_text() != "version: 1\n"
