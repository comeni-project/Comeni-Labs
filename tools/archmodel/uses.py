"""Which component uses which, from direct imports only.

Python: grimp's import graph of every workspace package, each end mapped to its component.
The app: relative `import … from '…'` and `import('…')` in `frontend/src`, resolved against the
importing file. Transitive imports are never followed: they connect nearly everything.
"""

from __future__ import annotations

import re
from pathlib import Path

import grimp

from archmodel.model import PackageFile, component_of, frontend_files, package_id

_IMPORT = re.compile(
    r"""(?:import|export)[^'"]*?from\s+['"]([^'"]+)['"]|import\(\s*['"]([^'"]+)['"]""")


def _id(place: tuple[str, str], files: dict[str, PackageFile]) -> str:
    return f"{package_id(place[0], files[place[0]])}.{place[1]}"


def _python(files, root: Path) -> set[tuple[str, str]]:
    tops = sorted({p.name for p in (root / "packages").glob("*/src/*")
                   if (p / "__init__.py").exists()})
    graph = grimp.build_graph(*tops)
    found = set()
    for module in graph.modules:
        source = component_of(module, files)
        if source is None:
            continue
        for imported in graph.find_modules_directly_imported_by(module):
            target = component_of(imported, files)
            if target and target != source:
                found.add((_id(source, files), _id(target, files)))
    return found


def _resolve(importer: Path, spec: str, root: Path) -> str | None:
    base = (importer.parent / spec).resolve()
    for candidate in (base, *(base.with_name(base.name + s) for s in (".ts", ".tsx")),
                      base / "index.ts", base / "index.tsx"):
        if candidate.is_file():
            return str(candidate.relative_to(root.resolve()))
    return str(base.relative_to(root.resolve())) if base.is_relative_to(root.resolve()) else None


def _frontend(files, root: Path) -> set[tuple[str, str]]:
    if "frontend" not in files:
        return set()
    found = set()
    for path in frontend_files(root):
        source = component_of(path, files)
        if source is None:
            continue
        for match in _IMPORT.finditer((root / path).read_text(errors="ignore")):
            spec = match.group(1) or match.group(2)
            if not spec.startswith("."):
                continue
            resolved = _resolve(root / path, spec, root)
            target = component_of(resolved, files) if resolved else None
            if target and target != source:
                found.add((_id(source, files), _id(target, files)))
    return found


def uses(files: dict[str, PackageFile], root: Path) -> list[tuple[str, str]]:
    """Every (user, used) component pair, sorted; a component never uses itself."""
    return sorted(_python(files, root) | _frontend(files, root))
