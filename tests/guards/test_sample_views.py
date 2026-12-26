"""Which tool views carry a person's data is found by their marks (`kinds_carrying`), never by
a view's kind spelled by hand (audit 4, X10): the forge compared `kind == "sample"` twice."""

import re

from support.paths import ROOT

BY_HAND = re.compile(r"""\.get\(["']kind["']\)\s*==\s*["']sample["']""")


def test_no_module_names_a_sample_view_by_hand():
    paths = sorted((ROOT / "packages").glob("*/src/**/*.py"))
    assert len(paths) > 100
    found = [f"{p.relative_to(ROOT)}:{n}" for p in paths
             for n, line in enumerate(p.read_text().splitlines(), 1) if BY_HAND.search(line)]
    assert found == []
