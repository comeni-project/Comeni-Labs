"""**What the engine built is what is shown, saved, compiled and run** (audit 1, 2026-12-19).

The app used to save its drawing of a pipeline, resolved a second time, and lost what a drawing
cannot hold: a value a person set, the rule sending each sample to one tool, the open questions.
"""

from types import SimpleNamespace

import pytest
import yaml
from fastapi.testclient import TestClient
from mendel_agent import direct
from mendel_agent.main import create_app
from mendel_api import agent_hook, jobs
from mendel_api import settings as mendel_settings
from mendel_api.services import builds, decisions, drafts, registry
from mendel_api_tests.building import clean as clean
from mendel_api_tests.database import reachable
from mendel_compiler import pipeline_file
from mendel_compiler.emit import emit, emit_config
from support.goals import GOALS
from support.paths import ROOT

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")

BASE = "/api/pipeline/authoring"
STAMPED = {"ai_choices", "emitted", "gate", "about"}
"""Written on the file when it is saved: what was reviewed, emitted and checked, and by which
registry release. No part of what was built."""


class App:
    """One analysis in the running app, reached as the browser reaches it."""

    def __init__(self, client: TestClient, goal) -> None:
        self.client = client
        session = client.post(BASE, json={"prompt": "gene counts"}).json()["session"]
        self.session, self.draft = session["id"], session["draft_id"]
        decisions.import_goal(self.draft, goal, who="ana", keep_authors=True)
        direct._rebuild(self.session, self.draft, "ana")

    def change(self, **change) -> dict:
        answer = self.client.post(f"{BASE}/{self.session}/changes", json={"change": change})
        assert answer.status_code == 200, answer.text
        return answer.json()["session"]

    def save(self):
        answer = self.client.post(f"/api/pipeline/drafts/{self.draft}/keep", json={})
        assert answer.status_code == 200, answer.text
        return pipeline_file.load(drafts.artifact_path(self.draft))

    def text(self) -> str:
        return self.client.get(f"/api/pipeline/drafts/{self.draft}/artifact").json()["text"]

    @property
    def row(self) -> dict:
        rows = self.client.get("/api/pipeline/drafts").json()["drafts"]
        return next(r for r in rows if r["id"] == self.draft)


@pytest.fixture
def app(clean, monkeypatch, tmp_path):
    async def enqueue(name, *args, job_id=None, queue=jobs.DEFAULT_QUEUE, expires=None):
        return True

    monkeypatch.setattr(jobs, "enqueue", enqueue)
    # A model is configured, as it is when one has set a value.
    monkeypatch.setattr(mendel_settings, "model_access",
                        lambda *a, **k: SimpleNamespace(model="chatgpt/gpt", base_url=None))
    monkeypatch.setattr(drafts, "_output_root", lambda: tmp_path)
    return lambda goal="everything known": App(TestClient(create_app()), GOALS[goal])


def _built(pipeline) -> dict:
    return pipeline.model_dump(mode="json", exclude=STAMPED)


@pytest.mark.parametrize("goal", GOALS)
def test_the_saved_file_is_what_was_built(app, goal):
    one = app(goal)
    built = builds.current(one.draft)
    saved = one.save()
    assert _built(saved) == _built(built.pipeline)
    assert emit(saved) == emit(built.pipeline)
    assert emit_config(saved) == emit_config(built.pipeline)


def _settings(pipeline) -> dict:
    return {s.name: s for step in pipeline.steps for s in step.settings}


def test_a_value_a_person_sets_is_the_value_that_runs(app):
    """The screen said 10 and the run used 0."""
    one = app()
    shown = one.change(kind="parameter", subject="min_mqs", value=10)
    [on_screen] = [s["value"] for step in shown["canvas"]["steps"] for s in step["settings"]
                   if s["name"] == "min_mqs"]
    saved = one.save()
    assert on_screen == "10" and _settings(saved)["min_mqs"].value == 10
    assert "-Q 10" in emit_config(saved)
    assert [(p.name, p.value) for p in saved.intent.constraints.params] == [("min_mqs", 10)]

    opened = one.client.post("/api/pipeline/drafts/import",
                             json={"text": one.text(), "name": "again"}).json()
    again = pipeline_file.load(drafts.artifact_path(opened["draft_id"]))
    assert _settings(again)["min_mqs"].value == 10


