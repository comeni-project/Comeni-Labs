"""What a kind of place to run, or of cloud data, is and does is asked of its class
(`wiener_api.runners`, `wiener_api.sources`), and the browser reads it from Wiener (audit 4,
X15): the route asked `isinstance` for a destination, this machine built each source's keys in an
`if kind ==` chain, and the browser kept four tables of kinds and labels."""

import ast
import re

from support.paths import ROOT

KIND_IDS = {"local", "ssh", "awsbatch", "azurebatch"}
SOURCE_IDS = {"s3", "azure"}
SOURCES = ROOT / "packages/wiener-api/src/wiener_api/sources.py"
WIENER = ROOT / "packages/wiener-api/src/wiener_api"
RUNNERS = WIENER / "runners"
FRONTEND = ROOT / "frontend/src"


def _flagged(node: ast.AST) -> bool:
    if isinstance(node, ast.Compare):
        sides = [node.left, *node.comparators]
        attrs = {s.attr for s in sides if isinstance(s, ast.Attribute)}
        words = {s.value for s in sides if isinstance(s, ast.Constant)}
        return bool(("kind" in attrs and words & (KIND_IDS | SOURCE_IDS))
                    or ("runner" in attrs and "local" in words))
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "isinstance":
        named = ast.unparse(node.args[1]) if len(node.args) > 1 else ""
        return "BatchRunner" in named or "SshRunner" in named
    return False


def test_no_caller_compares_a_runner_kind():
    paths = [p for p in sorted(WIENER.rglob("*.py")) if p != SOURCES]
    assert len(paths) > 20
    found = {str(p.relative_to(ROOT)): sorted(n.lineno for n in ast.walk(ast.parse(p.read_text()))
                                              if _flagged(n))
             for p in paths}
    assert {k: v for k, v in found.items() if v} == {}


BROWSER = re.compile(r"""\.kind\s*[!=]==\s*["'](local|ssh|awsbatch|azurebatch)["']"""
                     r"""|["']local["']\s*[!=]==|[!=]==\s*["']local["']""")


def test_the_browser_compares_no_runner_kind():
    paths = [p for p in sorted(FRONTEND.rglob("*.ts*"))
             if "/api/" not in str(p) and ".test." not in p.name]
    assert len(paths) > 100
    found = {str(p.relative_to(ROOT)): [n for n, line in enumerate(p.read_text().splitlines(), 1)
                                        if BROWSER.search(line)]
             for p in paths}
    assert {k: v for k, v in found.items() if v} == {}
