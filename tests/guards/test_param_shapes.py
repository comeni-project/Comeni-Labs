"""A staged or pattern parameter is read through `comeni_core.data.params` only (audit 4, X17):
the route typed it, and placement and the launcher read it again as a dict by key."""

import re

from support.paths import ROOT

OWNER = ROOT / "packages/comeni-core/src/comeni_core/data/params.py"
RAW = re.compile(r'\.get\("stage"\)|\["stage"\]|\{"stage":|\{"pattern":|\.get\("pattern"\)')
EXCEPTIONS = {
    "packages/mendel-compiler/src/mendel_compiler/modulespec.py":
        "a module spec's file pattern, not a run parameter",
    "packages/mendel-forge/src/mendel_forge/nfcore/parse.py":
        "an nf-core meta.yml file pattern, not a run parameter",
}


def test_no_one_reads_a_parameter_shape_by_key():
    sources = [p for p in sorted((ROOT / "packages").glob("*/src/**/*.py")) if p != OWNER]
    assert len(sources) > 100
    found = [f"{p.relative_to(ROOT)}:{n}" for p in sources
             if str(p.relative_to(ROOT)) not in EXCEPTIONS
             for n, line in enumerate(p.read_text().splitlines(), 1) if RAW.search(line)]
    assert found == []
