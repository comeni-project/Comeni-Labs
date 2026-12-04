"""Which component uses which, from direct imports only.

Python: grimp's import graph of every workspace package, each end mapped to its component.
The app: relative `import … from '…'` and `import('…')` in `frontend/src`, resolved against the
importing file. Transitive imports are never followed: they connect nearly everything.
"""

from __future__ import annotations

import ast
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
            targets = [component_of(imported, files)]
            if targets[0] is None:
                # A package root re-exports (`from comeni_ai import Client`): follow the names
                # this import takes to the submodules the root takes them from.
                targets = [component_of(m, files)
                           for m in _through_root(graph, root, module, imported)]
            for target in targets:
                if target and target != source:
                    found.add((_id(source, files), _id(target, files)))
    return found


def _exports(root: Path, package: str) -> dict[str, str]:
    """Name → submodule, for a package root's own `from package.x import Name` lines."""
    parts = package.split(".")
    for init in root.glob(f"packages/*/src/{'/'.join(parts)}/__init__.py"):
        names = {}
        for node in ast.parse(init.read_text()).body:
            if isinstance(node, ast.ImportFrom) and node.module and node.level == 0 \
                    and node.module.startswith(package + "."):
                for alias in node.names:
                    names[alias.asname or alias.name] = node.module
        return names
    return {}


def _statement(root: Path, module: str, line: int) -> str:
    """A parenthesised import statement in full, from its first line to its closing bracket."""
    parts = module.split(".")
    for src in root.glob("packages/*/src"):
        for path in (src.joinpath(*parts).with_suffix(".py"), src.joinpath(*parts, "__init__.py")):
            if path.exists():
                lines = path.read_text().splitlines()[line - 1:]
                end = next(i for i, text in enumerate(lines) if ")" in text)
                return " ".join(lines[: end + 1])
    return ""


def _through_root(graph, root: Path, importer: str, package: str) -> list[str]:
    exports = _exports(root, package)
    found = []
    for detail in graph.get_import_details(importer=importer, imported=package):
        text = detail["line_contents"].strip()
        if text.startswith("import "):
            # `import package`: the code may use anything the root exports.
            found += sorted(set(exports.values()))
            continue
        if text.endswith("("):
            text = _statement(root, importer, detail["line_number"])
        names = re.findall(r"\w+", text.split(" import ", 1)[1]) if " import " in text else []
        found += [exports[n] for n in names if n in exports]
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
