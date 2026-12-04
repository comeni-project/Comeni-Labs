#!/usr/bin/env python
"""Write the generated part of the architecture model (architecture/generated/).

`--code` writes C4 level 4 into architecture/code/ (gitignored), rebuilt every time.
`--deployment` writes architecture/deployment/generated.c4 from the Compose files instead. It
needs Docker and the exported model (architecture/.build/model.json); `make architecture`
checks it (`--deployment --check`) after the export, and without Docker says it skipped.

What is generated, and from what, is described in `tools/archmodel/render.py`. The files are
committed so the model builds with Node alone. `--check` fails when a file is stale, missing or
orphaned. Write mode replaces the files and removes an obsolete one only if it carries the
banner; anything else is reported and kept.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from archmodel import deployment  # noqa: E402
from archmodel.code import code_files  # noqa: E402
from archmodel.model import load_all  # noqa: E402
from archmodel.render import BANNER, files  # noqa: E402

GENERATED = ROOT / "architecture" / "generated"
DEPLOYMENT = ROOT / "architecture" / "deployment" / "generated.c4"
CODE = ROOT / "architecture" / "code"
MODEL = ROOT / "architecture" / ".build" / "model.json"


def deployment_text() -> str:
    import json

    by_service = deployment.containers_by_service(json.loads(MODEL.read_text()))
    parts = [deployment.render(name, deployment.config(ROOT, compose), by_service)
             for name, (_, compose) in deployment.ENVIRONMENTS.items()]
    return BANNER + "\n" + "\n".join(parts)


def main_deployment(check: bool) -> int:
    if not deployment.available():
        print("SKIPPED deployment views: Docker is not installed (CI checks them)")
        return 0
    if not MODEL.exists():
        print("architecture/.build/model.json is missing: run make architecture")
        return 1
    text = deployment_text()
    if check:
        if not DEPLOYMENT.exists() or DEPLOYMENT.read_text() != text:
            print(f"{DEPLOYMENT.relative_to(ROOT)} disagrees with the Compose files — run: "
                  "uv run python tools/generate_architecture.py --deployment")
            return 1
        return 0
    DEPLOYMENT.parent.mkdir(parents=True, exist_ok=True)
    DEPLOYMENT.write_text(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--deployment" in argv:
        return main_deployment("--check" in argv)
    if "--code" in argv:
        # Level 4 is rebuilt each time and never committed (architecture/code/ is gitignored).
        CODE.mkdir(parents=True, exist_ok=True)
        for old in CODE.glob("*.c4"):
            old.unlink()
        for name, text in code_files(load_all(ROOT), ROOT).items():
            (ROOT / "architecture" / name).write_text(BANNER + "\n" + text)
        return 0
    want = {ROOT / "architecture" / name: text for name, text in files(ROOT).items()}
    have = set(GENERATED.glob("*.c4")) if GENERATED.exists() else set()
    if "--check" in argv:
        wrong = sorted(p for p, text in want.items() if not p.exists() or p.read_text() != text)
        orphaned = sorted(have - set(want))
        for path in wrong + orphaned:
            print(f"{path.relative_to(ROOT)} disagrees with the code — run: "
                  "uv run python tools/generate_architecture.py")
        return 1 if wrong or orphaned else 0
    GENERATED.mkdir(parents=True, exist_ok=True)
    kept = []
    for path in sorted(have - set(want)):
        if path.read_text().startswith(BANNER):
            path.unlink()
            print(f"removed {path.relative_to(ROOT)}: nothing generates it any more")
        else:
            kept.append(path)
            print(f"{path.relative_to(ROOT)} is not generated and was left alone; move it")
    for path, text in want.items():
        path.write_text(text)
    return 1 if kept else 0


if __name__ == "__main__":
    sys.exit(main())
