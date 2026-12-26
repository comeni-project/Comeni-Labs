"""Each shape a tool's input rules come in is one class (audit 4, X19): its heading, its tag on a
card, how a group expands into rows and is said, what blocks an input and what switching one on
brings. The browser worked out three of these itself."""

import json

import yaml
from comeni_core.declared.constraints import RULE_SHAPES, group_sentence, rows_of
from comeni_core.declared.contract import GroupKind, ModuleContract
from support.paths import ROOT

TESTS = ROOT / "packages/comeni-core/tests/fixtures"


def test_every_rule_kind_has_a_shape():
    assert set(RULE_SHAPES) == {k.value for k in GroupKind} | {"requires", "forbids"}
    assert all(s.tag(["x"]) for s in RULE_SHAPES.values())


def test_groups_expand_as_before():
    """Recorded from `rows_of` and `group_sentence` before the shapes were classes."""
    recorded = json.loads((TESTS / "group-rows.json").read_text())
    data = yaml.safe_load((TESTS / "contract-with-conditions.yml").read_text())
    data.pop("declares", None)
    contract = ModuleContract.model_validate({**data, "groups": recorded["groups"],
                                              "constraints": []})
    assert [r.model_dump(mode="json") for r in rows_of(contract)] == recorded["rows"]
    assert [group_sentence(g) for g in contract.groups] == recorded["sentences"]


def test_what_blocks_an_input_and_what_switching_it_on_brings():
    used = {"bam"}.__contains__
    forbids, requires = RULE_SHAPES["forbids"], RULE_SHAPES["requires"]
    assert forbids.blocks(["bam"], ["reads"], "reads", used) == "bam"
    assert forbids.blocks(["bam"], ["reads"], "fasta", used) is None
    assert requires.brings(["gff"], ["fasta"], "gff") == ["fasta"]
    assert requires.brings(["gff"], ["fasta"], "fasta") == []
