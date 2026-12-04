"""The architecture model agrees with the code: every package, every Compose service, purity.

These read the model LikeC4 exports (`make architecture` writes it first), so they run there
and not in the default suite: they need Node.
"""

import ast
import json

import pytest
import yaml
from support.paths import PACKAGES, ROOT

pytestmark = pytest.mark.architecture

MODEL = ROOT / "architecture" / ".build" / "model.json"

PURE = {
    "comeni-core", "comeni-flow", "mendel-resolver", "mendel-compiler",
    "mendel-authoring", "wiener-core", "dag-core",
}
"""The deterministic packages CLAUDE.md names; their purity is guarded in code by `make guards`."""

LEFT_OUT = {
    "wiki": "serves these documents; not part of Comeni",
}
"""Compose services with no box in the model, and why."""


@pytest.fixture(scope="module")
def model() -> dict:
    if not MODEL.exists():
        pytest.fail("architecture/.build/model.json is missing: run make architecture")
    return json.loads(MODEL.read_text())


def _metadata(model: dict, key: str) -> dict[str, dict]:
    """Metadata value → element; a comma-separated value (`compose 'a, b'`) names several."""
    found = {}
    for element in model["elements"].values():
        value = (element.get("metadata") or {}).get(key)
        if value is not None:
            for part in value.split(",") if key == "compose" else [value]:
                found[part.strip()] = element
    return found


def _defines(module: str, name: str) -> bool:
    """Whether a workspace module defines `name` (a function or class, or `Class.method`)."""
    parts = module.split(".")
    for src in PACKAGES.glob("*/src"):
        for path in (src.joinpath(*parts).with_suffix(".py"), src.joinpath(*parts, "__init__.py")):
            if path.exists():
                tree = ast.parse(path.read_text())
                owner, _, member = name.partition(".")
                for node in tree.body:
                    if getattr(node, "name", None) == owner:
                        return not member or any(
                            getattr(n, "name", None) == member for n in node.body)
                return False
    return False


def _packages() -> set[str]:
    """Every workspace package, and the app (frontend/), which describes itself the same way."""
    return {p.name for p in PACKAGES.iterdir() if (p / "pyproject.toml").exists()} | {"frontend"}


def _endpoint(relation: dict, end: str) -> str:
    value = relation[end]
    return value["model"] if isinstance(value, dict) else value


def test_every_package_is_an_element(model):
    packages = _packages()
    assert len(packages) > 1, "no packages found: the comparison below would pass vacuously"
    drawn = _metadata(model, "package")
    assert not packages - set(drawn), (
        f"packages with no architecture.yml: {sorted(packages - set(drawn))}")
    assert not set(drawn) - packages, (
        f"elements naming no package: {sorted(set(drawn) - packages)}")


def test_every_compose_service_is_drawn_or_left_out(model):
    services = set(yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"])
    assert services, "no Compose services found"
    drawn = set(_metadata(model, "compose"))
    missing = services - drawn - set(LEFT_OUT)
    assert not missing, f"Compose services not in architecture/containers.c4: {sorted(missing)}"
    assert not drawn - services, f"containers naming no service: {sorted(drawn - services)}"
    assert not set(LEFT_OUT) & drawn, "a service is both drawn and left out"


def test_the_pure_packages_are_tagged_pure(model):
    drawn = _metadata(model, "package")
    assert drawn, "no components carry metadata.package"
    tagged = {name for name, e in drawn.items() if "pure" in (e.get("tags") or [])}
    assert tagged == PURE, f"tagged #pure: {sorted(tagged)}; pure: {sorted(PURE)}"


def test_no_import_leaves_a_pure_package_for_an_impure_one(model):
    imports = [r for r in model["relations"].values() if r.get("kind") == "imports"]
    assert imports, "no imports relationships: run uv run python tools/generate_architecture.py"
    pure = {e["id"] for e in model["elements"].values() if "pure" in (e.get("tags") or [])}
    wrong = sorted(
        f"{_endpoint(r, 'source')} -> {_endpoint(r, 'target')}"
        for r in imports
        if _endpoint(r, "source") in pure and _endpoint(r, "target") not in pure
    )
    assert not wrong, f"pure packages importing impure ones: {wrong}"


def test_no_component_of_a_pure_package_uses_an_impure_one(model):
    used = [r for r in model["relations"].values() if r.get("kind") == "uses"]
    assert used, "no uses relationships: run uv run python tools/generate_architecture.py"
    pure = {e["id"] for e in model["elements"].values() if "pure" in (e.get("tags") or [])}

    def package(component: str) -> str:
        return component.rsplit(".", 1)[0]

    wrong = sorted(
        f"{_endpoint(r, 'source')} -> {_endpoint(r, 'target')}"
        for r in used
        if package(_endpoint(r, "source")) in pure and package(_endpoint(r, "target")) not in pure
    )
    assert not wrong, f"pure components using impure ones: {wrong}"


def test_every_via_names_a_real_call_site(model):
    """A level-2 arrow out of a container that runs code cites the function that makes the call
    (`metadata { via 'module:function' }`), or a `frontend/src/` file for the app. A renamed or
    deleted call site breaks this, so a hand-drawn arrow cannot outlive the code it describes."""
    relations = list(model["relations"].values())
    runners = {_endpoint(r, "source") for r in relations if r.get("kind") == "runs"}
    drawn = [r for r in relations
             if not r.get("kind") and _endpoint(r, "source") in runners]
    assert drawn, "no hand-written arrows out of containers that run code"
    missing, wrong = [], []
    for relation in drawn:
        arrow = f"{_endpoint(relation, 'source')} -> {_endpoint(relation, 'target')}"
        via = (relation.get("metadata") or {}).get("via")
        if not via:
            missing.append(arrow)
            continue
        for cited in (v.strip() for v in via.split(",")):
            if cited.startswith("frontend/"):
                ok = (ROOT / cited).exists()
            else:
                module, _, name = cited.partition(":")
                ok = bool(name) and _defines(module, name)
            if not ok:
                wrong.append(f"{arrow}: {cited}")
    assert not missing, f"arrows with no via: {missing}"
    assert not wrong, f"via naming nothing: {wrong}"
