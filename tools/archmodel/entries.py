"""What a container runs, read from the AST of its entry: never by importing it.

Imports say what a container *loads*, not what it *runs*: both workers import their web app's
module for a start-up helper, so following imports would put every web route in a worker
(docs/notes/research/2026-12-03-architecture-c4-audit.md, 5.1). An entry is `module:attribute`
and has one of three shapes:

- a FastAPI app or factory: its module, the routers it includes and the apps it mounts;
- an arq settings class: each job in `functions` and `cron_jobs`; a job defined in the worker
  module itself counts as the modules its body refers to, through module-level and local imports;
- anything else (a command's `main`): its module.

**Composition is followed** (#660): a factory that returns another package's factory
(`return create_mendel_app(extra_routers=..., mounts=...)`) runs that factory's surface and what
it is handed; a settings class with no job list of its own runs its base class's jobs.
"""

from __future__ import annotations

import ast
from pathlib import Path

from archmodel.model import PackageFile, component_of, package_id, python_modules


class EntryError(Exception):
    """An entry that names nothing, so its surface cannot be read."""


def _known(root: Path) -> set[str]:
    return {m for p in (root / "packages").iterdir() if (p / "src").is_dir()
            for m in python_modules(root, p.name)}


def _source(root: Path, module: str) -> ast.Module:
    parts = module.split(".")
    for src in (root / "packages").glob("*/src"):
        for path in (src.joinpath(*parts).with_suffix(".py"), src.joinpath(*parts, "__init__.py")):
            if path.exists():
                return ast.parse(path.read_text())
    raise FileNotFoundError(f"no source for {module}")


def _imports(nodes, here: str, known: set[str]) -> dict[str, str]:
    """Local name → workspace module, for the import statements among `nodes`."""
    names = {}
    for node in nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                target = alias.name if alias.asname else alias.name.split(".")[0]
                if target in known:
                    names[alias.asname or target] = target
        elif isinstance(node, ast.ImportFrom) and (node.module or node.level):
            base = node.module or ""
            if node.level:
                # `from . import x` / `from .y import x`, relative to the importing module.
                tail = [node.module] if node.module else []
                base = ".".join(here.split(".")[: -node.level] + tail)
            for alias in node.names:
                full = f"{base}.{alias.name}"
                target = full if full in known else base
                if target in known:
                    names[alias.asname or alias.name] = target
    return names


def _root_name(node: ast.AST) -> str | None:
    while isinstance(node, ast.Attribute):
        node = node.value
    if isinstance(node, ast.Call):
        return _root_name(node.func)
    return node.id if isinstance(node, ast.Name) else None


def _defined(tree: ast.Module, name: str):
    for node in tree.body:
        defines = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        if defines and node.name == name:
            return node
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return node
    return None


def _referenced(function, names: dict[str, str], known: set[str], here: str,
                tree: ast.Module | None = None, seen: set[str] | None = None) -> set[str]:
    """Workspace modules a function's body refers to, through module and local imports, and
    through the helpers it calls that are defined in the same module."""
    local = {**names, **_imports(ast.walk(function), here, known)}
    seen = seen if seen is not None else {getattr(function, "name", "")}
    found = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Name) and node.id in local:
            found.add(local[node.id])
        elif isinstance(node, ast.Name) and tree is not None and node.id not in seen:
            helper = _defined(tree, node.id)
            if isinstance(helper, (ast.FunctionDef, ast.AsyncFunctionDef)):
                seen.add(node.id)
                found |= _referenced(helper, names, known, here, tree, seen)
    return found


def _fastapi(function, here: str, names: dict[str, str], known: set[str]) -> set[str] | None:
    local = {**names, **_imports(ast.walk(function), here, known)}
    assigned = {t.id: n.value for n in ast.walk(function) if isinstance(n, ast.Assign)
                for t in n.targets if isinstance(t, ast.Name)}
    found, registers = {here}, False
    for node in ast.walk(function):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr in ("include_router", "mount") and node.args:
            registers = True
            arg = node.args[0] if node.func.attr == "include_router" else node.args[-1]
            root = _root_name(arg)
            if root in assigned and root not in local:
                root = _root_name(assigned[root])
            if root in local:
                found.add(local[root])
            elif root in assigned or root is not None:
                found.add(here)
    return found if registers else None


