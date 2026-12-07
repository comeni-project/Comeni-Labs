"""Standard references on the vocabulary type (#514): a `standard:` list, grouped by set."""

import pytest
from comeni_core.declared.vocabulary import Vocabulary

SHA = "a" * 64


def _entry(set_id="grch38", label="Human GRCh38", url="https://example.org/g.fa.gz", **over):
    fields = {"set": set_id, "label": label, "url": url, "sha256": SHA, "size": 10,
              "unpack": "gzip", "licence": "no restrictions", **over}
    return "standard:\n  - " + "\n    ".join(f"{k}: {v}" for k, v in fields.items()) + "\n"


def _load(tmp_path, **types):
    directory = tmp_path / "vocabularies"
    directory.mkdir(exist_ok=True)
    for name, body in types.items():
        type_id = name.replace("__", ".")
        (directory / f"{type_id}.yml").write_text(
            f"declares: vocabulary\nid: {type_id}\nstates: []\ngrain: study\n{body}")
    return Vocabulary.load(tmp_path)


def test_a_set_gathers_its_files_across_types(tmp_path):
    vocab = _load(tmp_path, genome__fasta=_entry(),
                  annotation__gtf=_entry(url="https://example.org/a.gtf.gz"))
    [standard] = vocab.standards
    assert (standard.set, standard.label) == ("grch38", "Human GRCh38")
    assert [(f.type_id, f.name) for f in standard.files] == [
        ("annotation.gtf", "a.gtf"), ("genome.fasta", "g.fa")]
    assert standard.size == 20


def test_a_set_whose_label_differs_between_types_is_refused(tmp_path):
    with pytest.raises(ValueError, match="grch38"):
        _load(tmp_path, genome__fasta=_entry(), annotation__gtf=_entry(label="Another"))


@pytest.mark.parametrize("over", [
    {"url": "http://example.org/g.fa.gz"},
    {"sha256": "abc"},
    {"size": 0},
    {"unpack": "zip"},
    {"mirror": "https://elsewhere"},
])
def test_a_malformed_entry_is_refused(tmp_path, over):
    with pytest.raises(ValueError):
        _load(tmp_path, genome__fasta=_entry(**over))


def test_a_type_without_standards_adds_none(tmp_path):
    assert _load(tmp_path, genome__fasta="").standards == []
