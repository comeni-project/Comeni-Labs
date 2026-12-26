"""Every picture of a pipeline has the same wires (audit 1, P8).

A step fed by whichever tool each sample went through was drawn as fed by one, because `mixed` was
read by the emitter alone. `comeni_core.artifact.wiring` reads wires; everything else asks it.
"""

from comeni_core.artifact.wiring import last_steps, wires
from comeni_report.facts import ReportInputs, facts_of
from mendel_api.services import blueprint
from mendel_authoring.drawing import drawn
from support.goals import GOALS
from support.paths import ROOT
from wiener_core.graph import graph_of

READS_WIRES = {
    "comeni-core/src/comeni_core/artifact/wiring.py",
    "comeni-core/src/comeni_core/artifact/materialise.py",  # writes them
    "comeni-core/src/comeni_core/artifact/pipeline.py",  # declares them
    "mendel-compiler/src/mendel_compiler/emit.py",  # writes them as Groovy
}


def test_no_other_code_reads_the_second_half_of_a_wire():
    packages = ROOT / "packages"
    found = {path.relative_to(packages).as_posix() for path in packages.glob("*/src/**/*.py")
             if ".mixed" in path.read_text() or "mixed=" in path.read_text()}
    assert found and found <= READS_WIRES


def test_every_picture_shows_both_aligners_feeding_the_sort():
    build, _ = blueprint.resolve(GOALS["read length varies"])
    pipeline = build.pipeline
    said = {(w.from_step, w.to_step) for w in wires(pipeline)}
    assert {("star_align", "samtools_sort"), ("hisat2_align", "samtools_sort")} <= said
    canvas = {(e.from_node, e.to_node) for e in drawn(build).edges}
    run = {(e.from_node, e.to_node) for e in graph_of(pipeline).edges}
    assert canvas == run == said
    report = facts_of(ReportInputs(pipeline=pipeline, name="", comeni_version="0"))
    assert len(report.diagram.lines) == len(wires(pipeline))
    assert "hisat2_align" not in last_steps(pipeline) and "hisat2_align" not in report.terminal
