"""Behavioral checks for alternative input shapes and compatibility state fields."""

import pathlib

import pytest
from comeni_core.declared.contract import Alternative, InputPort
from comeni_core.declared.vocabulary import Vocabulary

_KIND_OF_DIR = {
    "contracts": "contract",
    "vocabularies": "vocabulary",
    "measurements": "measurement",
    "roles": "role",
    "rules": "rule",
}


def _declared(path, body: str) -> str:
    """Add the declaration marker implied by a fixture's containing directory."""
    path = pathlib.Path(path)
    # Walk *ancestors*, not just the immediate parent: real layers nest, and
    # `tools/nf-core/fastqc/fastqc.contract.yml` sits two levels down from the directory that
    # names it.
    kind = next(
        (_KIND_OF_DIR[p.name] for p in path.parents if p.name in _KIND_OF_DIR), None
    )
    if kind is None or body.lstrip().startswith("declares:"):
        return body
    header = f"declares: {kind}\n"
    if kind in ("vocabulary", "measurement"):
        header += f"id: {path.name.removesuffix('.yml').removesuffix('.yaml')}\n"
    return header + body


def _v(root):
    """The layer's `vocabularies/` directory. `Vocabulary.load` takes the layer root."""
    directory = root / "vocabularies"
    directory.mkdir(exist_ok=True)
    return directory


def test_the_single_form_is_one_alternative():
    """The compact port form expands to one structural alternative."""
    port = InputPort(name="bam", type_id="alignment.bam", state_required=frozenset({"sorted"}))
    assert port.alternatives() == [
        Alternative(type_id="alignment.bam", states=frozenset({"sorted"}))
    ]


def test_accepts_declares_several_alternatives_in_order():
    port = InputPort(
        name="bam",
        accepts=[
            {"type_id": "alignment.bam::coordinate_sorted"},
            {"type_id": "alignment.cram::coordinate_sorted"},
        ],
    )
    assert [a.type_id for a in port.alternatives()] == ["alignment.bam", "alignment.cram"]


def test_a_port_declaring_both_forms_is_refused():
    with pytest.raises(ValueError, match="both"):
        InputPort(name="bam", type_id="alignment.bam", accepts=[{"type_id": "alignment.cram"}])


def test_a_port_declaring_neither_form_is_refused():
    with pytest.raises(ValueError, match="neither"):
        InputPort(name="bam")


def test_alternatives_are_validated_against_the_vocabulary(tmp_path):
    (_v(tmp_path) / "alignment.bam.yml").write_text(
        _declared(
            _v(tmp_path) / "alignment.bam.yml",
            "states: [coordinate_sorted]\n"))
    vocab = Vocabulary.load(tmp_path)
    port = InputPort(
        name="bam", accepts=[{"type_id": "alignment.bam", "states": ["sorted_by_coord"]}]
    )
    with pytest.raises(Exception, match="sorted_by_coord"):
        for alternative in port.alternatives():
            vocab.validate(alternative.type_id, alternative.states)


def test_a_contract_checks_every_alternative_not_only_the_first(tmp_path):
    """Vocabulary validation includes every declared alternative."""
    import yaml
    from comeni_core.declared.contract import ModuleContract

    (_v(tmp_path) / "alignment.bam.yml").write_text(
        _declared(
            _v(tmp_path) / "alignment.bam.yml",
            "states: [coordinate_sorted]\n"))
    (_v(tmp_path) / "alignment.cram.yml").write_text(
        _declared(
            _v(tmp_path) / "alignment.cram.yml",
            "states: []\n"))
    (_v(tmp_path) / "counts.matrix.yml").write_text(
        _declared(
            _v(tmp_path) / "counts.matrix.yml",
            "states: []\n"))
    vocab = Vocabulary.load(tmp_path)
    contract = tmp_path / "c.yml"
    contract.write_text(_declared(contract, yaml.safe_dump({
        "id": "x/y@1",
        "nf_process": "Y",
        "nf_include": "modules/y/main",
        "consumes": [{
            "name": "bam",
            "accepts": [
                {"type_id": "alignment.bam::coordinate_sorted"},
                {"type_id": "alignment.cram::coordinate_sorted"},
            ],
        }],
        "produces": [{"name": "counts", "type_id": "counts.matrix"}],
        "provenance": {
            "source": "hand", "drafted_by": "hand",
            "approved_by": "r", "approved_at": "2026-08-03",
        },
    })))
    with pytest.raises(Exception, match="coordinate_sorted"):
        ModuleContract.load(contract, vocab)


def test_state_preferred_still_populates_prefer():
    """The compatibility spelling still populates the current preference field."""
    port = InputPort(
        name="bam", type_id="alignment.bam", state_preferred=frozenset({"deduplicated"})
    )
    assert port.prefer == frozenset({"deduplicated"})


def test_alternatives_serialise_their_states_sorted():
    """Byte-identical emission: anything serialising a frozenset sorts on the way out."""
    a = Alternative(type_id="alignment.bam", states=frozenset({"indexed", "coordinate_sorted"}))
    assert a.model_dump()["states"] == ["coordinate_sorted", "indexed"]


def test_an_alternative_accepts_its_type_with_more_states():
    from comeni_core.declared.contract import Alternative

    wanted = Alternative(type_id="a.b", states={"s"})
    assert wanted.accepts("a.b", ["s", "t"]) is True
    assert wanted.accepts("a.b", []) is False
    assert wanted.accepts("a.c", ["s"]) is False
