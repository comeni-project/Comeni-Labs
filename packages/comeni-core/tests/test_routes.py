"""Each route from a value to the emitted Nextflow is one class, and each sized directive one
`Unit` (audit 4, X15): eight modules asked `via is Via.EXT` their own way."""

import re

from comeni_core.spell.directives import UNIT_TEMPLATES, UNITS
from comeni_core.spell.routes import OMITTABLE, ROUTES, Via, route


def test_every_route_has_one_class():
    assert set(ROUTES) == set(Via)
    assert all(ROUTES[v].via is v for v in Via)
    assert {v for v in Via if route(v).omittable} == set(OMITTABLE) == {Via.EXT, Via.DIRECTIVE}


def test_what_can_be_decided_in_the_run():
    assert route(Via.EXT).decided_at_run(None)
    assert route(Via.DIRECTIVE).decided_at_run("{value} GB")
    assert not route(Via.DIRECTIVE).decided_at_run(None)
    assert not route(Via.META).decided_at_run(None)
    assert not route(Via.POSITIONAL).decided_at_run(None)


def test_a_sized_directive_names_its_unit():
    from mendel_compiler.emit import RESOURCE_LABELS

    assert UNITS["memory"].nextflow_type == "MemoryUnit"
    assert {d: u.templates for d, u in UNITS.items()} == UNIT_TEMPLATES
    memory = [d for _, ds in RESOURCE_LABELS for d in ds if d.startswith("memory")]
    assert memory and all(re.match(UNITS["memory"].label_pattern(), d) for d in memory)
