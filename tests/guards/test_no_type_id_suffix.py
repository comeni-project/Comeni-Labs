"""A file's type is known by the extensions its type declares (`Vocabulary.types_named`), never
guessed from the last word of a type id, and no code singles out one type by name (audit 4, X4):
the reference picker did both, so `.gff3` annotations and other per-sample types slipped."""

import ast

from support.paths import ROOT

EXCEPTIONS = {
    "packages/comeni-core/src/comeni_core/artifact/materialise.py":
        "_stem: a channel name derived from the id, not a file match",
    "packages/comeni-core/src/comeni_core/declared/vocabulary.py":
        "_guessed: the fallback for a type that declares no extensions",
    "packages/mendel-compiler/src/mendel_compiler/sheet.py":
        "the stub's .fastq.gz, until the stub ending is threaded from the vocabulary",
}


def _faults(tree: ast.AST) -> list[int]:
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "rsplit" \
                and getattr(node.func.value, "id", "") in {"type_id", "t"}:
            found.append(node.lineno)
        if isinstance(node, ast.Compare) and any(
                isinstance(c, ast.Constant) and c.value in {"fastq.reads", "study"}
                for c in [node.left, *node.comparators]):
            found.append(node.lineno)
    return found


def test_no_type_is_guessed_from_its_id_or_singled_out():
    sources = sorted((ROOT / "packages").glob("*/src/**/*.py"))
    assert len(sources) > 100
    found = [f"{p.relative_to(ROOT)}:{n}" for p in sources
             if str(p.relative_to(ROOT)) not in EXCEPTIONS
             for n in _faults(ast.parse(p.read_text()))]
    assert found == []