def test_a_sample_goes_through_the_one_tool_its_reads_call_for(app):
    """Both aligners ran on every sample, and one result was thrown away."""
    saved = app("read length varies").save()
    aligners = {s.id: s for s in saved.steps if s.id in ("star_align", "hisat2_align")}
    assert len(aligners) == 2
    assert all(step.guard is not None for step in aligners.values())
    [sort] = [s for s in saved.steps if s.id == "samtools_sort"]
    assert {sort.inputs[0].source, *sort.inputs[0].mixed} == {"star_align.bam", "hisat2_align.bam"}


def test_a_choice_with_no_effect_is_told_to_the_person(app):
    one = app("alignments only")
    shown = one.change(kind="parameter", subject="min_mqs", value=10)
    assert shown["not_applied"] == [
        {"choice": "min_mqs = 10", "why": "no step in it has that setting", "by": "person"}]
    assert app().change(kind="parameter", subject="min_mqs", value=10)["not_applied"] == []


def test_an_open_question_is_in_the_file(app):
    saved = app("strandedness unknown").save()
    [asked] = [d for d in saved.decisions if d.key == "subread_featurecounts.fact.strandedness"]
    assert asked.chosen is None and asked.candidates == ["forward", "reverse", "unstranded"]


def test_the_tools_it_chose_between_are_in_the_file(app):
    saved = app("read length unknown").save()
    tied = [d for d in saved.decisions if len(d.candidates) > 1 and d.kind == "producer"]
    assert tied and tied[0].unknown == ["read_length"]


def test_a_changed_value_reads_as_changed_since_saved(app):
    """The drawing holds no such value, so nothing seemed to have changed, and Run used the old
    file."""
    one = app()
    one.save()
    assert one.row["changed_since_kept"] is False and drafts.up_to_date(one.draft)
    one.change(kind="parameter", subject="min_mqs", value=10)
    assert one.row["changed_since_kept"] is True and not drafts.up_to_date(one.draft)
    one.save()
    assert one.row["changed_since_kept"] is False and drafts.up_to_date(one.draft)


def test_what_is_shown_and_compiled_is_what_is_saved(app):
    one = app("read length varies")
    preview = one.client.get(f"{BASE}/{one.session}/preview").json()
    compiled = drafts.emitted(one.draft)
    one.save()
    # All of it but the stamp, which is made of the files as they are written.
    assert preview["text"].split("\nemitted:")[0] == one.text().split("\nemitted:")[0]
    saved = pipeline_file.load(drafts.artifact_path(one.draft))
    assert (compiled.main_nf, compiled.config) == (emit(saved), emit_config(saved))


def test_tools_that_changed_since_the_build_are_built_with_again(app, monkeypatch):
    """A file naming one version of the tools beside the code of another would be neither."""
    one = app()
    agent, again = agent_hook.agent(), []
    real = agent.rebuilt_view
    monkeypatch.setattr(agent, "rebuilt_view", lambda *a: again.append(a) or real(*a),
                        raising=False)
    one.save()
    assert again == [], "nothing changed, so nothing is built"
    monkeypatch.setattr(registry, "digest", lambda: "sha256:" + "0" * 64)
    one.save()
    assert [a[0] for a in again] == [one.draft]


def test_code_of_a_tool_no_longer_used_is_not_left_in_the_folder(app):
    one = app()
    one.save()
    modules = drafts.artifact_path(one.draft).parent / "modules"
    assert (modules / "nf-core/star/align").is_dir()
    for states in (["coordinate_sorted"], []):
        one.change(kind="pin", subject="alignment.bam", states=states,
                   value="nf-core/hisat2/align@2.2.2")
    saved = one.save()
    assert "star_align" not in {s.id for s in saved.steps}
    assert not (modules / "nf-core/star/align").exists()


def test_yaml_holds_the_same_pipeline(app):
    one = app("read length varies")
    saved = one.save()
    assert yaml.safe_load(one.text())["steps"] == saved.model_dump(mode="json")["steps"]


def test_the_agent_is_told_a_fact_nobody_knows_and_asked_to_ask_it(app):
    """P3: strandedness was in the file as undecided, and the agent built on without asking."""
    from mendel_agent.build import resolve
    from mendel_agent.tools import Nothing, ToolContext

    one = app("strandedness unknown")
    seen = resolve(ToolContext(draft_id=one.draft, session_id=one.session, who="ana",
                               expected_revision=None), Nothing())
    [said] = seen.open_values
    assert said.startswith("strandedness: ") and "featurecounts" in said
    assert "strandedness of their library" in (ROOT / "packages/mendel-agent/src/mendel_agent/"
                                               "prompt.md").read_text()
    assert [q["what"] for q in one.row["questions"]] == []  # not saved yet
    one.save()
    assert [q["what"] for q in one.row["questions"]] == ["strandedness"]
