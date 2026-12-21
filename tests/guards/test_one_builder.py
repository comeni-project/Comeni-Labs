"""A draft's pipeline is built one way: by the engine, from its decisions (audit 1, task 13).

The app saved its drawing of a pipeline and built it again from the drawing, which lost what a
drawing cannot hold. A draft can no longer be made or changed from a drawing, and the code that
turned one into a pipeline is a test fixture now (`support/drawn.py`), for tests that draw a small
pipeline by hand to test emission. No package may use it.
"""

from support.paths import ROOT


def test_no_package_makes_a_pipeline_from_a_drawing():
    sources = list((ROOT / "packages").glob("*/src/**/*.py"))
    assert len(sources) > 200
    strays = sorted(path.relative_to(ROOT / "packages").as_posix() for path in sources
                    if any(word in path.read_text() for word in
                           ("support.drawn", "materialise import ir_of", "from_drawing(",
                            "DraftProvenance")))
    assert strays == []


def test_a_drafts_build_is_only_ever_the_stored_one():
    source = (ROOT / "packages/mendel-api/src/mendel_api/services/drafts.py").read_text()
    body = source[source.index("def _build_of("):source.index("def keep(")]
    assert "graph" not in body.split('"""')[2], "a draft's build is made from its drawing again"
