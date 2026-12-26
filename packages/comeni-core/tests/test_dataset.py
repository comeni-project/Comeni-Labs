"""An analysis's data has one description, and what is said of a sample stays with its files."""

import pytest
from comeni_core.data.dataset import DataFile, Dataset, Reference, Sample, moved
from comeni_core.data.fact import Fact
from comeni_core.data.key import PATTERN, is_key, keys
from pydantic import TypeAdapter, ValidationError
from support.awkward import NAMES, SAME_FILE_NAME
from support.contracts import every_field_counts, survives_storage


def file(at: str, **said) -> DataFile:
    return DataFile(**{"at": at, "name": at.rsplit("/", 1)[-1], "folder": at.rsplit("/", 1)[0],
                       "size": 10, "stamp": "10:1", **said})


def sample(name: str, *paths: str, **said) -> Sample:
    return Sample(**{"files": [file(p) for p in paths], "name": name, "key": keys([name])[0],
                     "outcome": "measured", "type_id": "fastq.reads", "measured_under": "x",
                     "facts": [Fact(measurement="read_length", value=101, coverage="head",
                                    pieces=["p"])], **said})


ONE = sample("S1", "/d/a_R1.fq", "/d/a_R2.fq")


def dataset(*samples: Sample, **said) -> Dataset:
    return Dataset(samples=list(samples), **said)


def test_the_contracts_hold():
    whole = dataset(ONE, labels={"condition": {ONE.identity: "wt"}}, references=[
        Reference(file=file("/d/g.fa"), type_id="genome.fasta", reason="the only one")])
    for thing in (file("/d/a"), ONE, whole):
        every_field_counts(thing)
        survives_storage(thing)


def test_a_sample_is_its_files_whatever_it_is_called():
    assert ONE.model_copy(update={"name": "other", "key": "other"}).identity == ONE.identity
    same_name = [sample("reads", path) for path in SAME_FILE_NAME.values()]
    assert same_name[0].identity != same_name[1].identity


def test_a_file_that_changed_is_another_dataset_and_the_same_sample():
    changed = ONE.model_copy(update={"files": [file("/d/a_R1.fq", stamp="10:2"), ONE.files[1]]})
    assert changed.identity == ONE.identity
    assert dataset(changed).identity != dataset(ONE).identity


def test_every_awkward_name_has_a_key_of_its_own():
    made = keys(NAMES)
    assert len({k.lower() for k in made}) == len(NAMES)
    assert all(is_key(k) for k in made)
    assert all(k == n for k, n in zip(made, NAMES, strict=True) if n in ("S1", "S10", "a_b"))
    assert keys(NAMES) == made


def test_the_pattern_and_the_function_agree():
    by_pattern = TypeAdapter(Sample.model_fields["key"].rebuild_annotation())
    for name in (*NAMES, *keys(NAMES), "", "x" * 200, "x" * 201):
        try:
            by_pattern.validate_python(name)
            allowed = True
        except ValidationError:
            allowed = False
        assert allowed is is_key(name), (name, PATTERN)


def test_long_names_stay_apart():
    made = keys(["x" * 300 + "a", "x" * 300 + "b"])
    assert len(set(made)) == 2 and all(is_key(k) for k in made)


def test_a_dataset_refuses_one_sample_twice_and_one_key_twice():
    with pytest.raises(ValidationError, match="one sample twice"):
        dataset(ONE, ONE.model_copy(update={"key": "other"}))
    with pytest.raises(ValidationError, match="share a key"):
        dataset(sample("S1", "/d/a"), sample("s1", "/d/b"))


def test_what_was_said_follows_the_files_into_another_pairing():
    first, second = sample("a_R1", "/d/a_R1.fq"), sample("a_2", "/d/a_2.fq")
    both = sample("a", "/d/a_R1.fq", "/d/a_2.fq")
    assert moved([first, second], [both]) == {first.identity: both.identity,
                                              second.identity: both.identity}
    assert moved([both], [first, second]) == {both.identity: first.identity}


def test_a_sample_whose_folder_is_unticked_has_not_moved():
    assert moved([ONE], [sample("S2", "/e/b_R1.fq")]) == {}
