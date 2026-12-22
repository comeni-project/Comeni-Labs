"""A samplesheet cell is parsed as its kind says (audit 4, X15): one branch per kind in
`sheet.py` became one method per kind class. The six strings are today's output, recorded before
the move, so the emitted Groovy is unchanged."""

from types import SimpleNamespace

import pytest
from comeni_core.declared.fact_kinds import FACT_KINDS
from comeni_core.declared.measurement import MeasurementKind
from mendel_compiler import sheet

EXTRA = {"enum": {"values": ["a", "b"]}, "integer": {"minimum": 1, "maximum": 100},
         "number": {"minimum": 0.5}}
RECORDED = {
    'enum':
        '({ -> def c = (row.col ?: \'\').trim(); c == \'\' ? error("samplesheet row ${n} (sample ${row.sample}), column col is required") : c == \'auto\' ? error("samplesheet row ${n} (sample ${row.sample}), column col: auto is allowed only where the run measures the fact") : (c in [\'a\', \'b\'] ? c : error("samplesheet row ${n} (sample ${row.sample}), column col: \'${c}\' is not one of a, b")) }())',  # noqa: E501
    'boolean':
        '({ -> def c = (row.col ?: \'\').trim(); c == \'\' ? error("samplesheet row ${n} (sample ${row.sample}), column col is required") : c == \'auto\' ? error("samplesheet row ${n} (sample ${row.sample}), column col: auto is allowed only where the run measures the fact") : (c == \'true\' ? true : c == \'false\' ? false : error("samplesheet row ${n} (sample ${row.sample}), column col: \'${c}\' is not one of true, false")) }())',  # noqa: E501
    'key':
        '({ -> def c = (row.col ?: \'\').trim(); c == \'\' ? error("samplesheet row ${n} (sample ${row.sample}), column col is required") : c == \'auto\' ? error("samplesheet row ${n} (sample ${row.sample}), column col: auto is allowed only where the run measures the fact") : (c ==~ /[A-Za-z0-9_.-]+/ ? c : error("samplesheet row ${n} (sample ${row.sample}), column col: \'${c}\' is not a key: letters, digits and _ . - only")) }())',  # noqa: E501
    'sample_ref':
        '({ -> def c = (row.col ?: \'\').trim(); c == \'\' ? error("samplesheet row ${n} (sample ${row.sample}), column col is required") : c == \'auto\' ? error("samplesheet row ${n} (sample ${row.sample}), column col: auto is allowed only where the run measures the fact") : (c ==~ /[A-Za-z0-9_.-]+/ ? c : error("samplesheet row ${n} (sample ${row.sample}), column col: \'${c}\' is not a key: letters, digits and _ . - only")) }())',  # noqa: E501
    'integer':
        '({ -> def c = (row.col ?: \'\').trim(); c == \'\' ? error("samplesheet row ${n} (sample ${row.sample}), column col is required") : c == \'auto\' ? error("samplesheet row ${n} (sample ${row.sample}), column col: auto is allowed only where the run measures the fact") : ({ -> def x = (c ==~ /-?\\d+/ ? (c as long) : error("samplesheet row ${n} (sample ${row.sample}), column col: \'${c}\' is not a whole number")); x < 1.0 ? error("samplesheet row ${n} (sample ${row.sample}), column col: \'${c}\' is below 1") : x > 100.0 ? error("samplesheet row ${n} (sample ${row.sample}), column col: \'${c}\' is above 100") : x }()) }())',  # noqa: E501
    'number':
        '({ -> def c = (row.col ?: \'\').trim(); c == \'\' ? error("samplesheet row ${n} (sample ${row.sample}), column col is required") : c == \'auto\' ? error("samplesheet row ${n} (sample ${row.sample}), column col: auto is allowed only where the run measures the fact") : ({ -> def x = (c.isBigDecimal() ? (c as BigDecimal) : error("samplesheet row ${n} (sample ${row.sample}), column col: \'${c}\' is not a number")); x < 0.5 ? error("samplesheet row ${n} (sample ${row.sample}), column col: \'${c}\' is below 0.5") : x }()) }())',  # noqa: E501
}


@pytest.mark.parametrize("kind", sorted(RECORDED))
def test_each_kind_spells_its_cell(kind):
    extra = EXTRA.get(kind, {})
    fact = SimpleNamespace(kind=MeasurementKind(kind), column="col", measurement="m",
                           values=extra.get("values", []), minimum=extra.get("minimum"),
                           maximum=extra.get("maximum"), required=True, auto=False)
    assert sheet._stated_cell(fact) == RECORDED[kind]


def test_the_cell_pattern_is_the_class_pattern():
    for kind in (MeasurementKind.INTEGER, MeasurementKind.KEY):
        assert FACT_KINDS[kind].TEXT in RECORDED[kind.value]
