"""The architecture model agrees with the code: every package, every Compose service, purity.

These read the model LikeC4 exports (`make architecture` writes it first), so they run there
and not in the default suite: they need Node.
"""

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
    "clickhouse": "opt-in telemetry (profile telemetry), not part of how Comeni works",
    "otel-collector": "opt-in telemetry (profile telemetry)",
    "grafana": "opt-in telemetry (profile telemetry)",
}
"""Compose services with no box in the model, and why."""


@pytest.fixture(scope="module")
def model() -> dict:
    if not MODEL.exists():
        pytest.fail("architecture/.build/model.json is missing: run make architecture")
    return json.loads(MODEL.read_text())


def _metadata(model: dict, key: str) -> dict[str, dict]:
    found = {}
    for element in model["elements"].values():
        value = (element.get("metadata") or {}).get(key)
        if value is not None:
            found[value] = element
    return found


def _packages() -> set[str]:
    return {p.name for p in PACKAGES.iterdir() if (p / "pyproject.toml").exists()}


def test_every_package_has_a_component(model):
    packages = _packages()
    assert packages, "no packages found: the comparison below would pass vacuously"
    drawn = _metadata(model, "package")
    assert not packages - set(drawn), (
        f"packages with no architecture.c4: {sorted(packages - set(drawn))}")
    assert not set(drawn) - packages, (
        f"components naming no package: {sorted(set(drawn) - packages)}")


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

    def endpoint(r: dict, end: str) -> str:
        value = r[end]
        return value["model"] if isinstance(value, dict) else value

    wrong = sorted(
        f"{endpoint(r, 'source')} -> {endpoint(r, 'target')}"
        for r in imports
        if endpoint(r, "source") in pure and endpoint(r, "target") not in pure
    )
    assert not wrong, f"pure packages importing impure ones: {wrong}"
