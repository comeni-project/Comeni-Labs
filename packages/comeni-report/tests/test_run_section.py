"""How the run went: per step, from Wiener's overview of the run."""

from datetime import date

from comeni_report.facts import ReportInputs, RunFacts, facts_of
from comeni_report.sections import build_sections
from comeni_report.sections.base import Items, Paragraph, Table
from wiener_core.overview import ProcessRow


def _run_section(pipeline, run):
    facts = facts_of(ReportInputs(pipeline=pipeline, name="x", comeni_version="0.0.3",
                                  made_on=date(2026, 12, 18), run=run))
    return {s.key: s for s in build_sections(facts)}


def _words(section) -> str:
    out = []
    for b in section.blocks:
        if isinstance(b, Paragraph):
            out.append(b.text)
        elif isinstance(b, Items):
            out += [" ".join(c.text for c in i) for i in b.items]
        elif isinstance(b, Table):
            out += [" | ".join(c.text for c in row) for row in b.rows]
    return "\n".join(out)


def _rows(pipeline, failed_at: int | None = None) -> list[ProcessRow]:
    return [ProcessRow(process=s.process, declared=True, reached=True, tasks=2,
                       done=2 - (i == failed_at), failed=int(i == failed_at))
            for i, s in enumerate(pipeline.steps)]


def test_a_finished_run_says_how_long_it_took_and_each_step(example):
    run = RunFacts(phase="succeeded", started_ms=0, ended_ms=125_000, rows=_rows(example))
    sections = _run_section(example, run)
    text = _words(sections["run"])
    assert "The run finished after 2 min 5 s." in text
    star = next(s for s in example.steps if s.id == "star_align")
    assert any(line.startswith("STAR (align) |") for line in text.splitlines())
    assert star.process
    open_first = next(line for line in text.splitlines() if line.startswith("Open first"))
    assert "Subread" in open_first
    assert "measure" not in open_first.lower(), "a measuring step feeds a fact, not a result"


def test_a_failed_step_is_a_heads_up(example):
    run = RunFacts(phase="failed", started_ms=0, ended_ms=30_000, rows=_rows(example, failed_at=1))
    sections = _run_section(example, run)
    assert "The run failed after 30 s." in _words(sections["run"])
    assert "1 step failed in the run" in _words(sections["heads-up"])


def test_a_run_that_started_nothing_says_so(example):
    sections = _run_section(example, RunFacts(phase="failed", started_ms=0, ended_ms=1_000))
    assert "No step started." in _words(sections["run"])


def test_a_step_the_pipeline_does_not_describe_is_named_as_such(example):
    rows = [ProcessRow(process="SOMETHING_ELSE", declared=False, reached=True, tasks=1, done=1)]
    text = _words(_run_section(example, RunFacts(phase="succeeded", started_ms=0, ended_ms=1,
                                                 rows=rows))["run"])
    assert "not described by this pipeline" in text


def test_declared_steps_never_reached_mean_no_step_started(example):
    """Review #1: Wiener's overview lists every declared step, reached or not."""
    rows = [ProcessRow(process=s.process, declared=True) for s in example.steps]
    text = _words(_run_section(example, RunFacts(phase="failed", started_ms=0, ended_ms=1_000,
                                                 rows=rows))["run"])
    assert "No step started." in text
    assert "Open first" not in text


def test_a_run_that_did_not_finish_is_a_heads_up(example):
    """Review #2: failed, stopped or lost — even with no failed task — is said first."""
    for phase, words in [("failed", "The run failed"), ("cancelled", "The run was stopped"),
                         ("lost", "The run stopped reporting")]:
        sections = _run_section(example, RunFacts(phase=phase, started_ms=0, ended_ms=1_000,
                                                  rows=_rows(example)))
        assert words in _words(sections["heads-up"]), phase
