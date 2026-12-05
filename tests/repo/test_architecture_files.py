"""Each package's `architecture.yml`: it loads strictly, and every module sits in one component."""

import sys
import textwrap

import pytest
from support.paths import ROOT

sys.path.insert(0, str(ROOT / "tools"))

from archmodel.model import (  # noqa: E402
    LoadError,
    component_of,
    coverage,
    load_all,
)


def _package(root, name, yml, modules=()):
    pkg = root / "packages" / name
    (pkg / "src").mkdir(parents=True)
    (pkg / "pyproject.toml").write_text("")
    (pkg / "architecture.yml").write_text(textwrap.dedent(yml))
    for module in modules:
        path = pkg / "src" / (module.replace(".", "/") + ".py")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
    return pkg


LIB = """
kind: library
title: x
description: A library.
components:
  a:
    title: A
    description: The a part.
    modules: [x.a]
  ab:
    title: AB
    description: The deeper part.
    modules: [x.a.b]
"""


def test_a_package_file_loads(tmp_path):
    _package(tmp_path, "x", LIB, ["x.__init__", "x.a.__init__", "x.a.b.c"])
    files = load_all(tmp_path)
    assert set(files) == {"x"}
    assert files["x"].components["ab"].modules == ["x.a.b"]
    assert files["x"].kind == "library"


def test_an_unknown_field_is_refused(tmp_path):
    _package(tmp_path, "x", LIB + "colour: blue\n")
    with pytest.raises(LoadError, match="x"):
        load_all(tmp_path)


def test_a_prefix_claimed_twice_is_refused(tmp_path):
    _package(tmp_path, "x", LIB.replace("modules: [x.a.b]", "modules: [x.a]"))
    with pytest.raises(LoadError, match="x.a.*a.*ab|x.a.*ab.*a"):
        load_all(tmp_path)


def test_component_of_takes_the_longest_prefix(tmp_path):
    _package(tmp_path, "x", LIB)
    files = load_all(tmp_path)
    assert component_of("x.a.b.c", files) == ("x", "ab")
    assert component_of("x.a.z", files) == ("x", "a")
    assert component_of("y.q", files) is None


def test_an_uncovered_module_is_named(tmp_path):
    _package(tmp_path, "x", LIB, ["x.__init__", "x.a.__init__", "x.a.b", "x.stray"])
    assert coverage(tmp_path, load_all(tmp_path)) == ["x.stray is in no component of x"]


def test_a_package_root_is_covered_by_its_package(tmp_path):
    _package(tmp_path, "x", LIB, ["x.__init__", "x.a.__init__", "x.a.b"])
    assert coverage(tmp_path, load_all(tmp_path)) == []


def test_frontend_paths_cover_its_files(tmp_path):
    src = tmp_path / "frontend" / "src"
    (src / "a").mkdir(parents=True)
    (src / "a" / "b.tsx").write_text("")
    (src / "a" / "b.test.tsx").write_text("")
    (src / "loose.ts").write_text("")
    (tmp_path / "frontend" / "architecture.yml").write_text(textwrap.dedent("""
        kind: frontend
        title: The app
        description: The browser app.
        components:
          a:
            title: A
            description: The a area.
            paths: [frontend/src/a]
    """))
    files = load_all(tmp_path)
    assert coverage(tmp_path, files) == ["frontend/src/loose.ts is in no component of frontend"]
    assert component_of("frontend/src/a/b.tsx", files) == ("frontend", "a")


def test_the_repository_is_fully_covered():
    files = load_all(ROOT)
    assert len(files) == 14, sorted(files)
    assert coverage(ROOT, files) == []


def test_a_likec4_keyword_is_refused_as_a_key(tmp_path):
    _package(tmp_path, "x", LIB.replace("  ab:", "  views:"))
    with pytest.raises(LoadError, match="views"):
        load_all(tmp_path)


def test_a_prefix_claimed_by_two_packages_is_refused(tmp_path):
    _package(tmp_path, "x", LIB)
    _package(tmp_path, "y", LIB.replace("title: x", "title: y").replace("x.a.b", "y.b"))
    with pytest.raises(LoadError, match="x.a.*claimed by both x and y|x.a.*y.*x"):
        load_all(tmp_path)


def test_a_prefix_matching_no_module_is_named(tmp_path):
    _package(tmp_path, "x", LIB, ["x.__init__", "x.a.__init__"])
    assert coverage(tmp_path, load_all(tmp_path)) == ["x.a.b (component ab) matches no module of x"]


def test_a_claim_on_another_packages_module_is_named(tmp_path):
    _package(tmp_path, "x", LIB, ["x.__init__", "x.a.__init__", "x.a.b"])
    _package(tmp_path, "y", LIB.replace("title: x", "title: y")
             .replace("modules: [x.a]", "modules: [y.a]").replace("x.a.b", "x.zzz"),
             ["y.__init__", "y.a"])
    problems = coverage(tmp_path, load_all(tmp_path))
    assert "x.zzz (component ab) matches no module of y" in problems


def test_every_package_says_which_part_of_comeni_it_belongs_to():
    files = load_all(ROOT)
    assert files
    assert [name for name, f in files.items() if f.part is None] == []


def test_a_components_own_part_wins_over_its_packages(tmp_path):
    from archmodel.model import part_of

    _package(tmp_path, "x", LIB.replace("kind: library", "kind: library\npart: mendel")
             .replace("    modules: [x.a]\n", "    modules: [x.a]\n    part: forge\n", 1),
             modules=["x.a", "x.ab"])
    file = load_all(tmp_path)["x"]
    assert part_of(file) == "mendel"
    assert part_of(file, "a") == "forge"
    assert part_of(file, "ab") == "mendel"
