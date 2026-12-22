"""A run parameter's shape is read once, into a type (audit 4, X17)."""

from comeni_core.data.params import Pattern, Staged, shape_of


def test_each_shape_is_recognised():
    staged = shape_of({"stage": [{"sample": "a", "files": ["/d/a_1.fq", "/d/a_2.fq"]}]})
    assert isinstance(staged, Staged) and staged.stage[0].files == ["/d/a_1.fq", "/d/a_2.fq"]
    assert shape_of({"pattern": "/d/*_R{1,2}.fq"}) == Pattern(pattern="/d/*_R{1,2}.fq")


def test_a_plain_or_malformed_value_has_no_shape():
    assert shape_of("x") is None
    assert shape_of({"stage": [{"sample": "a"}]}) is None
    assert shape_of({"stage": "a", "pattern": 3}) is None
