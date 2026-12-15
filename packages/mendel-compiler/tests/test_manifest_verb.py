"""`mendel manifest` (#661): what the registry's release workflow signs, written to stdout."""

from comeni_core import registry_manifest as rm
from mendel_compiler.cli import main
from support.paths import ROOT


def test_the_manifest_verb_writes_the_canonical_manifest(capsysbinary):
    layer = ROOT / "registry"
    assert main(["manifest", "--registry", str(layer), "--tag", "v0.9.0",
                 "--commit", "abc123"]) == 0
    written = capsysbinary.readouterr().out
    assert written == rm.canonical(rm.build(layer, "v0.9.0", "abc123"))
    assert rm.read(written).pieces, "the shipped registry has pieces"
