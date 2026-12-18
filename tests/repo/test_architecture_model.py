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
    "mendel-authoring", "wiener-core", "dag-core", "comeni-report",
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


GENERATED_KINDS = {
    "runs": ({"container"}, {"component"}),
    "uses": ({"component"}, {"component"}),
    "imports": ({"library", "application"}, {"library", "application"}),
    "next": ({"you", "engine", "ai", "safety", "stop"}, {"you", "engine", "ai", "safety", "stop"}),
    "back": ({"you", "engine", "ai", "safety", "stop"}, {"you", "engine", "ai", "safety", "stop"}),
}
"""Relationship kinds only the generator writes, and the element kinds each may join. A
hand-drawn arrow given one of these kinds would otherwise slip past the `via` check."""


def test_generated_kinds_join_only_what_the_generator_joins(model):
    kinds = {e["id"]: e["kind"] for e in model["elements"].values()}
    relations = [r for r in model["relations"].values() if r.get("kind") in GENERATED_KINDS]
    assert relations
    wrong = []
    for relation in relations:
        source, target = _endpoint(relation, "source"), _endpoint(relation, "target")
        sources, targets = GENERATED_KINDS[relation["kind"]]
        if kinds.get(source) not in sources or kinds.get(target) not in targets:
            wrong.append(f"{source} -[{relation['kind']}]-> {target}")
    assert not wrong, f"arrows using a generated kind between the wrong elements: {wrong}"


def test_every_via_names_a_real_call_site(model):
    """A level-2 arrow out of a container that runs code cites the function that makes the call
    (`metadata { via 'module:function' }`), or a `frontend/src/` file for the app. A renamed or
    deleted call site breaks this, so a hand-drawn arrow cannot outlive the code it describes.

    The check covers every arrow that is not generated, out of a container that runs code or out
    of the group holding one (an arrow drawn from `comeni.mendel` instead of a container)."""
    relations = list(model["relations"].values())
    runners = {_endpoint(r, "source") for r in relations if r.get("kind") == "runs"}
    groups = {".".join(r.split(".")[:i]) for r in runners for i in range(2, r.count(".") + 1)}
    drawn = [r for r in relations
             if r.get("kind") not in GENERATED_KINDS and _endpoint(r, "source") in runners | groups]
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
                ok = cited.startswith("frontend/src/") and (ROOT / cited).is_file()
            else:
                module, _, name = cited.partition(":")
                ok = bool(name) and _defines(module, name)
            if not ok:
                wrong.append(f"{arrow}: {cited}")
    assert not missing, f"arrows with no via: {missing}"
    assert not wrong, f"via naming nothing: {wrong}"


def _cited(via: str) -> list[str]:
    """Each call site a `via` names that does not exist."""
    wrong = []
    for cited in (v.strip() for v in via.split(",")):
        if cited.startswith("frontend/"):
            ok = cited.startswith("frontend/src/") and (ROOT / cited).is_file()
        else:
            module, _, name = cited.partition(":")
            ok = bool(name) and _defines(module, name)
        if not ok:
            wrong.append(cited)
    return wrong


def test_every_glance_arrow_is_backed_by_the_code(model):
    """"Comeni at a glance" (architecture/glance.c4) draws capabilities that stand for real code.
    An arrow between two of them must match an import between that code (a generated `uses` or
    `runs` arrow, at any depth); an arrow out of one to anything else must name a real call site
    in `via`. Only arrows tagged #planned are exempt; an unbuilt capability stands for nothing."""
    elements = model["elements"]
    stands = {i: (e.get("metadata") or {}).get("stands_for") for i, e in elements.items()
              if e["kind"] == "capability"}
    assert stands, "no capabilities: is architecture/glance.c4 in the model?"
    planned = {i for i, e in elements.items() if "planned" in (e.get("tags") or [])}
    unmapped = sorted(i for i, s in stands.items()
                      if i not in planned and (not s or s not in elements))
    assert not unmapped, f"capabilities standing for no element: {unmapped}"

    code = [(_endpoint(r, "source"), _endpoint(r, "target"))
            for r in model["relations"].values() if r.get("kind") in ("uses", "runs")]

    def under(item: str, top: str) -> bool:
        return item == top or item.startswith(top + ".")

    glance = [r for r in model["relations"].values() if r.get("kind") == "glance"]
    assert glance
    unbacked, wrong = [], []
    for relation in glance:
        if "planned" in (relation.get("tags") or []):
            continue
        source, target = _endpoint(relation, "source"), _endpoint(relation, "target")
        if source not in stands:
            continue  # a person or an outside system acts; nothing in the code to cite
        arrow = f"{source} -> {target}"
        via = (relation.get("metadata") or {}).get("via")
        if target in stands and not via:
            a, b = stands[source], stands[target]
            if not any(under(x, a) and under(y, b) for x, y in code):
                unbacked.append(f"{arrow} ({a} imports nothing of {b})")
        elif not via:
            unbacked.append(f"{arrow} (no via)")
        elif missing := _cited(via):
            wrong.append(f"{arrow}: {missing}")
    assert not unbacked, f"glance arrows the code does not back: {unbacked}"
    assert not wrong, f"via naming nothing: {wrong}"


OVERVIEW_LIMIT = 16
"""Boxes the containers overview may hold. C4's reference container diagram has 8; past about 16 a
fitted view stops being readable (audit, 2026-12-05). The part views hold the rest."""


def test_the_containers_overview_stays_small(model):
    nodes = model["views"]["containers"]["nodes"]
    leaves = [n["id"] for n in nodes if not n.get("children")]
    assert leaves
    assert len(leaves) <= OVERVIEW_LIMIT, f"{len(leaves)} boxes: {sorted(leaves)}"
