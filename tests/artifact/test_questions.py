"""One list of what a pipeline still needs a person for."""

import pytest
from comeni_core.artifact.questions import QuestionKind, open_questions
from mendel_api.services import blueprint
from support.goals import GOALS


def _asked(goal: str) -> dict[str, QuestionKind]:
    return {q.key: q.kind for q in open_questions(blueprint.resolve(GOALS[goal])[0].pipeline)}


def test_a_fact_nobody_knows_is_a_question():
    """P3: strandedness was in the file as undecided, and nothing asked it."""
    assert _asked("strandedness unknown") == {"fact.strandedness": QuestionKind.FACT}


def test_a_fact_each_samples_row_gives_is_not():
    assert _asked("strandedness varies") == {}


def test_a_tool_nobody_chose_is_asked_at_its_step():
    assert _asked("read length unknown") == {"star_align": QuestionKind.TOOL}


@pytest.mark.parametrize("goal", ["everything known", "a person's value"])
def test_a_setting_left_to_the_tools_default_is_not(goal):
    assert _asked(goal) == {}


def _built(tmp_path, starter_text: str, *registries: str):
    """Build a starter through `mendel build` and load what it wrote."""
    from mendel_compiler import pipeline_file
    from mendel_compiler.cli import main
    from support.paths import ROOT

    starter = tmp_path / "starter.yml"
    starter.write_text(starter_text)
    out = tmp_path / "out"
    extra = [arg for layer in registries for arg in ("--registry", layer)]
    assert main(["build", str(starter), "--out", str(out), "--root", str(ROOT), *extra]) == 0
    return pipeline_file.load(out / "pipeline.yml")


def test_the_curated_star_settings_stay_decided_at_run_time(tmp_path):
    """The three STAR setting rules derive their value from `genome_length`, unknown in the
    example: they are run-time lookups, not rules that cannot apply."""
    from support.paths import ROOT

    pipeline = _built(tmp_path, (ROOT / "examples" / "rnaseq.yml").read_text())
    by_name = {(s.id, t.name): t for s in pipeline.steps for t in s.settings}
    settings = [by_name[k] for k in by_name if k[1] in ("sa_index_nbases", "memory")]
    assert len(settings) == 3, sorted(by_name)
    for setting in settings:
        assert setting.at_run is not None
        assert setting.why.tier.value == 3


def _without(name: str) -> str:
    """The example starter without one measurement."""
    import yaml
    from support.paths import ROOT

    data = yaml.safe_load((ROOT / "examples" / "rnaseq.yml").read_text())
    data["facts"]["measurements"] = [m for m in data["facts"]["measurements"]
                                     if m["measurement"] != name]
    return yaml.safe_dump(data, sort_keys=False)


def _overlay(name: str) -> list[str]:
    from support.paths import ROOT

    return [str(ROOT / "registry"), str(ROOT / "tests" / "fixtures" / "open-gate" / name)]


def test_a_rule_tie_on_an_optional_setting_is_open(tmp_path):
    from support.paths import ROOT

    pipeline = _built(tmp_path, (ROOT / "examples" / "rnaseq.yml").read_text(), *_overlay("tie"))
    [asked] = [q for q in open_questions(pipeline) if q.key == "star_align.seq_platform"]
    assert asked.kind is QuestionKind.SETTING
    assert asked.choices == ["ILLUMINA", "BGI"]


def test_a_rule_that_cannot_apply_to_an_optional_setting_is_open(tmp_path):
    pipeline = _built(tmp_path, _without("n_samples"), *_overlay("no-apply"))
    [asked] = [q for q in open_questions(pipeline) if q.key == "star_align.seq_platform"]
    assert "n_samples" in asked.why_open


def test_with_the_fact_known_the_rule_applies_and_nothing_is_open(tmp_path):
    from support.paths import ROOT

    pipeline = _built(tmp_path, (ROOT / "examples" / "rnaseq.yml").read_text(),
                      *_overlay("no-apply"))
    assert open_questions(pipeline) == []


def test_a_wiring_tie_is_open():
    """Two outputs could feed one port equally well, and nobody chose (`resolve._source_for`)."""
    import yaml
    from comeni_core.artifact.pipeline import Pipeline
    from comeni_core.plan.decision import SourceDecision
    from comeni_core.plan.tiers import Tier
    from support.paths import ROOT

    data = yaml.safe_load((ROOT / "tests/fixtures/saved-pipeline/pipeline.yml").read_text())
    pipeline = Pipeline.model_validate(data)
    step = pipeline.steps[-1].id
    tie = SourceDecision(key=f"{step}.source:bam", subject="source:bam", reason="two equally good",
                         resolved_by="flag-only", tier=Tier.AMBIGUOUS,
                         candidates=["dual.bam", "dual.bam_transcriptome"], chosen="dual.bam")
    asked = open_questions(pipeline.model_copy(update={"decisions": [*pipeline.decisions, tie]}))
    [wiring] = [q for q in asked if q.kind is QuestionKind.WIRING]
    assert wiring.key == f"{step}.source:bam" and wiring.step == step
    assert wiring.choices == ["dual.bam", "dual.bam_transcriptome"]


