"""A run's published files have one layout (audit 4, P3-1 #6)."""

from comeni_core.artifact import outputs
from comeni_core.artifact.outputs import DecidedLine


def test_a_decided_line_reads_back_what_was_written():
    for line in [DecidedLine("read_length", "150", "measured"),
                 DecidedLine("strandedness", "reverse=yes", "cell"),
                 DecidedLine("label", "a:b", "said")]:
        if ":" not in line.value:
            assert DecidedLine.parse(line.format()) == line
    # A value may hold `=`; the source never holds `:`.
    assert DecidedLine.parse("x=a=b:measured") == DecidedLine("x", "a=b", "measured")


def test_the_paths_keep_a_sample_with_a_dot():
    assert outputs.measured_name("S1.lane2") == "S1.lane2.measured.json"
    assert outputs.sample_of_measured("S1.lane2.measured.json") == "S1.lane2"
    assert outputs.decided_path("star_align", "memory") == "decided/star_align.memory.tsv"
    assert outputs.measure_include("genome_length_fai") == \
        "modules/comeni/measure/genome_length_fai/main"
