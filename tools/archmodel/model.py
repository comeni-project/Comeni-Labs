"""Each package's `architecture.yml`: what it is, what it runs, and its components.

A component is a named group of modules (Python) or folders (the frontend). A module belongs to
the component with the longest matching prefix; a package's root modules belong to the package.
`coverage` names every module or file no component holds, so new code cannot fall off the map.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError


class LoadError(Exception):
    """A package file that does not load, or claims what another component claims."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


Part = Literal["mendel", "forge", "wiener", "shared"]
"""Which part of Comeni a package or component belongs to; it sets its colour in every view."""


class Component(_Strict):
    title: str
    description: str
    modules: list[str] = []
    paths: list[str] = []
    crosscutting: bool = False
    tag: Literal["test-support", "migrations"] | None = None
    part: Part | None = None
    """Only where it differs from its package's (the forge's routes inside mendel-api)."""


class PackageFile(_Strict):
    kind: Literal["library", "application", "frontend"]
    part: Part | None = None
    title: str
    description: str
    pure: bool = False
    runs: dict[str, str] = {}
    components: dict[str, Component]


def _files_of(root: Path) -> list[tuple[str, Path]]:
    found = [(p.parent.name, p) for p in sorted((root / "packages").glob("*/architecture.yml"))]
    frontend = root / "frontend" / "architecture.yml"
    if frontend.exists():
        found.append(("frontend", frontend))
    return found


RESERVED = frozenset({
    "model", "views", "view", "specification", "element", "tag", "relationship", "include",
    "exclude", "style", "extend", "dynamic", "deployment", "global", "group", "title",
    "description", "technology", "link", "metadata", "icon", "color", "shape", "it", "this",
    "with", "where", "kind", "notation", "navigateTo", "autoLayout", "instanceOf",
})
"""LikeC4 keywords, which cannot be element names."""


def _check_claims(name: str, file: PackageFile) -> None:
    claimed: dict[str, str] = {}
    for key, component in file.components.items():
        if key in RESERVED:
            raise LoadError(f"{name}: {key} is a LikeC4 keyword; name the component otherwise")
        for prefix in component.modules + component.paths:
            if prefix in claimed:
                raise LoadError(f"{name}: {prefix} is claimed by {claimed[prefix]} and {key}")
            claimed[prefix] = key


def load_all(root: Path) -> dict[str, PackageFile]:
    """Every package file, by package directory name (`frontend` for the app)."""
    files = {}
    for name, path in _files_of(root):
        try:
            file = PackageFile.model_validate(yaml.safe_load(path.read_text()))
        except (ValidationError, yaml.YAMLError) as error:
            raise LoadError(f"{name}: {error}") from error
        _check_claims(name, file)
        files[name] = file
    owner: dict[str, str] = {}
    for name, file in files.items():
        for component in file.components.values():
            for prefix in component.modules + component.paths:
                if prefix in owner and owner[prefix] != name:
                    raise LoadError(f"{prefix} is claimed by both {owner[prefix]} and {name}")
                owner[prefix] = name
    return files


def part_of(file: PackageFile, component: str | None = None) -> str:
    """A component's part, else its package's; `shared` when neither says."""
    own = file.components[component].part if component else None
    return own or file.part or "shared"


def package_id(name: str, file: PackageFile) -> str:
    """`comeni.lib.<pkg>` for a library, `comeni.app.<pkg>` otherwise."""
    group = "lib" if file.kind == "library" else "app"
    return f"comeni.{group}.{name.replace('-', '_')}"


def _matches(item: str, prefix: str) -> bool:
    if "/" in prefix:
        return item == prefix or item.startswith(prefix.rstrip("/") + "/")
    return item == prefix or item.startswith(prefix + ".")


def component_of(item: str, files: dict[str, PackageFile]) -> tuple[str, str] | None:
    """The (package, component) holding a dotted module or a frontend path; longest prefix."""
    best: tuple[int, str, str] | None = None
    for name, file in files.items():
        for key, component in file.components.items():
            for prefix in component.modules + component.paths:
                if _matches(item, prefix) and (best is None or len(prefix) > best[0]):
                    best = (len(prefix), name, key)
    return (best[1], best[2]) if best else None


def python_modules(root: Path, package: str) -> list[str]:
    """Every dotted module of a workspace package (`__init__` as the package itself)."""
    src = root / "packages" / package / "src"
    found = []
    for path in sorted(src.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        parts = list(path.relative_to(src).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if parts:
            found.append(".".join(parts))
    return found


def frontend_files(root: Path) -> list[str]:
    """Every TypeScript source of the app, tests left out, as repository-relative paths."""
    src = root / "frontend" / "src"
    return sorted(
        str(p.relative_to(root)) for p in src.rglob("*.ts*")
        if ".test." not in p.name and "node_modules" not in p.parts
    )


def _is_root(module: str, file: PackageFile) -> bool:
    """A package root (`x`, or `x.sub` that only groups) belongs to its package."""
    return any(
        prefix.startswith(module + ".")
        for component in file.components.values() for prefix in component.modules
    )


def coverage(root: Path, files: dict[str, PackageFile]) -> list[str]:
    """Each module or frontend file no component holds, as a sentence."""
    problems = []
    for name, file in files.items():
        items = frontend_files(root) if file.kind == "frontend" else python_modules(root, name)
        for key, component in file.components.items():
            for prefix in component.modules + component.paths:
                if not any(_matches(item, prefix) for item in items):
                    problems.append(f"{prefix} (component {key}) matches no module of {name}")
        for item in items:
            found = component_of(item, {name: file})
            if found is None and not (file.kind != "frontend" and _is_root(item, file)):
                problems.append(f"{item} is in no component of {name}")
    return problems
