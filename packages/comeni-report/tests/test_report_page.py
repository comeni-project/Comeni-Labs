"""What the decisions page (#619, #625) guaranteed, kept by the report that replaced it.

It reads `pipeline.yml` alone, so these take a real built pipeline and set the provenance a build
can produce (an AI choice over a rule, a choice nobody made) rather than run an agent.
"""

import re
from datetime import date

from comeni_core.artifact.pipeline import AiChoice, AiPoint, AiProvenance, Pipeline, Why
from comeni_core.plan.decision import ParamDecision
from comeni_core.plan.ir import Overrode
from comeni_core.plan.tiers import Tier, ValueSource
from comeni_report.build import build_report
from comeni_report.facts import ReportInputs
from comeni_report.wording import IN_THE_RUN, SOURCE_WORDS
from markupsafe import escape

HOSTILE = "<script>alert(1)</script> & \"more\""


def _page(pipeline: Pipeline) -> str:
    return build_report(ReportInputs(pipeline=pipeline, name="x", comeni_version="0.0.3",
                                     made_on=date(2026, 12, 18)), "html")


def _section(html: str, key: str) -> str:
    start = html.index(f'<section id="{key}">')
    return html[start:html.index("</section>", start)]


def _first_plain_setting(pipeline: Pipeline):
    for at, step in enumerate(pipeline.steps):
        for i, setting in enumerate(step.settings):
            if setting.at_run is None:
                return at, i
    raise AssertionError("no setting outside the run")


def _with_ai_choice(pipeline: Pipeline) -> tuple[Pipeline, str]:
    steps = list(pipeline.steps)
    at, i = _first_plain_setting(pipeline)
    step, first = steps[at], steps[at].settings[i]
    why = Why(tier=Tier.AMBIGUOUS, source=ValueSource.MODEL, reason=HOSTILE, for_value=first.value,
              overrode=Overrode(rule="the rule-of-thumb rule", value="its own value",
                                cite="a cited paper"))
    steps[at] = step.model_copy(update={"settings": [
        *step.settings[:i], first.model_copy(update={"why": why}), *step.settings[i + 1:]]})
    return pipeline.model_copy(update={
        "steps": steps, "ai": AiProvenance(available=[AiPoint.TIER_4], used=[AiPoint.TIER_4]),
        "ai_choices": [AiChoice(node=step.id, what=f"set {first.name}", reviewed=False)]}), \
        first.name


def test_every_choice_appears_with_its_reason(example):
    html = _page(example)
    reasons = [s.why.reason for step in example.steps for s in step.settings]
    assert reasons
    for step in example.steps:
        assert str(escape(step.why.reason)) in html
        for setting in step.settings:
            assert str(escape(setting.why.reason)) in html


def test_an_ai_choice_over_a_rule_comes_first_with_the_rule_beside_it(example):
    pipeline, name = _with_ai_choice(example)
    html = _page(pipeline)
    choices = _section(html, "choices")
    ai = choices[choices.index("The AI suggested"):]
    assert choices.index("The AI suggested") < choices.index("Standard practice")
    assert str(escape(HOSTILE)) in ai
    assert "the rule-of-thumb rule" in ai and "its own value" in ai
    assert name in ai
    assert "made by the AI" in _section(html, "heads-up")


def test_every_source_has_words():
    assert set(SOURCE_WORDS) == set(ValueSource)


def test_text_is_escaped(example):
    html = _page(_with_ai_choice(example)[0])
    assert "<script>alert" not in html
    assert "&lt;script&gt;" in html


def test_a_value_set_in_the_run_is_not_called_measured(example):
    """#625: STAR's `memory` is set by a rule from what the run measures. Before the run nothing
    is measured, so *Measured* would be false, and it is no heads-up either."""
    in_run = [s for step in example.steps for s in step.settings if s.at_run]
    assert in_run
    html = _page(example)
    choices = _section(html, "choices")
    in_the_run = choices[choices.index(IN_THE_RUN):choices.index("Standard practice")]
    for setting in in_run:
        assert setting.name in in_the_run
    assert "not measured (genome length)" not in _section(html, "heads-up")


def _flag_only(pipeline: Pipeline) -> tuple[Pipeline, str]:
    steps = list(pipeline.steps)
    at, i = _first_plain_setting(pipeline)
    step, first = steps[at], steps[at].settings[i]
    reason = f"nothing decided '{first.name}'; please review"
    why = Why(tier=Tier.AMBIGUOUS, source=ValueSource.RESOLVER, reason=reason)
    steps[at] = step.model_copy(update={"settings": [
        *step.settings[:i], first.model_copy(update={"why": why}), *step.settings[i + 1:]]})
    decision = ParamDecision(key=f"{step.id}.{first.name}", subject=first.name, reason=reason,
                             confidence=0.0, resolved_by="flag-only", tier=Tier.AMBIGUOUS,
                             candidates=[None], chosen=None)
    return pipeline.model_copy(update={"steps": steps, "decisions": [decision]}), reason


def test_a_setting_flagged_with_its_decision_is_listed_once(example):
    """#625: a setting was listed twice, as the setting and as the build's decision."""
    pipeline, reason = _flag_only(example)
    assert _section(_page(pipeline), "choices").count(str(escape(reason))) == 1


def reason_in(choices: str, group: str, reason: str) -> bool:
    start = choices.index(f"<h3>{group}</h3>")
    end = choices.find("<h3>", start + 1)
    return str(escape(reason)) in choices[start:end if end > 0 else None]


def test_nobody_chose_what_no_rule_covered(example):
    """#625: what no rule covered is listed as still undecided, never as a rule's choice."""
    pipeline, _ = _flag_only(example)
    html = _page(pipeline)
    assert "a rule (flag-only)" not in html
    choices = _section(html, "choices")
    assert reason_in(choices, "Still undecided", _)


def test_it_is_a_whole_page_that_prints(example):
    html = _page(example)
    assert html.startswith("<!doctype html>")
    assert "@media print" in html
    assert "<link" not in html and not re.search(r"<script[^>]+src=", html), \
        "self-contained: no fetched assets"
