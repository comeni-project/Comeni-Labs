"""Which value names a file, and which store a URI is in, is decided by one rule
(`comeni_core.data.placement.file_at`; audit 4, X5). The launcher had its own, so a `file://`
path passed the submit check and was never placed."""

import ast

from support.paths import ROOT

SCHEMES = ("s3://", "az://", "file://")
OWNERS = {
    "packages/comeni-core/src/comeni_core/data/placement.py": "the rule",
    "packages/wiener-api/src/wiener_api/runners/s3.py": "speaks s3://",
    "packages/wiener-api/src/wiener_api/runners/azure_blob.py": "speaks az://",
    "packages/wiener-api/src/wiener_api/sources.py": "names each source's scheme",
}
EXCEPTIONS = {
    "packages/mendel-compiler/src/mendel_compiler/measure_module.py":
        "pip's direct_url file://, not a parameter",
}


def _constants(tree: ast.AST):
    docstrings = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and id(node) not in docstrings:
            yield node.value


def test_only_the_rule_and_the_stores_spell_a_scheme():
    sources = sorted((ROOT / "packages").glob("*/src/**/*.py"))
    assert len(sources) > 100
    found = sorted({str(p.relative_to(ROOT)) for p in sources
                    if any(c.startswith(SCHEMES) for c in _constants(ast.parse(p.read_text())))}
                   - set(OWNERS) - set(EXCEPTIONS))
    assert found == []


def test_the_launcher_has_no_rule_of_its_own():
    tree = ast.parse((ROOT / "packages/wiener-api/src/wiener_api/services/launcher.py").read_text())
    named = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert not named & {"_looks_like_a_path", "_paths"}
