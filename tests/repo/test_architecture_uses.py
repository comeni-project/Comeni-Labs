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
