"""What moved between a saved pipeline and the same decisions built again (#521)."""

from comeni_core.artifact.pipeline import Pipeline
from mendel_compiler import pipeline_file
from support.paths import FIXTURES

SAVED = FIXTURES / "saved-pipeline" / "pipeline.yml"


def _saved() -> Pipeline:
    return pipeline_file.load(SAVED)


def _with_step(pipeline: Pipeline, index: int, **update) -> Pipeline:
    steps = list(pipeline.steps)
    steps[index] = steps[index].model_copy(update=update)
    return pipeline.model_copy(update={"steps": steps})


def test_the_same_pipeline_has_no_differences():
    assert pipeline_file.differences(_saved(), _saved()) == []


def test_step_order_is_not_a_difference():
    saved = _saved()
    assert len(saved.steps) > 1
    turned = saved.model_copy(update={"steps": list(reversed(saved.steps))})
    assert pipeline_file.differences(saved, turned) == []


def test_a_moved_contract_digest_is_named():
    saved = _saved()
    step = saved.steps[0]
    moved = step.module.model_copy(update={"digest": "sha256:" + "0" * 64})
    said = pipeline_file.differences(saved, _with_step(saved, 0, module=moved))
    assert said == [
        f"step {step.id}: {step.module.contract_id} has changed since the file was saved"]


def test_a_moved_setting_value_is_named_with_both_values():
    saved = _saved()
    index, step = next((i, s) for i, s in enumerate(saved.steps) if s.settings)
    first = step.settings[0]
    changed = [first.model_copy(update={"value": "changed"}), *step.settings[1:]]
    said = pipeline_file.differences(saved, _with_step(saved, index, settings=changed))
    assert said == [f"{step.id}.{first.name}: {first.value!r} in the file, 'changed' now"]


def test_a_step_gone_or_added_is_named():
    saved = _saved()
    gone = saved.steps[-1]
    fewer = saved.model_copy(update={"steps": saved.steps[:-1]})
    assert pipeline_file.differences(saved, fewer) == [
        f"step {gone.id} ({gone.module.contract_id}) is no longer built"]
    assert pipeline_file.differences(fewer, saved) == [
        f"step {gone.id} ({gone.module.contract_id}) is built now and was not in the file"]
