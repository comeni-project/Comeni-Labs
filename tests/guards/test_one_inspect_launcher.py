"""An inspection runs through one launcher (audit 4, X3).

The forge ran the inspection child its own way and ignored the exit code, so a crashed or killed
inspection counted as a file the piece had read. `comeni_inspect.launch.Launcher` is the one
place that starts the child; nobody else names its module or calls `subprocess.run` for it.
"""

import ast

from support.paths import ROOT

LAUNCHER = ROOT / "packages/comeni-inspect/src/comeni_inspect/launch.py"
RUNNER = ROOT / "packages/comeni-inspect/src/comeni_inspect/run.py"
CALLERS = [
    ROOT / "packages/comeni-inspect/src/comeni_inspect/harness.py",
    ROOT / "packages/mendel-forge/src/mendel_forge/workshop/prove.py",
    ROOT / "packages/mendel-api/src/mendel_api/services/inspect.py",
]


def _calls_subprocess_run(path) -> bool:
    for node in ast.walk(ast.parse(path.read_text())):
        func = getattr(node, "func", None)
        if isinstance(node, ast.Call) and isinstance(func, ast.Attribute) and func.attr == "run" \
                and getattr(func.value, "id", None) == "subprocess":
            return True
    return False


def test_only_the_launcher_starts_the_inspection_child():
    sources = sorted((ROOT / "packages").glob("*/src/**/*.py"))
    assert len(sources) > 100
    naming = [str(p.relative_to(ROOT)) for p in sources
              if p not in (LAUNCHER, RUNNER) and "comeni_inspect.run" in p.read_text()]
    assert naming == []
    assert [str(p.relative_to(ROOT)) for p in CALLERS if _calls_subprocess_run(p)] == []
