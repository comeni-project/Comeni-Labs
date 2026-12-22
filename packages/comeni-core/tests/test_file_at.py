"""One rule says which value names a file, and where it is (audit 4, X5)."""

import pytest
from comeni_core.data.placement import Cloud, Local, Unplaceable, file_at, is_file, plan


@pytest.mark.parametrize(("value", "found"), [
    ("/data/a.fq", Local("/data/a.fq")),
    ("file:///data/a.fq", Local("/data/a.fq")),
    ("s3://b/a.fq", Cloud("s3://b/a.fq")),
    ("az://c/a.fq", Cloud("az://c/a.fq")),
])
def test_a_file_is_found_where_it_is(value, found):
    assert file_at(value) == found and is_file(value)


@pytest.mark.parametrize("value", ["~/a.fq", "gs://b/a.fq", "http://x/a", "../a", "file://a.fq"])
def test_a_place_comeni_cannot_read_is_unplaceable_and_says_why(value):
    found = file_at(value)
    assert isinstance(found, Unplaceable) and found.text == value and found.why
    assert not is_file(value)


@pytest.mark.parametrize("value", ["text/plain", 3, "a.fq", "reverse", None])
def test_a_value_that_names_no_file_is_none(value):
    assert file_at(value) is None


def test_a_file_url_is_placed_as_the_path_it_names():
    """Before: admitted as /data/a.fq, then not placed, so a remote runner got a path that only
    exists on this machine."""
    placed = plan({"reads": "file:///data/a.fq"})
    assert [p.file.at for p in placed.files] == ["/data/a.fq"]
