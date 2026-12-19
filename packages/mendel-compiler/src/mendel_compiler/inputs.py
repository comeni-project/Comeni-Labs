"""How a pipeline takes its per-sample inputs, as one class per form (#648).

`pipeline.yml` names the form (`input_form`); everything that acts on it asks the form's class,
looked up in `FORMS`, as a runner is looked up in Wiener's `runners.KINDS`:

- **`SheetInput`**: `params.input` is a CSV, one row per sample, and every per-sample channel
  is a projection of its columns (`sheet.py`). Every new pipeline with a per-sample input takes
  this form (#650), because a cell can hold any file Nextflow reads, a signed link included.
- **`DirectInput`**: `params.input` is a folder pattern read by the one per-sample channel. A
  saved pipeline may still name it, and it emits exactly what it always did.

The emitter, the gates, the README and a bundle never compare the form: a new form is one class
and one entry here (`tests/guards/test_input_form_branches.py`).
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import ClassVar

from comeni_core.artifact.pipeline import Grain, Pipeline
from comeni_core.plan.tiers import InputForm

from mendel_compiler.groovy import _channel_name, _study
from mendel_compiler.sheet import (
    STUB_SAMPLESHEET,
    TEST_SAMPLESHEET,
    _from_samplesheet,
    _merging,
    stub_samplesheet,
    test_samplesheet,
)

SAMPLESHEET_TEMPLATE = "samplesheet-template.csv"
"""A samplesheet with its header and no rows, for a download."""

STUB_PAIRS = ("sampleA", "sampleB")
"""**Two pairs, not one, and that is the whole reason a live bug survived.**

A Nextflow process with several *queue* inputs runs as many times as the shortest. Every entry
channel was a queue, so a reference genome — one item — capped the run at one invocation and
every sample after the first was silently dropped.

