"""What is known of a sample stays with its files, and what runs is what was measured (audits 2 and
3, 2026-12-20)."""

import importlib.util
import os

import pytest
from comeni_core import yaml_strict
from comeni_core.artifact.pipeline import Pipeline
from comeni_core.data.dataset import Dataset
from comeni_core.data.key import is_key
from mendel_api.db import session_scope
from mendel_api.models import AnalysisData
from mendel_api.services import drafts as draft_service
from mendel_api.services.data import scan as scanning
from mendel_api.services.data import stored
from mendel_api_tests.building import clean as clean  # noqa: F401
from mendel_api_tests.data import PAIR, dataset, draft, ids, pairs, tick, view
from mendel_api_tests.database import reachable
from support.paths import ROOT

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")
SAVED = ROOT / "tests/fixtures/saved-pipeline/pipeline.yml"


def _scanned(client, *folders) -> str:
    d = draft(client)
    tick(client, d, *folders)
    scanning.scan(d, who="ana")
    return d


def _dataset(d) -> Dataset:
    with session_scope() as db:
        return stored.dataset(db.get(AnalysisData, d))


def _said(client, d) -> dict[str, tuple[str, bool]]:
    """Each sample's condition and whether it is left out, by the folder its files are in."""
    got = view(client, d)
    return {s["files"][0].rsplit("/", 2)[1]: (got["columns"]["condition"].get(s["id"], ""),
                                              s["left_out"]) for s in got["samples"]}


def test_labels_stay_with_their_files_when_folders_change(clean, client, root):
    """D2: untick the first folder and *control* landed on the treated sample."""
    control, treated = pairs(root / "control", "reads"), pairs(root / "treated", "reads")
    d = _scanned(client, control, treated)
    who = {s["files"][0].rsplit("/", 2)[1]: s["id"] for s in view(client, d)["samples"]}
    client.put(f"/api/data/{d}/columns", json={"name": "condition", "values": {
        who["control"]: "control", who["treated"]: "treated"}})
    client.post(f"/api/data/{d}/fixes", json={"kind": "leave_out", "sample": who["control"]})
    assert _said(client, d) == {"control": ("control", True), "treated": ("treated", False)}
    tick(client, d, treated)
    scanning.scan(d, who="ana")
    assert _said(client, d) == {"treated": ("treated", False)}
    tick(client, d, control, treated)
    scanning.scan(d, who="ana")
    assert _said(client, d) == {"control": ("control", True), "treated": ("treated", False)}


def test_labels_follow_the_files_into_a_pair_and_back(clean, client, root):
    folder = pairs(root / "a", "Y1", "Y2")
    (folder / "Y4_R1.fastq.gz").write_bytes(PAIR[0].read_bytes())
    (folder / "Y4_2.fq.gz").write_bytes(PAIR[1].read_bytes())
    d = _scanned(client, folder)
    half = ids(client, d)["Y4_R1"]
    client.put(f"/api/data/{d}/columns", json={"name": "condition", "values": {half: "wt"}})
    joined = client.post(f"/api/data/{d}/fixes",
                         json={"kind": "use_file", "sample": half, "file": "Y4_2.fq.gz"}).json()
    both = next(s for s in joined["samples"] if s["name"] == "Y4")
    assert joined["columns"] == {"condition": {both["id"]: "wt"}} and both["id"] != half
    assert joined["fixes"][0]["name"] == "Y4_R1"
    scanning.scan(d, who="ana")
    assert view(client, d)["columns"] == joined["columns"]
    undone = client.delete(f"/api/data/{d}/fixes/0").json()
    assert undone["columns"] == {"condition": {half: "wt"}}


def test_a_link_is_read_under_its_own_name(clean, client, root):
    """D5: a folder of links called `patientA_R1.fq.gz` became sample `L7_0001`."""
    store, study = pairs(root / "store", "L7_0001"), root / "study"
    study.mkdir()
    for n in (1, 2):
        os.symlink(store / f"L7_0001_R{n}.fq.gz", study / f"patientA_R{n}.fq.gz")
    d = _scanned(client, study)
    [sample] = _dataset(d).samples
    assert sample.name == "patientA"
    assert [f.name for f in sample.files] == ["patientA_R1.fq.gz", "patientA_R2.fq.gz"]
    assert sample.paths == [str(store / f"L7_0001_R{n}.fq.gz") for n in (1, 2)]
    # Split and paired again from what is stored, it is still one folder's.
    client.put(f"/api/data/{d}/rule", json={"pattern": "{sample}.fq.gz"})
    scanning.scan(d, who="ana")
    assert sorted(ids(client, d)) == ["patientA_R1", "patientA_R2"]


def test_one_pair_linked_from_two_folders_is_two_samples_only_by_name(clean, client, root):
    store = pairs(root / "store", "L7")
    for folder, name in (("a", "wt"), ("b", "ko")):
        (root / folder).mkdir()
        for n in (1, 2):
            os.symlink(store / f"L7_R{n}.fq.gz", root / folder / f"{name}_R{n}.fq.gz")
    d = _scanned(client, root / "a", root / "b")
    assert sorted(ids(client, d)) == ["ko", "wt"] and len(set(ids(client, d).values())) == 2


