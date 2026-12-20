"""One identity for each main object: it covers every field, says what it is of, and is the same in
any process."""

import os
import subprocess
import sys
from enum import StrEnum
from typing import ClassVar

import pytest
from comeni_core.identity import Identified, Identity, Kind
from pydantic import Field, TypeAdapter, ValidationError
from support.contracts import Uncounted, every_field_counts, survives_storage


class Colour(StrEnum):
    RED = "red"
    BLUE = "blue"


class Thing(Identified):
    kind: ClassVar[Kind] = Kind.DATASET

    name: str
    size: int = 3
    on: bool = True
    note: str | None = None
    tags: frozenset[str] = frozenset()
    parts: list[str] = Field(default_factory=list)
    colour: Colour = Colour.RED


FULL = Thing(name="a", note="n", tags=frozenset({"x", "y", "z"}), parts=["p", "q"])


def test_every_field_counts():
    assert every_field_counts(FULL) >= len(Thing.model_fields)


def test_it_survives_storage():
    survives_storage(FULL)


def test_an_identity_says_what_it_is_of():
    assert FULL.identity.startswith("dataset:sha256:")
    assert FULL.identity.kind is Kind.DATASET


def test_two_kinds_are_never_equal():
    class Other(Thing):
        kind: ClassVar[Kind] = Kind.RECORD

    other = Other(**FULL.model_dump())
    assert other.identity != FULL.identity
    assert other.identity.rsplit(":", 1)[1] != FULL.identity.rsplit(":", 1)[1]


def test_order_matters_in_a_list_and_not_in_a_set():
    assert FULL.model_copy(update={"parts": ["q", "p"]}).identity != FULL.identity
    again = Thing(name="a", note="n", tags=frozenset(["z", "y", "x"]), parts=["p", "q"])
    assert again.identity == FULL.identity


def test_fields_cannot_run_into_each_other():
    assert Thing(name="ab", parts=["c"]).identity != Thing(name="a", parts=["bc"]).identity
    assert Thing(name="a", parts=["b,c"]).identity != Thing(name="a", parts=["b", "c"]).identity
    assert Thing(name="a", note="null").identity != Thing(name="a", note=None).identity


def test_it_cannot_be_edited():
    with pytest.raises(ValidationError):
        FULL.name = "b"
    with pytest.raises(ValidationError):
        Thing(name="a", unheard_of=1)


# ---------------- a field that does not count says why ----------------


def test_a_field_left_out_gives_its_reason():
    class Named(Identified):
        kind: ClassVar[Kind] = Kind.SAMPLE
        not_identity: ClassVar[dict[str, str]] = {"label": "people rename samples"}

        files: list[str]
        label: str

    one = Named(files=["a"], label="x")
    assert one.model_copy(update={"label": "y"}).identity == one.identity
    every_field_counts(one)


@pytest.mark.parametrize("left_out, says", [({"gone": "why"}, "gone"), ({"size": " "}, "reason")])
def test_a_wrong_exception_is_refused_when_the_class_is_made(left_out, says):
    with pytest.raises(TypeError, match=says):
        type("Bad", (Thing,), {"not_identity": left_out, "__module__": __name__,
                               "__annotations__": {"not_identity": ClassVar[dict[str, str]]}})


def test_a_class_must_name_its_kind():
    with pytest.raises(TypeError, match="kind"):
        class Nameless(Identified):
            name: str


def test_the_contract_catches_an_uncounted_field():
    """The check itself: an identity that forgets a field is caught."""
    class Forgetful(Thing):
        @property
        def identity(self) -> Identity:
            return Thing(**{**self.model_dump(), "size": 0}).identity

    with pytest.raises(Uncounted, match="size"):
        every_field_counts(Forgetful(**FULL.model_dump()))


def test_the_contract_refuses_an_example_it_cannot_judge():
    with pytest.raises(AssertionError, match="parts"):
        every_field_counts(FULL.model_copy(update={"parts": []}))


# ---------------- the value itself ----------------


@pytest.mark.parametrize("text", [
    "", "sha256:" + "a" * 64, "dataset:sha256:" + "a" * 63, "dataset:sha256:" + "A" * 64,
    "nonsense:sha256:" + "a" * 64, "dataset:md5:" + "a" * 64, "dataset:sha256:" + "a" * 64 + "\n"])
def test_text_that_is_not_an_identity_is_refused(text):
    with pytest.raises(ValueError):
        Identity(text)
    with pytest.raises(ValidationError):
        TypeAdapter(Identity).validate_python(text)


def test_an_identity_is_stored_as_its_text():
    adapter = TypeAdapter(Identity)
    back = adapter.validate_json(adapter.dump_json(FULL.identity))
    assert back == FULL.identity and back.kind is Kind.DATASET


def test_every_process_agrees():
    """Sets have no order of their own, and Python shuffles them differently in each process."""
    code = ("from typing import ClassVar\n"
            "from comeni_core.identity import Identified, Kind\n"
            "class T(Identified):\n"
            "    kind: ClassVar[Kind] = Kind.DATASET\n"
            "    tags: frozenset[str]\n"
            "print(T(tags=frozenset('abcdefghij')).identity)\n")
    said = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                           env={**os.environ, "PYTHONHASHSEED": str(seed)}).stdout
            for seed in range(4)}
    assert len(said) == 1
