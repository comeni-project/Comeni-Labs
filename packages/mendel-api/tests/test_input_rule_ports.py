"""What a tool's input rules mean for each optional input is the server's to say (audit 4, X19).
The cases are the Step tab's own; the browser's tests read what this records."""

import json

from mendel_api.services.build import InputRule, PortView, ports_with_rules
from support.paths import ROOT

RECORDED = ROOT / "frontend/src/testing/optional-inputs.json"


def _port(name: str, **extra) -> PortView:
    return PortView(**{"name": name, "type_id": f"t.{name}", "side": "in", "optional": True,
                       "met": False, "state": "off", **extra})


REQUIRES = InputRule(kind="requires", when=["gff"], names=["fasta"],
                     says="gff is used only with fasta (QUAST needs a reference)")
FORBIDS = InputRule(kind="forbids", when=["bam"], names=["reads"], applies=True,
                    says="bam cannot be used with reads (one or the other)")
ONE_OF = InputRule(kind="one_of", names=["a", "b"], applies=True, broken=True,
                   says="exactly one of a, b (pick a source)")
CASES = {
    "requires": ([_port("fasta", adds=["misassemblies"]), _port("gff")], [REQUIRES]),
    "forbids": ([_port("bam", state="required"), _port("reads")], [FORBIDS]),
    "one_of": ([_port("a"), _port("b")], [ONE_OF]),
}


def _served() -> dict:
    return {name: {"ports": [p.model_dump(mode="json") for p in ports_with_rules(ports, rules)],
                   "rules": [r.model_dump(mode="json") for r in rules]}
            for name, (ports, rules) in CASES.items()}


def test_blocked_and_brought_match_the_browser():
    served = _served()
    gff = next(p for p in served["requires"]["ports"] if p["name"] == "gff")
    fasta = next(p for p in served["requires"]["ports"] if p["name"] == "fasta")
    assert gff["brings"] == ["fasta"] and gff["needs"] == ["fasta"]
    assert fasta["needed_by"] == ["gff"] and fasta["brings"] == []
    reads = next(p for p in served["forbids"]["ports"] if p["name"] == "reads")
    assert reads["blocked_by"] == "bam" and reads["not_with"] == ["bam"]
    assert served["one_of"]["rules"][0]["heading"] == "Pick exactly one"


def test_the_browser_tests_read_what_is_served():
    assert json.loads(RECORDED.read_text()) == _served()
