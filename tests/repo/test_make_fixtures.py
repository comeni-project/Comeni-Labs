"""`make fixtures` rewrites what a registry release moves, through the switch each golden test
already reads (audit 5). Pinned on purpose and left to a person: a contract's digest
(`test_digest.py`) and the registry's rules (`tests/emit/test_counts.py`)."""

import subprocess

from support.paths import ROOT

GOLDEN = ("tests/artifact/test_saved_pipeline.py", "packages/comeni-report/tests/test_render.py",
          "packages/mendel-compiler/tests/test_emit.py")


def test_make_fixtures_runs_every_golden_test_in_update_mode():
    planned = subprocess.run(["make", "-n", "fixtures"], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout
    assert "COMENI_UPDATE_GOLDEN=1" in planned
    assert all(path in planned for path in GOLDEN)


def test_every_golden_test_reads_the_switch():
    for path in GOLDEN:
        assert "COMENI_UPDATE_GOLDEN" in (ROOT / path).read_text(), path
