"""The rendered report: the same bytes every time, plain words only, escaped, offline."""

import os
import re
import socket
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import pytest
from comeni_report.build import build_report
from comeni_report.facts import ReportInputs

GOLDEN = Path(__file__).parent / "golden"
JARGON = re.compile(r"\b(tier|digest|contract|layer|port)s?\b|\bIR\b|\b[A-Z]{2}\d{4}\b|sha256:",
                    re.IGNORECASE)
CASE_SENSITIVE = re.compile(r"\bIR\b")


def _inputs(pipeline, **extra) -> ReportInputs:
    return ReportInputs(pipeline=pipeline, name="RNA-seq counts", comeni_version="0.0.3",
                        made_on=date(2026, 12, 18), **extra)


class _Text(HTMLParser):
    """The words a reader sees: text outside tags, scripts and styles."""

    def __init__(self):
        super().__init__()
        self.words, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        self._skip += tag in ("script", "style")

    def handle_endtag(self, tag):
        self._skip -= tag in ("script", "style")

    def handle_data(self, data):
        if not self._skip:
            self.words.append(data)


def _visible(html: str) -> str:
    parser = _Text()
    parser.feed(html)
    return " ".join(parser.words)


@pytest.mark.parametrize("fmt", ["html", "md"])
def test_the_report_matches_its_golden_file(example, example_text, fmt):
    page = build_report(_inputs(example, pipeline_text=example_text), fmt)
    golden = GOLDEN / f"example.{fmt}"
    if os.environ.get("COMENI_UPDATE_GOLDEN"):
        golden.write_text(page)
    assert page == golden.read_text()
    assert page == build_report(_inputs(example, pipeline_text=example_text), fmt)


def _without_recorded_reasons(md: str) -> str:
    """The report's own words: a choices table's "Why" column quotes the engine's recorded
    reason verbatim (it is evidence, never reworded), so it is left out of this check."""
    lines = []
    for line in md.splitlines():
        cells = line.split(" | ")
        lines.append(" | ".join(cells[:3]) if line.startswith("| ") and len(cells) == 4 else line)
    return "\n".join(lines)


def test_no_internal_term_reaches_the_reader(example):
    md = _without_recorded_reasons(build_report(_inputs(example), "md"))
    found = sorted({m.group(0) for m in JARGON.finditer(md)
                    if m.group(0).upper() != "IR" or CASE_SENSITIVE.fullmatch(m.group(0))})
    assert found == [], found


def _with_reason(pipeline, reason):
    step = pipeline.steps[0]
    changed = step.model_copy(update={"why": step.why.model_copy(update={"reason": reason})})
    return pipeline.model_copy(update={"steps": [changed, *pipeline.steps[1:]]})


def test_a_recorded_reason_is_escaped(example):
    pipeline = _with_reason(example, "<script>alert(1)</script> & | pipe")
    html = build_report(_inputs(pipeline), "html")
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt; &amp; | pipe" in html
    md = build_report(_inputs(pipeline), "md")
    assert r"&lt;script&gt;alert(1)&lt;/script&gt; & \| pipe" in md


def test_a_pipeline_without_about_still_reports(example):
    page = build_report(_inputs(example.model_copy(update={"about": None})), "html")
    assert "build it again to include them" in page


def test_the_report_is_made_offline(example, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the report opened a connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    assert build_report(_inputs(example), "html").startswith("<!doctype html>")


def test_without_a_date_the_header_leaves_it_out(example):
    page = build_report(_inputs(example).model_copy(update={"made_on": None}), "html")
    assert "2026" not in _visible(page).split("Heads-ups")[0]


def test_the_stylesheet_is_not_escaped(example):
    """The page's own CSS goes in as written: escaped, `"Segoe UI"` and `": "` stop working."""
    style = build_report(_inputs(example), "html").split("<style>", 1)[1].split("</style>", 1)[0]
    assert '"Segoe UI"' in style
    assert "&#34;" not in style
