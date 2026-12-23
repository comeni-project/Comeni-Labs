"""A pipeline's files are named in one place and emitted by one function (audit 4, X16): nine
writers each named `main.nf` and `nextflow.config` and called both emitters themselves."""

import ast

from support.paths import ROOT

NAMES = {"main.nf", "nextflow.config"}
OWNER = "packages/comeni-core/src/comeni_core/artifact/bundle.py"
EMITTER = "packages/mendel-compiler/src/mendel_compiler/emission.py"
PUBLIC = "packages/mendel-compiler/src/mendel_compiler/__init__.py"
"""The compiler's public names, `emit` among them."""
EXCEPTIONS: dict[tuple[str, str], str] = {
    ("packages/mendel-compiler/src/mendel_compiler/measure_module.py", "files"):
        "a measuring module's own main.nf",
    ("packages/mendel-api/src/mendel_api/services/forge/proposals.py", "_spec"):
        "a vendored module's own main.nf",
    ("packages/mendel-forge/src/mendel_forge/nfcore/parse.py", "parse_module"):
        "an nf-core module's own main.nf",
    ("packages/mendel-forge/src/mendel_forge/proposals/assemble.py", "write_layer"):
        "a vendored module's own main.nf",
    ("packages/mendel-agent/src/mendel_agent/forge.py", "read_checks"):
        "a vendored module's own main.nf",
}


def _sites(path):
    named, emits = set(), set()

    def visit(node, function):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            function = node.name
        if isinstance(node, ast.Constant) and node.value in NAMES:
            named.add((function, node.lineno))
        if isinstance(node, ast.Call) and getattr(node.func, "id",
                                                  getattr(node.func, "attr", "")) == "emit_config":
            emits.add((function, node.lineno))
        if isinstance(node, ast.ImportFrom) and node.module == "mendel_compiler.emit" \
                and any(a.name in {"emit", "emit_config"} for a in node.names):
            emits.add((function, node.lineno))  # `emit` itself (plan 1 review)
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(ast.parse(path.read_text()), "<module>")
    return named, emits


def test_emitted_files_are_named_once():
    paths = sorted((ROOT / "packages").glob("*/src/**/*.py"))
    assert len(paths) > 100
    found = {}
    for p in paths:
        rel = str(p.relative_to(ROOT))
        named, emits = _sites(p)
        if rel != OWNER:
            for function, line in named:
                if (rel, function) not in EXCEPTIONS:
                    found.setdefault(f"{rel}:{function} names a file", []).append(line)
        if rel not in {EMITTER, PUBLIC}:
            for function, line in emits:
                found.setdefault(f"{rel}:{function} emits", []).append(line)
    assert {k: sorted(v) for k, v in found.items()} == {}
