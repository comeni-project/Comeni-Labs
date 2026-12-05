"""C4 level 4, generated at build time and never committed (architecture/code/, gitignored).

For each component: its modules' public top-level classes and functions (Python, from the AST),
or its files' exported names (the app), each with its first docstring line, and one view per
component. A component with more than `LIMIT` names lists its modules instead, so a view stays
readable. C4 recommends exactly this: code diagrams generated on demand, never drawn by hand.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from comeni_flow.likec4 import quote

from archmodel.model import (
    PackageFile,
    component_of,
    frontend_files,
    package_id,
    part_of,
    python_modules,
)

LIMIT = 60
"""Most names one level-4 view shows; above it, the component lists its modules."""

_EXPORT = re.compile(r"^export\s+(?:default\s+)?(?:async\s+)?(?:function|const|class)\s+(\w+)",
                     re.M)


def _python_names(root: Path, package: str, module: str) -> list[tuple[str, str]]:
    src = root / "packages" / package / "src"
    parts = module.split(".")
    path = src.joinpath(*parts).with_suffix(".py")
    if not path.exists():
        path = src.joinpath(*parts, "__init__.py")
    tree = ast.parse(path.read_text())
    found = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) \
                and not node.name.startswith("_"):
            doc = (ast.get_docstring(node) or "").strip().split("\n")[0]
            found.append((node.name, doc))
    return found


def _module_doc(root: Path, package: str, module: str) -> str:
    src = root / "packages" / package / "src"
    parts = module.split(".")
    path = src.joinpath(*parts).with_suffix(".py")
    if not path.exists():
        path = src.joinpath(*parts, "__init__.py")
    return (ast.get_docstring(ast.parse(path.read_text())) or "").strip().split("\n")[0]


def _ident(text: str) -> str:
    """A LikeC4 id that keeps distinct names distinct: `_` → `_u`, `.` → `__`, others → `_x`."""
    return "c_" + re.sub(r"\W", "_x", text.replace("_", "_u").replace(".", "__"))


def _items(root: Path, name: str, file: PackageFile, key: str) -> list[tuple[str, str, str]]:
    """(id, title, description) for one component's code elements."""
    if file.kind == "frontend":
        units = [p for p in frontend_files(root) if component_of(p, {name: file}) == (name, key)]
        names = [(f"{u}.{n}", n, u)
                 for u in units for n in _EXPORT.findall((root / u).read_text(errors="ignore"))]
        if len(names) > LIMIT:
            return [(_ident(u), u, "") for u in units]
        return [(_ident(i), n, f"exported from {u}") for i, n, u in names]
    units = [m for m in python_modules(root, name) if component_of(m, {name: file}) == (name, key)]
    names = [(f"{m}.{n}", n, d) for m in units for n, d in _python_names(root, name, m)]
    if len(names) > LIMIT:
        return [(_ident(m), m, _module_doc(root, name, m)) for m in units]
    return [(_ident(i), n, d) for i, n, d in names]


def code_files(files: dict[str, PackageFile], root: Path) -> dict[str, str]:
    """`code/<package>.c4` for every package: its components' code elements and views."""
    out = {}
    for name, file in sorted(files.items()):
        pid = package_id(name, file)
        model, views = ["model {"], ["views {"]
        for key, component in file.components.items():
            items = _items(root, name, file, key)
            if not items:
                continue
            cid = f"{pid}.{key}"
            colour = part_of(file, key)
            model.append(f"  extend {cid} {{")
            seen: set[str] = set()
            for ident, title, description in sorted(items):
                if ident in seen:  # an overloaded function, declared several times
                    continue
                seen.add(ident)
                about = f"      description {quote(description)}\n" if description else ""
                model.append(f"    {ident} = code {quote(title)} {{\n{about}"
                             f"      style {{\n        color {colour}\n      }}\n    }}")
            model.append("  }")
            views += [f"  view code_{cid.replace('.', '_')} of {cid} {{",
                      f"    title {quote(f'Code: {component.title} ({file.title})')}",
                      "    include *", "    autoLayout TopBottom", "  }"]
        out[f"code/{name}.c4"] = "\n".join([*model, "}", "", *views, "}"]) + "\n"
    return out
