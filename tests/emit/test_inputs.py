"""The input form is a strategy (#648): one class per form, chosen from a table, and the
emitter, the gates, the README and the bundle ask it instead of branching on the enum."""

import pytest
from comeni_core.plan.tiers import InputForm
from mendel_compiler import inputs
from mendel_compiler.sheet import TEST_SAMPLESHEET


def test_every_form_has_exactly_one_strategy():
    assert set(inputs.FORMS) == set(InputForm)
    for form, strategy in inputs.FORMS.items():
        assert strategy.form is form


@pytest.mark.parametrize("form", list(InputForm))
def test_form_of_follows_the_pipeline(form):
    class Stub:
        input_form = form

    assert inputs.form_of(Stub()).form is form


def test_a_direct_pipeline_writes_no_test_files():
    assert inputs.FORMS[InputForm.DIRECT].test_files(object()) == {}


def test_a_sheet_writes_its_test_samplesheet(monkeypatch):
    monkeypatch.setattr(inputs, "test_samplesheet", lambda pipeline: "sample\n")
    files = inputs.FORMS[InputForm.SAMPLESHEET].test_files(object())
    assert list(files) == [TEST_SAMPLESHEET]
    assert files[TEST_SAMPLESHEET] == "sample\n"