With one pair, N = 1 and the shortest channel is every channel: the gate is green, the counts
matrix is right, and the pipeline is wrong for real data. Two is the smallest fixture that can
tell a value channel from a queue of one."""


class SampleInput(ABC):
    """One way a pipeline takes its per-sample inputs."""

    form: ClassVar[InputForm]

    @abstractmethod
    def channels(self, pipeline: Pipeline) -> list[tuple[str, str]]:
        """Every entry channel, as `(groovy name, expression)`."""

    def merging(self, pipeline: Pipeline) -> tuple[Pipeline, list[str]]:
        """The pipeline as the rest of the emitter sees it, and the lines that merge a sample's
        rows first (#466). Only a sheet has rows to merge."""
        return pipeline, []

    @abstractmethod
    def entry_params(self, pipeline: Pipeline) -> list[str]:
        """The `params.<name>` the laboratory supplies, sorted."""

    def test_param(self, name: str, pipeline: Pipeline) -> str | None:
        """The `test` profile's value for `params.<name>`, or `None` for the type's own
        public example."""
        return None

    def declares_test_data(self, name: str, pipeline: Pipeline) -> bool:
        """Whether entry param `name` has a public example to run the `test` profile on: the
        type of the channel reading it declares one."""
        return any(channel.test_data for channel in pipeline.channels if name in channel.params)

    @abstractmethod
    def stub_param(self, name: str, pipeline: Pipeline) -> str | None:
        """The `stub_data` profile's value for `params.<name>`, or `None` for an empty
        `stub-data/<name>.txt`."""

    def test_files(self, pipeline: Pipeline) -> dict[str, str]:
        """Files the `test` profile names beside the workflow, by name: written by the gate and
        put in a bundle, never in the pipeline (invariant 15)."""
        return {}

    @abstractmethod
    def write_stub_fixtures(self, workdir: Path, data: Path, pipeline: Pipeline | None,
                            params: list[str]) -> set[str]:
        """Write this form's stub inputs; the entry params it covered."""

    def template_files(self, pipeline: Pipeline) -> dict[str, str]:
        """Files a person fills in with their own samples, by name; none when there is nothing
        to fill in."""
        return {}

    @abstractmethod
    def readme_inputs(self, pipeline: Pipeline) -> str:
        """The README's `nextflow run` arguments for a laboratory's own data."""

    def readme_test_note(self) -> str:
        """What the README adds about the test data, after its first sentence."""
        return ""

    def is_column(self, channel) -> bool:
        """Whether `channel` is read from a sheet's column rather than its own parameter."""
        return False


class DirectInput(SampleInput):
    form: ClassVar[InputForm] = InputForm.DIRECT

    def channels(self, pipeline: Pipeline) -> list[tuple[str, str]]:
        return [(_channel_name(channel.name), _study(channel)) for channel in pipeline.channels]

    def entry_params(self, pipeline: Pipeline) -> list[str]:
        return sorted({name for channel in pipeline.channels for name in channel.params})

    def stub_param(self, name: str, pipeline: Pipeline) -> str | None:
        return '"${projectDir}/stub-data/*_R{1,2}.fastq.gz"' if name == "input" else None

    def write_stub_fixtures(self, workdir: Path, data: Path, pipeline: Pipeline | None,
                            params: list[str]) -> set[str]:
        if "input" not in params:
            return set()
        for sample in STUB_PAIRS:
            for mate in ("R1", "R2"):
                (data / f"{sample}_{mate}.fastq.gz").write_bytes(b"")
        return {"input"}

    def readme_inputs(self, pipeline: Pipeline) -> str:
        return " ".join(f"--{name} <{name}>" for name in self.entry_params(pipeline))


class SheetInput(SampleInput):
    form: ClassVar[InputForm] = InputForm.SAMPLESHEET

    def channels(self, pipeline: Pipeline) -> list[tuple[str, str]]:
        return _from_samplesheet(pipeline)

    def merging(self, pipeline: Pipeline) -> tuple[Pipeline, list[str]]:
        return _merging(pipeline)

    def entry_params(self, pipeline: Pipeline) -> list[str]:
        """Every per-sample channel is read from `params.input`, never from its own param, so
        `input` is listed in their place (#484)."""
        names = {name for channel in pipeline.channels if channel.grain is not Grain.SAMPLE
                 for name in channel.params}
        return sorted(names | {"input"})

    def test_param(self, name: str, pipeline: Pipeline) -> str | None:
        # **A samplesheet's `input` is a FILE, and a config block cannot write one**: the gate
        # writes it beside the workflow (`test_files`).
        return f'"${{projectDir}}/{TEST_SAMPLESHEET}"' if name == "input" else None

    def stub_param(self, name: str, pipeline: Pipeline) -> str | None:
        return f'"${{projectDir}}/{STUB_SAMPLESHEET}"' if name == "input" else None

    def declares_test_data(self, name: str, pipeline: Pipeline) -> bool:
        """`input` is the sheet, not a channel's own param: it has an example when every
        per-sample column does (`test_samplesheet` reads each one's `test_data`)."""
        if name != "input":
            return super().declares_test_data(name, pipeline)
        return all(channel.test_data for channel in pipeline.channels
                   if channel.grain is Grain.SAMPLE and channel.table is None)

    def test_files(self, pipeline: Pipeline) -> dict[str, str]:
        return {TEST_SAMPLESHEET: test_samplesheet(pipeline)}

    def write_stub_fixtures(self, workdir: Path, data: Path, pipeline: Pipeline | None,
                            params: list[str]) -> set[str]:
        # A table's `input` is a CSV (#542): two rows of empty files, in the harness, never in
        # the pipeline. Its per-sample channels have no params of their own.
        text, files = stub_samplesheet(pipeline, str(data.resolve()))
        for name in files:
            (data / name).write_bytes(b"")
        (workdir / STUB_SAMPLESHEET).write_text(text)
        return {"input"}

    def readme_inputs(self, pipeline: Pipeline) -> str:
        return "--input <your-samplesheet.csv>"

    def template_files(self, pipeline: Pipeline) -> dict[str, str]:
        header = stub_samplesheet(pipeline, "")[0].splitlines()[0]
        return {SAMPLESHEET_TEMPLATE: header + "\n"}

    def readme_test_note(self) -> str:
        return f" `{TEST_SAMPLESHEET}` lists them, one sample."

    def is_column(self, channel) -> bool:
        return channel.grain is Grain.SAMPLE and channel.table is None


FORMS: dict[InputForm, SampleInput] = {
    InputForm.DIRECT: DirectInput(),
    InputForm.SAMPLESHEET: SheetInput(),
}


def form_of(pipeline) -> SampleInput:
    """The strategy for this pipeline's input form."""
    return FORMS[pipeline.input_form]
