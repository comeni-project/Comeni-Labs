"""A contract's conditions are read once, when it loads (audit 4, X2). What is recorded here
was taken before the change: the digests and the wording must not move."""

import pytest
import yaml
from comeni_core.artifact.digest import digest_of
from comeni_core.declared.constraints import condition_words
from comeni_core.declared.contract import ModuleContract
from support.paths import ROOT

FIXTURE = ROOT / "packages/comeni-core/tests/fixtures/contract-with-conditions.yml"
QUAST = ROOT / "registry/tools/nf-core/quast/contract.yml"
DIGESTS = {
    QUAST: "sha256:66f7732a9cec30bcbadfb6314dfbbb83b8361771d7ffc8e59dff170c3cc1dbbd",
    FIXTURE: "sha256:9a6034727223f323b1c91f527b01a3e179ce3d6118a4c568e4af057e332bd0a1",
}
WORDS = [
    ({"given.fasta": "present"}, "fasta"),
    ({"param.mode": "fast"}, "mode = fast"),
    ({"param.flag": True}, "flag"),
    ({"type.reads": "alignment.cram"}, "reads as alignment.cram"),
    ({"type.reads": {"in": ["alignment.cram", "alignment.bam"]}},
     "reads as one of alignment.cram, alignment.bam"),
    ({"type.reads": {"not": "alignment.cram"}}, "reads not as alignment.cram"),
    ({"param.mode": {"in": ["fast", "slow"]}, "given.fasta": "present"},
     "mode = {'in': ['fast', 'slow']} and fasta"),
]


def _contract(path=FIXTURE, **changes) -> ModuleContract:
    data = yaml.safe_load(path.read_text())
    data.pop("declares", None)
    return ModuleContract.model_validate({**data, **changes})


@pytest.mark.parametrize("path", sorted(DIGESTS))
def test_conditions_do_not_move_a_digest(path):
    assert digest_of(_contract(path)) == DIGESTS[path]


@pytest.mark.parametrize(("when", "said"), WORDS)
def test_condition_words_are_unchanged(when, said):
    assert condition_words(when) == said


def test_a_contract_row_with_not_and_in_is_refused():
    """It loaded, and was read `in`-first in three places and `not`-first in three others."""
    rows = [{"when": {"param.mode": {"not": "exact", "in": ["fast"]}}, "forbids": ["gff"],
             "because": "a fixture"}]
    with pytest.raises(ValueError, match="MD0305"):
        _contract(constraints=rows)


def test_a_group_row_reads_its_condition():
    from comeni_core.declared.constraints import Setup, evaluate, rows_of
    from comeni_core.logic.condition import Equals, Present, When

    one_of = [{"kind": "one_of", "members": ["fasta", "gff"], "when": {"param.mode": "fast"},
               "because": "a fixture: one reference, not both"}]
    rows = [r for r in rows_of(_contract(groups=one_of, constraints=[])) if r.forbids]
    assert rows and all(isinstance(r.when, When) for r in rows)
    assert {type(e) for e in rows[0].when.values()} == {Present, Equals}
    setup = Setup(given=frozenset({"consensus"}), params={"mode": "fast"}, unknown=frozenset())
    assert "one of fasta, gff" in evaluate(_contract(), setup).missing


def test_a_given_condition_still_loads():
    produced = _contract(QUAST).produces
    assert [o.name for o in produced if o.produced_when] == ["misassemblies", "unaligned"]


@pytest.mark.parametrize("select", [{"status": "tumor"}, {"control": "present"}])
def test_select_keeps_its_grammar(select):
    consumes = yaml.safe_load(FIXTURE.read_text())["consumes"]
    consumes[0]["select"] = select
    assert _contract(consumes=consumes).consumes[0].select


@pytest.mark.parametrize("select", [{"depth": ">= 10"}, {"Bad Id": "x"}])
def test_select_refuses_what_it_never_took(select):
    consumes = yaml.safe_load(FIXTURE.read_text())["consumes"]
    consumes[0]["select"] = select
    with pytest.raises(ValueError):
        _contract(consumes=consumes)


@pytest.mark.parametrize("test", [">= 3", "> 1.5"])
def test_a_comparison_on_a_list_setting_is_refused_at_load(test):
    """It loaded, and the build crashed comparing a number with `fast` (plan 1 review)."""
    rows = [{"when": {"param.mode": test}, "forbids": ["gff"], "because": "a fixture"}]
    with pytest.raises(ValueError, match="MD0602.*no order"):
        _contract(constraints=rows)


def test_a_fractional_boundary_on_a_whole_number_setting_is_refused():
    data = yaml.safe_load(FIXTURE.read_text())
    whole = {"name": "kmer", "via": "ext", "key": "args", "template": "-k {value}",
             "domain": {"kind": "integer"}}
    rows = [{"when": {"param.kmer": "> 1.5"}, "forbids": ["gff"], "because": "a fixture"}]
    with pytest.raises(ValueError, match="MD0602.*whole number"):
        _contract(params=[*data["params"], whole], constraints=rows)
