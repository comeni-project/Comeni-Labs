"""A file's type is known by the extensions its type declares (`Vocabulary.types_named`), never
guessed from the last word of a type id, and no code singles out one type by name (audit 4, X4):
the reference picker did both, so `.gff3` annotations and other per-sample types slipped."""

import ast

from support.paths import ROOT

EXCEPTIONS = {
    "packages/comeni-core/src/comeni_core/declared/families.py":
        "family_of: the owner of the id's family convention (its first word), not a file match",
    "packages/mendel-forge/src/mendel_forge/proposals/checks.py":
        "type_format: checks how a proposed type id is named, not what a file is",
    "packages/comeni-core/src/comeni_core/artifact/materialise.py":
        "_stem: a channel name derived from the id, not a file match",
    "packages/comeni-core/src/comeni_core/declared/vocabulary.py":
        "_guessed: the fallback for a type that declares no extensions",
    "packages/mendel-compiler/src/mendel_compiler/sheet.py":
        "the stub harness's .fastq.gz: `publish` loads no registry by design, so the stub run's "
        "stand-in reads are named here, where the stub is written",
}


NAMED = {"fastq.reads", "study"}


def _names_a_type(node: ast.AST) -> bool:
    """`type_id`, `t`, or anything ending in `type_id` (`x.type_id`, `channel_type_id`)."""
    name = getattr(node, "id", None) or getattr(node, "attr", None) or ""
    return name in {"t", "type_id"} or name.endswith("type_id")


def _constants(node: ast.AST) -> set:
    items = node.elts if isinstance(node, ast.Set | ast.Tuple | ast.List) else [node]
    return {i.value for i in items if isinstance(i, ast.Constant)}


def _faults(tree: ast.AST) -> list[int]:
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in {"rsplit", "split"} \
                and _names_a_type(node.func.value):
            found.append(node.lineno)
        if isinstance(node, ast.Compare) and any(
                _constants(c) & NAMED for c in [node.left, *node.comparators]):
            found.append(node.lineno)
    return found


def test_no_type_is_guessed_from_its_id_or_singled_out():
    sources = sorted((ROOT / "packages").glob("*/src/**/*.py"))
    assert len(sources) > 100
    found = [f"{p.relative_to(ROOT)}:{n}" for p in sources
             if str(p.relative_to(ROOT)) not in EXCEPTIONS
             for n in _faults(ast.parse(p.read_text()))]
    assert found == []
