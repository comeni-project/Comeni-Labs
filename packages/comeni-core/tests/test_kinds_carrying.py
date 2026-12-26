"""Which tool views can carry a mark, found by the mark (audit 4, X10): the builder found its
sample views this way, and the forge compared `kind == "sample"` by hand."""

from comeni_core.egress.agent import AgentView
from comeni_core.egress.forge import ForgeSampleView
from comeni_core.spell.marks import Mark, kinds_carrying


def test_both_agents_find_their_sample_views():
    assert kinds_carrying(Mark.SAMPLE, AgentView) == {"data", "facts", "samples"}
    assert "sample" in kinds_carrying(Mark.SAMPLE, ForgeSampleView)
