"""Each main object is made in one place (audit 3, 2026-12-20).

A second maker is how two descriptions of one thing start to differ: the drawing was turned back
into a pipeline, and a run's samples were looked up again by name. Reading a stored object back
(`model_validate`) is not making one.
"""

import ast

from support.paths import ROOT

MAKERS = {
    "Build": {"mendel-resolver/src/mendel_resolver", "mendel-api/src/mendel_api/services"},
    "Bundle": {"comeni-core/src/comeni_core/artifact/bundle.py"},
    "Dataset": {"mendel-api/src/mendel_api/services/data/stored.py"},
    "Sample": {
        "mendel-api/src/mendel_api/services/data/scan.py",
        "mendel-api/src/mendel_api/services/data/edits.py",  # a pair made by hand, measured then
        "mendel-api/src/mendel_api/services/data/stored.py",  # only to ask for an identity
    },
    "DataFile": {
        "mendel-api/src/mendel_api/services/data/files.py",
        "mendel-api/src/mendel_api/routes/data.py",  # a cloud file the API may not read yet
        "comeni-core/src/comeni_core/data/placement.py",  # one a run sent by hand names
    },
}
SOURCES = [p for p in (ROOT / "packages").glob("*/src/**/*.py")]


def _made(name: str) -> set[str]:
    """Every file calling `name(...)`, where that name is the main object and no other class."""
    found = set()
    for path in SOURCES:
        text = path.read_text()
        if f"{name}(" not in text:
            continue
        tree = ast.parse(text)
        ours = any(isinstance(node, ast.ImportFrom) and (node.module or "").startswith(
            ("comeni_core.data", "comeni_core.artifact.bundle", "comeni_core.artifact.build"))
            and any(alias.name == name for alias in node.names) for node in ast.walk(tree))
        if ours and any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id == name for node in ast.walk(tree)):
            found.add(path.relative_to(ROOT / "packages").as_posix())
    return found


def test_each_main_object_is_made_in_one_place():
    assert len(SOURCES) > 200
    strays = {name: sorted(path for path in _made(name)
                           if not any(path.startswith(place) for place in places))
              for name, places in MAKERS.items()}
    assert {name: where for name, where in strays.items() if where} == {}


def test_the_search_finds_the_makers_there_are():
    assert all(_made(name) for name in ("Build", "Dataset", "Sample", "DataFile"))


def test_nothing_is_kept_by_a_samples_name():
    """A label or choice is kept by the sample's identity. `stored.py` is the only reader of the
    stored form, so no other code can look one up by name."""
    data = ROOT / "packages/mendel-api/src/mendel_api"
    strays = [path.relative_to(data).as_posix()
              for path in [*data.rglob("*.py"),
                           *(ROOT / "packages/mendel-agent/src").rglob("*.py")]
              for word in ('["name"] for s in', 's["files"]', 's.get("left_out")')
              if word in path.read_text()]
    assert strays == []
