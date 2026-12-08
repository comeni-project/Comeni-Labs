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


class _Channel:
    def __init__(self, param, grain, test_data, table=None):
        self.params, self.param, self.grain = [param], param, grain
        self.test_data, self.table = test_data, table


class _Sheet:
    input_form = InputForm.SAMPLESHEET

    def __init__(self, *channels):
        self.channels = list(channels)


def test_a_sheets_input_is_judged_by_its_sample_channels():
    """`input` is the sheet itself, not any channel's own parameter: its test data is declared
    when every sample channel's is, whatever those channels' params are called."""
    from comeni_core.plan.tiers import Grain

    sheet = inputs.FORMS[InputForm.SAMPLESHEET]
    declared = _Sheet(_Channel("reads", Grain.SAMPLE, ["r1.fq.gz", "r2.fq.gz"]),
                      _Channel("fasta", Grain.STUDY, ["g.fa"]))
    assert sheet.declares_test_data("input", declared)
    assert sheet.declares_test_data("fasta", declared)
    undeclared = _Sheet(_Channel("reads", Grain.SAMPLE, []), _Channel("fasta", Grain.STUDY, []))
    assert not sheet.declares_test_data("input", undeclared)
    assert not sheet.declares_test_data("fasta", undeclared)


def test_which_channels_are_sheet_columns():
    """A per-sample channel is a column of a sheet and never of a direct pipeline; a study
    channel or a table of its own is never one."""
    from comeni_core.plan.tiers import Grain

    reads, fasta = _Channel("reads", Grain.SAMPLE, []), _Channel("fasta", Grain.STUDY, [])
    table = _Channel("db", Grain.SAMPLE, [], table=object())
    sheet, direct = inputs.FORMS[InputForm.SAMPLESHEET], inputs.FORMS[InputForm.DIRECT]
    assert sheet.is_column(reads) and not sheet.is_column(fasta) and not sheet.is_column(table)
    assert not direct.is_column(reads)
