"""What runs has one identity, taken from the bytes that run."""

from comeni_core.artifact.bundle import Bundle
from support.contracts import every_field_counts, survives_storage

FILES = {"main.nf": b"workflow {}", "nextflow.config": b"params {}",
         "modules/nf-core/star/align/main.nf": b"process STAR {}"}


def _of(**changed) -> Bundle:
    return Bundle.of({**FILES, **changed}.items())


def test_the_contracts_hold():
    every_field_counts(_of())
    survives_storage(_of())


def test_a_changed_added_or_missing_file_is_another_bundle():
    base = _of()
    changed = _of(**{"modules/nf-core/star/align/main.nf": b"process STAR { other }"})
    added = _of(**{"modules/x/main.nf": b""})
    missing = Bundle.of([(n, b) for n, b in FILES.items() if n != "nextflow.config"])
    assert len({base.identity, changed.identity, added.identity, missing.identity}) == 4
    assert changed.differs(base) == ["modules/nf-core/star/align/main.nf"]
    assert added.differs(base) == ["modules/x/main.nf"]
    assert missing.differs(base) == ["nextflow.config"]


def test_what_does_not_run_changes_nothing():
    """A report, a README and the pipeline's own file, with its reasons and reviews."""
    assert _of(**{"report.html": b"x", "README.md": b"y", "pipeline.yml": b"z",
                  "test-samplesheet.csv": b"a"}).identity == _of().identity


def test_a_folder_holds_the_same_bundle_as_its_files(tmp_path):
    for name, data in FILES.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(data)
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "main.nf").write_bytes(b"not it")
    assert Bundle.in_directory(tmp_path).identity == _of().identity
