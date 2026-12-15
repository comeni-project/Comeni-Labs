"""`mendel-api` never imports `mendel-agent` (#660).

The agent depends on `mendel-api`; an import back would be the cycle the package split removed,
and it used to hide inside functions. The rest of Mendel reaches the agent only through
`mendel_api.agent_hook`, which the agent fills when the app and workers are composed. **Every
import counts**, at module level or nested in a function, which is why this walks the whole tree.
"""

import ast

from support.paths import ROOT

SOURCES = sorted((ROOT / "packages" / "mendel-api" / "src").rglob("*.py"))


def _reaches_the_agent(tree: ast.AST) -> list[int]:
    lines = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names = [node.module]
        else:
            continue
        if any(name == "mendel_agent" or name.startswith("mendel_agent.") for name in names):
            lines.append(node.lineno)
    return lines


def test_mendel_api_never_imports_the_agent():
    assert SOURCES, "no mendel-api source found: the check below would assert nothing"
    found = [f"{path.relative_to(ROOT)}:{line}" for path in SOURCES
             for line in _reaches_the_agent(ast.parse(path.read_text()))]
    assert found == [], "mendel-api imports mendel-agent:\n" + "\n".join(found)