def test_a_file_that_changed_is_named_and_not_sent(clean, client, root, monkeypatch):
    """D3: it was sent with facts that described the old one."""
    folder = pairs(root / "a", "Y1")
    d = _scanned(client, folder)
    monkeypatch.setattr(draft_service, "artifact_path", lambda _: SAVED)

    def reads() -> str | None:
        missing = client.get(f"/api/data/{d}/bindings").json()["missing"]
        return next((m["why"] for m in missing if m["channel"] == "reads"), None)

    assert reads() is None
    changed = folder / "Y1_R2.fq.gz"
    changed.write_bytes(PAIR[0].read_bytes())
    assert reads() == "Y1_R2.fq.gz changed after it was read: press Read again on Data"
    scanning.scan(d, who="ana")
    assert reads() is None


def test_folders_that_were_never_read_are_not_answered_by_the_old_ones(clean, client, root,
                                                                       monkeypatch):
    d = _scanned(client, pairs(root / "a", "Y1"))
    monkeypatch.setattr(draft_service, "artifact_path", lambda _: SAVED)
    tick(client, d, pairs(root / "b", "Y2"))

    def broken(*_args, **_kwargs):
        raise OSError("the disk is gone")

    with monkeypatch.context() as patched:
        patched.setattr(scanning, "_files", broken)
        scanning.scan(d, who="ana")
    assert list(ids(client, d)) == ["Y1"]
    got = client.get(f"/api/data/{d}/bindings").json()
    assert got["params"] == {} and "have not been read" in got["missing"][0]["why"]


def test_no_unsafe_name_leaves_for_a_run(clean, client, root):
    """I1: `S1$(id -u)` ran as a command in every tool's script."""
    from mendel_api.services.data.bindings import bind

    d = _scanned(client, pairs(root / "a", "S1$(id -u)", "my sample", "S1"))
    data = _dataset(d)
    pipeline = Pipeline.model_validate(yaml_strict.load(SAVED))
    rows = bind(pipeline.model_copy(update={"channels": [
        c for c in pipeline.channels if c.grain.value == "sample"]}), data).params["input"]
    assert len(rows) == 3 and all(is_key(row["sample"]) for row in rows)
    assert {s.name: s.key for s in data.samples}["S1"] == "S1"
    assert {s["name"] for s in view(client, d)["samples"]} == {"S1$(id -u)", "my sample", "S1"}


def _migration():
    path = (ROOT / "packages/mendel-api/migrations/versions/"
            "c5e8d2a71f94_data_has_identity.py")
    spec = importlib.util.spec_from_file_location("data_has_identity", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_data_kept_by_names_moves_to_the_samples_that_have_them_now(clean, client, root):
    folder = pairs(root / "a", "Y1")
    (folder / "Y4_R1.fastq.gz").write_bytes(PAIR[0].read_bytes())
    (folder / "Y4_2.fq.gz").write_bytes(PAIR[1].read_bytes())
    paths = [str(folder / n) for n in ("Y1_R1.fq.gz", "Y1_R2.fq.gz", "Y4_R1.fastq.gz",
                                       "Y4_2.fq.gz")]
    old = {
        "files": [{"path": p, "name": p.rsplit("/", 1)[1], "size": 5, "recognised": "fastq.reads",
                   "sample": "Y1" if "Y1" in p else "Y4", "used_as": None, "left_out": False}
                  for p in paths],
        "samples": [{"name": "Y1", "files": paths[:2], "outcome": "measured", "left_out": True,
                     "type_id": "fastq.reads", "facts": [], "key": "sha256:old"},
                    {"name": "Y4", "files": paths[2:], "outcome": "measured", "left_out": False,
                     "type_id": "fastq.reads", "facts": []}],
        "references": [{"path": str(folder / "g.fa"), "name": "g.fa", "type_id": "genome.fasta",
                        "origin": "you", "reason": None, "facts": [], "measured": True}],
        "fixes": [{"kind": "use_file", "sample": "Y4_R1", "file": "Y4_2.fq.gz",
                   "measurement": None, "by": "you", "reason": None},
                  {"kind": "leave_out", "sample": "Y1", "file": None, "measurement": None,
                   "by": "ai", "reason": "odd"}],
        "columns": {"condition": {"Y1": "wt", "Y4": "ko", "gone": "x"}},
    }
    d = _scanned(client, folder)
    with session_scope() as db:
        row = db.get(AnalysisData, d)
        for name, value in _migration().moved(old).items():
            setattr(row, name, value)

    def condition() -> dict:
        data = _dataset(d)
        return {s.name: (data.label("condition", s), s.left_out, len(s.files))
                for s in data.samples}

    expected = {"Y1": ("wt", True, 2), "Y4": ("ko", False, 2)}
    assert condition() == expected
    scanning.scan(d, who="ana")  # read again, it is the same data, and now has stamps
    assert condition() == expected
    assert all(f.stamp for s in _dataset(d).samples for f in s.files)


def test_one_file_twice_is_listed_once(root):
    from mendel_api_tests.data import sample

    one, two = sample("a", ["/d/x"]), sample("b", ["/d/y"])
    assert [f.at for f in dataset([one, two, sample("c", ["/d/x", "/d/z"])]).files] == [
        "/d/x", "/d/y", "/d/z"]
