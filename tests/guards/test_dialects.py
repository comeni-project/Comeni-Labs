"""Only `comeni_ai.dialects` matches a model id's prefix (audit 4, X15, X16): five places did,
and two of them disagreed about which models are Claude."""

import ast

from support.paths import ROOT

AI = ROOT / "packages/comeni-ai/src/comeni_ai"
OWNER = AI / "dialects.py"
PREFIXES = ("anthropic", "claude", "bedrock", "vertex_ai", "openrouter", "openai", "chatgpt",
            "ollama", "vllm", "hosted_vllm", "lm_studio")


def _matches_a_prefix(node: ast.AST) -> bool:
    if not (isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "startswith"):
        return False
    words = [a.value for a in node.args if isinstance(a, ast.Constant)]
    words += [e.value for a in node.args if isinstance(a, ast.Tuple) for e in a.elts
              if isinstance(e, ast.Constant)]
    named = [n.id for n in node.args if isinstance(n, ast.Name)]
    return any(isinstance(w, str) and w.startswith(PREFIXES) for w in words) or bool(named)


def test_only_the_dialects_match_a_model_prefix():
    paths = [p for p in sorted(AI.rglob("*.py")) if p != OWNER]
    assert len(paths) > 10
    found = {str(p.relative_to(ROOT)): sorted(n.lineno for n in ast.walk(ast.parse(p.read_text()))
                                              if _matches_a_prefix(n))
             for p in paths}
    assert {k: v for k, v in found.items() if v} == {}
