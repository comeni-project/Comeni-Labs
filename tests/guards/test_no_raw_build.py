"""The agent reads and writes a build through its owner, `services.builds` (audit 4, X17): it
walked the stored build as a dict by key and wrote the placement straight onto the row, outside
the draft's lock. A data row's scan is read through `Scan`, not its JSON."""

import ast
import re

from support.paths import ROOT

SCAN_RAW = re.compile(r'\.get\("state"\)\s*==\s*"scanning"|\.get\("nodes"')
FROZEN = "packages/mendel-api/src/mendel_api/migration_data/"
"""Data a past migration read, kept as it was: never edited."""


def _raw_build(tree: ast.AST) -> list[int]:
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "build" \
                and isinstance(getattr(node, "ctx", None), ast.Store):
            found.append(node.lineno)
        if isinstance(node, ast.Dict) and any(k is None and isinstance(v, ast.Attribute)
                                              and v.attr == "build"
                                              for k, v in zip(node.keys, node.values, strict=True)):
            found.append(node.lineno)
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "get" \
                and getattr(node.func.value, "attr", "") == "build":
            found.append(node.lineno)
    return found


def test_the_agent_touches_no_raw_build():
    sources = sorted((ROOT / "packages/mendel-agent/src").rglob("*.py"))
    assert sources
    found = [f"{p.relative_to(ROOT)}:{n}" for p in sources
             for n in _raw_build(ast.parse(p.read_text()))]
    assert found == []


def test_no_one_reads_a_scan_or_a_drawing_by_key():
    sources = sorted((ROOT / "packages").glob("*/src/**/*.py"))
    assert len(sources) > 100
    found = [f"{p.relative_to(ROOT)}:{n}" for p in sources
             if not str(p.relative_to(ROOT)).startswith(FROZEN)
             for n, line in enumerate(p.read_text().splitlines(), 1) if SCAN_RAW.search(line)]
    assert found == []
