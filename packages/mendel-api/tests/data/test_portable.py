"""An analysis's data as a download carries it: the same inputs a run is sent, each file under
`data/` and named by its path there, so nothing says where it was on this machine."""

import csv
import io

import pytest
from comeni_core import yaml_strict
from comeni_core.artifact.pipeline import Pipeline
from mendel_api.services.data.bindings import Bindings, bind
from mendel_api.services.data.portable import references, samples
from support.paths import ROOT

SAVED = yaml_strict.load(ROOT / "tests/fixtures/pipeline-v11/pipeline.yml")
RNASEQ = Pipeline.model_validate({**SAVED, "input_form": "samplesheet"})
DIRECT = Pipeline.model_validate({**SAVED, "input_form": "direct"})


def _file(path, text="x") -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return str(path)


def _sample(name, files):
    return {"name": name, "files": files, "type_id": "fastq.reads", "left_out": False, "facts": []}


def _reference(path, type_id):
    return {"path": path, "name": path.rsplit("/", 1)[1], "type_id": type_id, "origin": "you"}


@pytest.fixture
def root(tmp_path):
    folder = tmp_path / "lab-data"
    folder.mkdir()
    return folder


@pytest.fixture
def refs(root):
    return [_reference(_file(root / "refs/genes.gtf", "gtf"), "annotation.gtf"),
            _reference(_file(root / "refs/genome.fasta", "fasta"), "genome.fasta")]


def _pair(root, folder, name="reads"):
    return [_file(root / folder / f"{name}_R{n}.fq.gz", f"{folder}{n}") for n in (1, 2)]


def _read(entry) -> str:
    return (entry.source if isinstance(entry.source, bytes) else entry.source.read_bytes()).decode()


def _by_name(placed) -> dict:
    return {e.name: e for e in placed.entries}


def test_sheet_and_answers_name_files_relatively(root, refs):
    bound = bind(RNASEQ, [_sample("Y1", _pair(root, "a", "Y1"))], refs)
    assert bound.missing == []
    got = samples(RNASEQ, bound, [root])
    held = _by_name(got)
    assert (got.refused, got.count) == (None, 1)
    assert got.answers == {"input": "data/samplesheet.csv"}
    [row] = csv.DictReader(io.StringIO(_read(held["data/samplesheet.csv"])))
    assert row["sample"] == "Y1"
    assert row["reads_1"] == "data/samples/Y1_R1.fq.gz"
    assert _read(held[row["reads_2"]]) == "a2"
    others = references(RNASEQ, bound, [root])
    assert others.answers == {"gtf": "data/references/genes.gtf",
                              "fasta": "data/references/genome.fasta"}
    assert others.count == 2
    for entry in [*got.entries, *others.entries]:
        assert str(root) not in entry.name
        if isinstance(entry.source, bytes):
            assert str(root) not in entry.source.decode()


def test_same_named_files_are_both_kept(root, refs):
    bound = bind(RNASEQ, [_sample("A", _pair(root, "one")), _sample("B", _pair(root, "two"))], refs)
    held = _by_name(samples(RNASEQ, bound, [root]))
    assert _read(held["data/samples/reads_R1.fq.gz"]) == "one1"
    assert _read(held["data/samples/B_reads_R1.fq.gz"]) == "two1"
    rows = list(csv.DictReader(io.StringIO(_read(held["data/samplesheet.csv"]))))
    assert [_read(held[r["reads_2"]]) for r in rows] == ["one2", "two2"]


def test_same_named_references_are_both_kept(root):
    bound = Bindings(params={"fasta": _file(root / "a/ref.fa", "a"),
                             "gtf": _file(root / "b/REF.fa", "b")})
    got = references(RNASEQ, bound, [root])
    held = _by_name(got)
    # Told apart ignoring case: macOS and Windows would unpack one over the other.
    assert len({name.lower() for name in held}) == 2
    assert {p: _read(held[at]) for p, at in got.answers.items()} == {"fasta": "a", "gtf": "b"}


def test_one_file_used_twice_is_stored_once(root):
    one = _file(root / "ref.fa")
    got = references(RNASEQ, Bindings(params={"fasta": one, "gtf": one}), [root])
    assert len(got.entries) == 1 and got.count == 1
    assert got.answers["fasta"] == got.answers["gtf"]


def test_references_alone_leave_the_samplesheet_out(root, refs):
    bound = bind(RNASEQ, [_sample("Y1", _pair(root, "a"))], refs)
    got = references(RNASEQ, bound, [root])
    assert "input" not in got.answers
    assert all(e.name.startswith("data/references/") for e in got.entries)


def test_optional_inputs_left_empty_stay_empty(root, refs):
    bound = bind(RNASEQ, [_sample("Y1", _pair(root, "a"))], refs)
    bound.params["extra"] = ""
    assert "extra" not in references(RNASEQ, bound, [root]).answers


@pytest.mark.parametrize("which", [samples, references])
def test_data_that_does_not_answer_the_pipeline_is_refused(which, root):
    bound = bind(RNASEQ, [_sample("Y1", _pair(root, "a"))], [])
    got = which(RNASEQ, bound, [root])
    assert got.entries == [] and got.answers == {}
    assert "no reference is annotation.gtf" in got.refused


@pytest.mark.parametrize("which", [samples, references])
def test_nothing_kept_is_refused(which, root):
    assert which(None, bind(None, [], []), [root]).refused.startswith("keep the pipeline")


def test_cloud_files_are_refused(root):
    cloud = Bindings(params={"input": [{"sample": "A", "reads_1": "s3://b/1.fq",
                                        "reads_2": "s3://b/2.fq"}], "fasta": "az://b/x.fa"})
    assert "cloud storage" in samples(RNASEQ, cloud, [root]).refused
    assert "cloud storage" in references(RNASEQ, cloud, [root]).refused


def test_a_direct_pipelines_samples_are_refused_and_its_references_are_not(root, refs):
    bound = bind(DIRECT, [_sample("Y1", _pair(root, "a"))], refs)
    assert "rebuild the pipeline" in samples(DIRECT, bound, [root]).refused
    assert references(DIRECT, bound, [root]).refused is None


def test_a_link_out_of_the_data_folders_is_refused(root, tmp_path):
    secret = _file(tmp_path / "secret.txt")
    link = root / "genes.gtf"
    link.symlink_to(secret)
    got = references(RNASEQ, Bindings(params={"gtf": str(link)}), [root])
    assert "MI0221" in got.refused and got.entries == []


def test_a_folder_given_as_a_reference_is_refused(root):
    (root / "index").mkdir()
    got = references(RNASEQ, Bindings(params={"index": str(root / "index")}), [root])
    assert "is a folder" in got.refused


def test_none_to_carry_says_so(root):
    assert samples(RNASEQ, Bindings(params={"input": ""}), [root]).refused
    assert references(RNASEQ, Bindings(params={"input": []}), [root]).refused
