"""What the list of analyses counts, without the storage. **Runs in CI, where the route tests
cannot**: `_load` and `_output_root` are stood in for, and the pipeline is the engine's build."""

from comeni_core.artifact import questions
from mendel_api.services import blueprint, drafts
from mendel_authoring.drawing import drawn
from mendel_resolver.goal import Goal
from support.example import example_mapping
from support.goals import GOALS

# --- the listing: what the front door's *by pipeline* table reads ------------------------
#
# These exercise `_provenance_of` against a real kept artifact rather than the query, because
# the query needs Postgres and CI has none — the same split this file's header describes for
# `keep`. `test_drafts.py` covers the route where a database exists.


def _kept(monkeypatch, tmp_path, goal=None):
    """Keep the engine's build of a goal (the example RNA-seq one unless given) and hand back the
    `Pipeline` that was written."""
    from mendel_compiler import pipeline_file

    build, _ = blueprint.resolve(goal or Goal.model_validate(example_mapping()))
    monkeypatch.setattr(drafts, "_load", lambda draft_id: drafts.Stored(drawn(build), build=build))
    monkeypatch.setattr(drafts, "_record_kept", lambda *recorded: None)
    monkeypatch.setattr(drafts, "_output_root", lambda: tmp_path)
    return pipeline_file.load(drafts.keep("d1"))


def test_provenance_counts_every_decision_and_not_only_the_steps(monkeypatch, tmp_path):
    """Steps AND settings, because both carry a tier and both can be tier 4.

    `services/build.py` shipped the other version once: counting steps only reported *0 needing
    your decision* on a pipeline whose `seq_platform` exits at tier 4 — understating on the one
    element that carries the product's claim.
    """
    pipeline = _kept(monkeypatch, tmp_path)
    provenance, _, _ = drafts._provenance_of(pipeline)

    decisions = (
        provenance.settled
        + provenance.measured
        + provenance.open
        + provenance.optional
        + provenance.by_person
        + provenance.by_model
    )
    settings = sum(len(step.settings) for step in pipeline.steps)
    assert decisions == len(pipeline.steps) + settings, (
        "a decision was dropped: the bar must total every step and every setting"
    )


def test_a_tier_three_value_is_not_counted_as_settled(monkeypatch, tmp_path):
    """**The honesty of the whole bar.** A rule matched measured data, which is the machinery
    working — and the premise behind the measurement still needs a person. Counting tier 3 as
    settled turns the one element carrying the claim into the one element overstating it, which
    is what `Provenance.tsx` says in the same words on the other side of the wire."""
    pipeline = _kept(monkeypatch, tmp_path)
    provenance, _, _ = drafts._provenance_of(pipeline)

    whys = [step.why for step in pipeline.steps]
    whys += [s.why for step in pipeline.steps for s in step.settings]
    assert provenance.settled == sum(1 for w in whys if int(w.tier) in (1, 2))
    assert provenance.measured == sum(1 for w in whys if int(w.tier) == 3)


def test_a_choice_a_person_made_is_not_a_choice_waiting_on_one(monkeypatch, tmp_path):
    """**Tier 4 is three different facts and only one of them needs anybody.** A tool a person
    chose is tier 4 with `source: human`, which `MD0220` says clears it; counting raw tier 4
    reported settled choices as open. Crying wolf is the same failure as hiding."""
    pipeline = _kept(monkeypatch, tmp_path, GOALS["a person's tool"])
    provenance, named, _ = drafts._provenance_of(pipeline)

    assert provenance.by_person >= 1, "the fixture stopped holding a person's choice"
    assert provenance.open == 0, (
        f"nothing waits on a person; got {provenance.open} ({[(q.step, q.subject) for q in named]})"
    )


def test_a_model_s_answer_is_not_a_person_s(monkeypatch, tmp_path):
    """The 4→5 schema bump exists so an agent-assembled pipeline does not read as one a person
    chose. Folding both into one number here would undo that at the last step."""
    provenance, _, _ = drafts._provenance_of(
        _kept(monkeypatch, tmp_path, GOALS["a person's tool"]))
    assert provenance.by_person > 0
    assert provenance.by_model == 0, "nothing in this fixture was answered by a model"


def test_waiting_on_a_person_names_the_values(monkeypatch, tmp_path):
    """*'strandedness and fragment size', not '2 items'.* A count is what you write when you
    have not looked — `ov-settled`. `star_align.seq_platform` is optional on its `ext` route
    (#384), so no route is treated as optional here: this is about naming."""
    pipeline = _kept(monkeypatch, tmp_path)
    monkeypatch.setattr(questions, "OMITTABLE", frozenset())
    provenance, named, unnamed = drafts._provenance_of(pipeline)

    assert provenance.open, "the pipeline has an unanswered value; the fixture stopped being one"
    assert named, "an open value was counted and not named"
    assert unnamed == 0, "nothing was capped, so nothing may be reported as unnamed"
    assert ("star_align", "seq_platform") in [(q.step, q.subject) for q in named]


def test_naming_open_values_is_capped_and_says_how_many_it_did_not_name(monkeypatch, tmp_path):
    """A cap that truncates silently is a count wearing a list's clothes. No route is treated as
    optional (#384), so the spine's `seq_platform` is a value to name."""
    pipeline = _kept(monkeypatch, tmp_path)
    monkeypatch.setattr(questions, "OMITTABLE", frozenset())
    monkeypatch.setattr(drafts, "_NAMED_AT_MOST", 0)
    provenance, named, unnamed = drafts._provenance_of(pipeline)

    assert named == []
    # `unnamed` accounts for open SETTINGS that were not named. A tier-4 *step* is counted and
    # never named — the page's sentence is about values — so it is not in this remainder.
    open_settings = sum(
        1
        for step in pipeline.steps
        for s in step.settings
        if int(s.why.tier) == 4 and str(s.why.source) not in ("human", "model")
    )
    assert unnamed == open_settings
    assert provenance.open == open_settings