def test_on_the_canvas_a_tied_optional_setting_needs_you():
    """The canvas reads the same list: a tie on an optional route is `Needs you`, not optional."""
    from mendel_api.services.build import Standing, step_views
    from mendel_compiler import orchestrate, pipeline_file
    from support.paths import ROOT

    goal = pipeline_file.goal_from(ROOT / "examples" / "rnaseq.yml")
    built = orchestrate.build(goal, registry_roots=[ROOT / "registry",
                                                    ROOT / "tests/fixtures/open-gate/tie"])
    [view] = [v for v in step_views(built.pipeline, built.layers) if v.id == "star_align"]
    [setting] = [s for s in view.settings if s.name == "seq_platform"]
    assert setting.open and setting.standing is Standing.OPEN


def test_a_paired_flag_nobody_knows_is_a_question(tmp_path):
    pipeline = _built(tmp_path, _without("paired"))
    assert {q.key: q.kind for q in open_questions(pipeline)} == {"fact.paired": QuestionKind.FACT}


def test_a_read_length_that_varies_branches_and_stops_where_no_row_applies(tmp_path):
    """Per-sample routing is not a question: a sample no row covers stops the run by name."""
    import yaml

    data = yaml.safe_load(_without("read_length"))
    data["intent"].setdefault("constraints", {})["varies"] = ["read_length"]
    pipeline = _built(tmp_path, yaml.safe_dump(data, sort_keys=False))
    assert open_questions(pipeline) == []
    [fallback] = [d for d in pipeline.decisions
                  if d.key == "star_align.if_no_row.implementation:alignment"]
    assert fallback.chosen == "!stop"


# ── `mendel questions`: the study's gate ──────────────────────────────────────────────────


def _build_into(tmp_path, starter_text: str):
    from mendel_compiler.cli import main
    from support.paths import ROOT

    starter = tmp_path / "starter.yml"
    starter.write_text(starter_text)
    out = tmp_path / "out"
    assert main(["build", str(starter), "--out", str(out), "--root", str(ROOT)]) == 0
    return out / "pipeline.yml"


def _questions(capsys, *args):
    from mendel_compiler.cli import main

    code = main(["questions", *map(str, args)])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_nothing_open_is_exit_0_and_silent(tmp_path, capsys):
    from support.paths import ROOT

    built = _build_into(tmp_path, (ROOT / "examples/rnaseq.yml").read_text())
    code, out, _ = _questions(capsys, built)
    assert code == 0 and out == ""


def test_an_open_tool_is_exit_3_and_named(tmp_path, capsys):
    code, out, err = _questions(capsys, _build_into(tmp_path, _without("read_length")))
    assert code == 3
    assert out.startswith("OPEN  star_align  which tool star_align runs — ")
    assert "MD0234" in err


def test_the_json_fields_are_the_study_interface(tmp_path, capsys):
    import json

    code, out, _ = _questions(capsys, _build_into(tmp_path, _without("strandedness")), "--json")
    assert code == 3
    assert json.loads(out) == [{
        "key": "fact.strandedness", "kind": "fact", "step": None, "subject": "strandedness",
        "what": "strandedness",
        "why_open": "nf-core/subread/featurecounts@2.1.1 reads strandedness, and it is not known",
        "choices": ["forward", "reverse", "unstranded"],
    }]


def test_a_starter_is_refused(capsys):
    from support.paths import ROOT

    code, _, err = _questions(capsys, ROOT / "examples/rnaseq.yml")
    assert code == 2 and "MD0233" in err


def test_a_hand_edited_main_nf_is_refused(tmp_path, capsys):
    from support.paths import ROOT

    path = _build_into(tmp_path, (ROOT / "examples/rnaseq.yml").read_text())
    main_nf = path.parent / "main.nf"
    main_nf.write_text(main_nf.read_text() + "\n// edited\n")
    code, _, err = _questions(capsys, path)
    assert code == 2 and "MD0214" in err


def test_a_pipeline_yml_edited_after_the_build_is_refused(tmp_path, capsys):
    """Deleting a tier-4 decision after the build must not pass the gate."""
    import yaml

    path = _build_into(tmp_path, _without("read_length"))
    data = yaml.safe_load(path.read_text())
    data["decisions"] = [d for d in data["decisions"] if d.get("tier") != 4]
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    code, _, err = _questions(capsys, path)
    assert code == 2 and "MD0213" in err


def test_json_is_refused_on_other_verbs(tmp_path, capsys):
    from mendel_compiler.cli import main

    with pytest.raises(SystemExit):
        main(["emit", "x.yml", "--out", str(tmp_path / "o"), "--json"])
    assert "--json" in capsys.readouterr().err