def _arq(cls: ast.ClassDef, tree: ast.Module, here: str, names, known) -> set[str] | None:
    jobs = []
    for node in cls.body:
        lists = ("functions", "cron_jobs")
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id in lists for t in node.targets):
            for item in getattr(node.value, "elts", []):
                jobs.append(item.args[0] if isinstance(item, ast.Call) and item.args else item)
    if not jobs:
        return None
    found = {here}
    for job in jobs:
        if isinstance(job, ast.Name) and (body := _defined(tree, job.id)) is not None:
            found |= _referenced(body, names, known, here, tree)
        elif (root := _root_name(job)) in names:
            found.add(names[root])
    return found


def _original(tree: ast.Module, name: str) -> str:
    """The imported name behind a local alias (`WorkerSettings` for `... as MendelWorker`)."""
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if (alias.asname or alias.name) == name:
                    return alias.name
    return name


def _composed(function, tree: ast.Module, here: str, names: dict[str, str], known: set[str],
              root: Path) -> set[str]:
    """What a factory hands to another package's factory it returns: that factory's surface,
    and the modules of the routers, mounts and lifespans it passes."""
    local = {**names, **_imports(ast.walk(function), here, known)}
    assigned = {t.id: n.value for n in ast.walk(function) if isinstance(n, ast.Assign)
                for t in n.targets if isinstance(t, ast.Name)}
    found: set[str] = set()
    for node in ast.walk(function):
        if not (isinstance(node, ast.Return) and isinstance(node.value, ast.Call)):
            continue
        factory = _root_name(node.value.func)
        if factory not in local or local[factory] == here:
            continue
        found |= surface(f"{local[factory]}:{_original(tree, factory)}", root)
        for argument in [*node.value.args, *(k.value for k in node.value.keywords)]:
            for name in ast.walk(argument):
                if not isinstance(name, ast.Name):
                    continue
                passed = name.id
                if passed in assigned and passed not in local:
                    passed = _root_name(assigned[passed])
                if passed in local:
                    found.add(local[passed])
    return found


def _inherited(cls: ast.ClassDef, tree: ast.Module, names: dict[str, str],
               root: Path) -> set[str]:
    found: set[str] = set()
    for base in cls.bases:
        name = _root_name(base)
        if name in names:
            found |= surface(f"{names[name]}:{_original(tree, name)}", root)
    return found


def surface(entry: str, root: Path) -> set[str]:
    """The modules a container's entry registers (dotted), or the frontend entry path itself."""
    if "/" in entry:
        return {entry}
    module, _, attribute = entry.partition(":")
    known = _known(root)
    tree = _source(root, module)
    names = _imports(tree.body, module, known)
    node = _defined(tree, attribute)
    if node is None and attribute in names and names[attribute] != module:
        # Imported here from another module (`from x.routes.ingest import create_ingest_app`).
        return surface(f"{names[attribute]}:{attribute}", root)
    if node is None:
        raise EntryError(f"{entry}: {module} defines no {attribute}")
    if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
        factory = _root_name(node.value.func)
        node = _defined(tree, factory) if factory else None
    if isinstance(node, ast.ClassDef):
        return _arq(node, tree, module, names, known) or {module, *_inherited(node, tree, names,
                                                                              root)}
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        own = _fastapi(node, module, names, known) or {module}
        return own | _composed(node, tree, module, names, known, root)
    return {module}


def runs(files: dict[str, PackageFile], root: Path) -> dict[str, set[str]]:
    """Container id → the component ids that hold a module (or file) of its entry surface."""
    found: dict[str, set[str]] = {}
    for file in files.values():
        for container, entry in sorted(file.runs.items()):
            held = set()
            for item in surface(entry, root):
                place = component_of(item, files)
                if place:
                    held.add(f"{package_id(place[0], files[place[0]])}.{place[1]}")
            found.setdefault(container, set()).update(held)
    return found
