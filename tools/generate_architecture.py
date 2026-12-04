#!/usr/bin/env python
"""Write the generated part of the architecture model (architecture/generated/).

What is generated, and from what, is described in `tools/archmodel/render.py`. The files are
committed so the model builds with Node alone. `--check` fails when a file is stale, missing or
orphaned. Write mode replaces the files and removes an obsolete one only if it carries the
banner; anything else is reported and kept.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from archmodel.render import BANNER, files  # noqa: E402

GENERATED = ROOT / "architecture" / "generated"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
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