def test_out_is_refused_on_questions(tmp_path, capsys):
    from mendel_compiler.cli import main

    with pytest.raises(SystemExit):
        main(["questions", "x.yml", "--out", str(tmp_path / "o")])
    assert "questions" in capsys.readouterr().err


def _with_read_length(entry: dict) -> str:
    import yaml
    from support.paths import ROOT

    data = yaml.safe_load((ROOT / "examples" / "rnaseq.yml").read_text())
    data["facts"]["measurements"] = [entry if m["measurement"] == "read_length" else m
                                     for m in data["facts"]["measurements"]]
    return yaml.safe_dump(data, sort_keys=False)


def _aligner_premise(pipeline):
    [step] = [s for s in pipeline.steps if s.id == "star_align"]
    [premise] = [p for p in step.why.premise if p.id == "read_length"]
    return step.why, premise


def test_a_measured_starter_builds_on_measured_facts(tmp_path):
    """The study's starters carry what the inspectors measured, recorded as the app records it:
    `source: measured` with the pieces sorted and no evidence (`services/data/facts.py`)."""
    pieces = sorted(["read_length@1.0.0", "fastq@1.1.0"])
    pipeline = _built(tmp_path, _with_read_length(
        {"measurement": "read_length", "value": 150, "source": "measured", "pieces": pieces}))
    why, premise = _aligner_premise(pipeline)
    assert why.tier.value == 3
    assert premise.origin.value == "measured" and list(premise.pieces) == pieces
    assert open_questions(pipeline) == []


def test_a_said_read_length_is_not_recorded_as_measured(tmp_path):
    """The other side of the test above: the origin follows the starter's source."""
    pipeline = _built(tmp_path, _with_read_length(
        {"measurement": "read_length", "value": 150, "source": "said"}))
    _, premise = _aligner_premise(pipeline)
    assert premise.origin.value != "measured"


def test_a_record_with_no_emitted_block_is_refused_as_publish_refuses_it(tmp_path, capsys):
    """One owner for "is this a fresh built pipeline": the same refusal `publish` gives (MD0222)."""
    import yaml
    from support.paths import ROOT

    path = _build_into(tmp_path, (ROOT / "examples/rnaseq.yml").read_text())
    data = yaml.safe_load(path.read_text())
    data.pop("emitted")
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    code, _, err = _questions(capsys, path)
    assert code == 2 and "MD0222" in err


def test_an_answer_outside_an_inapplicable_rules_values_survives_upgrade(tmp_path, capsys):
    """A rule's rows suggest values; they are not the setting's legal values. A person's answer
    outside them is kept on upgrade, as it was before the rule was asked (review I1)."""
    import yaml
    from mendel_compiler import pipeline_file
    from mendel_compiler.cli import main
    from support.paths import ROOT

    registries = _overlay("no-apply")
    starter = tmp_path / "starter.yml"
    starter.write_text(_without("n_samples"))
    out = tmp_path / "out"
    extra = [arg for layer in registries for arg in ("--registry", layer)]
    assert main(["build", str(starter), "--out", str(out), "--root", str(ROOT), *extra]) == 0
    path = out / "pipeline.yml"
    data = yaml.safe_load(path.read_text())
    [step] = [s for s in data["steps"] if s["id"] == "star_align"]
    [setting] = [t for t in step["settings"] if t["name"] == "seq_platform"]
    setting["value"] = "MGI"
    setting["why"].update(reason="the lab sequences on MGI", for_value="MGI")
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    assert main(["emit", str(path), "--out", str(out)]) == 0
    again = tmp_path / "again"
    assert main(["upgrade", str(path), "--out", str(again), "--root", str(ROOT), *extra]) == 0
    upgraded = pipeline_file.load(again / "pipeline.yml")
    [step] = [s for s in upgraded.steps if s.id == "star_align"]
    [setting] = [t for t in step.settings if t.name == "seq_platform"]
    assert setting.value == "MGI"


def test_the_canvas_frame_carries_every_open_question():
    """The Run lock reads one count: every open question, a fact included, not only settings."""
    from mendel_api.authoring.canvas import OfferContext
    from mendel_api.services import registry
    from mendel_api.services.authoring_canvas import frame_of
    from mendel_authoring.drawing import drawing_of

    built = blueprint.resolve(GOALS["strandedness unknown"])[0]
    frame = frame_of(blueprint=built, graph=drawing_of(built.pipeline), placement={},
                     context=OfferContext(draft_revision=0, decision_revision=0,
                                          session_version=0, registry="r"),
                     current=True, layers=registry.stack())
    assert frame.open_questions == len(open_questions(built.pipeline)) == 1
    assert not any(s.open for step in frame.steps for s in step.settings), \
        "the open question is a fact, which no setting shows: counting settings would miss it"
