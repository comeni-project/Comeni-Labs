"""Which component uses which: direct imports in Python, relative imports in the app."""

import sys

from support.paths import ROOT

sys.path.insert(0, str(ROOT / "tools"))

from archmodel.model import load_all  # noqa: E402
from archmodel.uses import uses  # noqa: E402

FOUND = uses(load_all(ROOT), ROOT)


def test_resolver_router_uses_its_rules():
    assert ("comeni.lib.mendel_resolver.router", "comeni.lib.mendel_resolver.rules") in FOUND


def test_a_component_uses_another_package():
    assert ("comeni.app.mendel_api.gates", "comeni.lib.mendel_compiler.gates") in FOUND


def test_build_uses_the_api_client():
    assert ("comeni.app.frontend.build", "comeni.app.frontend.api") in FOUND


def test_no_component_uses_itself():
    assert FOUND
    assert all(a != b for a, b in FOUND)


def test_uses_is_sorted_and_stable():
    assert sorted(FOUND) == FOUND
    assert uses(load_all(ROOT), ROOT) == FOUND


def test_an_import_of_a_package_root_reaches_the_defining_component():
    """`from comeni_ai import Client` is a re-export of comeni_ai.client: a model call must show
    as using validated generation, not vanish (final review, finding 1). The forge's calls moved
    to its agent (forge plan, slice 3); rule learning still imports the root."""
    assert ("comeni.app.mendel_api.rules_learning", "comeni.lib.comeni_ai.generation") in FOUND
    assert ("comeni.app.wiener_api.runs", "comeni.lib.dag_core.layout") in FOUND


def test_a_parenthesised_import_of_a_root_is_followed(tmp_path, monkeypatch):
    import textwrap

    from archmodel.model import load_all as load

    pkg = tmp_path / "packages" / "y"
    (pkg / "src" / "y").mkdir(parents=True)
    (pkg / "pyproject.toml").write_text("")
    (pkg / "src" / "y" / "__init__.py").write_text("from y.inner import Thing\n")
    (pkg / "src" / "y" / "inner.py").write_text("class Thing:\n    pass\n")
    (pkg / "src" / "y" / "user.py").write_text("from y import (\n    Thing,\n)\n")
    (pkg / "architecture.yml").write_text(textwrap.dedent("""
        kind: library
        title: y
        description: A library.
        components:
          inner:
            title: Inner
            description: The inner part.
            modules: [y.inner]
          user:
            title: User
            description: The user.
            modules: [y.user]
    """))
    monkeypatch.syspath_prepend(str(pkg / "src"))
    found = uses(load(tmp_path), tmp_path)
    assert ("comeni.lib.y.user", "comeni.lib.y.inner") in found


def test_a_label_reads_the_same_whatever_order_the_names_came_in():
    """`State` and `state` tie when sorted without case; the label must not follow set order."""
    from archmodel.uses import label

    names = ["state", "State", "Held", "module x", "BEST_ORDER"]
    assert label(set(names)) == "imports BEST_ORDER, Held, State and 2 more"
    assert label(set(reversed(names))) == label(set(names))
    assert label({"module x"}) == "imports module x"
