"""A flow drawn as a LikeC4 model and view: nested, tagged, quoted, the same every time."""

from enum import StrEnum

from comeni_flow.likec4 import quote, to_likec4
from comeni_flow.protocol import Actor, Border, Edge, Node, Protocol, Stage


class Toy(StrEnum):
    ASKING = "asking"
    DONE = "done"


class Go(StrEnum):
    FINISH = "finish"


def _flow() -> Protocol:
    """Ask, then end; a planned tier-4 check whose label has a quote, and a planned way back."""
    return Protocol(
        title="Toy", slug="toy-flow", phases=Toy, events=Go, commands=frozenset({"finish"}),
        refusal_code="MD0005",
        stages=(Stage(id="s", title="S"),),
        nodes=(
            Node(id="ask", stage="s", actor=Actor.YOU, label="Ask", phase=Toy.ASKING,
                 built=True, waits=True),
            Node(id="end", stage="s", actor=Actor.ENGINE, label="End", phase=Toy.DONE,
                 built=True),
            Node(id="check", stage="s", actor=Actor.AI, label="The registry's check",
                 border=Border.TIER4),
        ),
        edges=(
            Edge(source="ask", target="end", event=Go.FINISH, built=True, on="finish"),
            Edge(source="end", target="check", label="look again"),
            Edge(source="check", target="ask", label="back to you"),
        ),
    )


OUT = to_likec4(_flow(), parent="comeni.shared.comeni_flow")


def test_to_likec4_nests_every_node_under_its_stage():
    assert "extend comeni.shared.comeni_flow {" in OUT
    assert "toy_flow = flow 'Toy'" in OUT
    assert "s = stage 'S'" in OUT
    assert "ask = you 'Ask'" in OUT
    assert "end = engine 'End'" in OUT


def test_to_likec4_tags_tier_and_planned():
    line = next(x for x in OUT.splitlines() if "check = ai" in x)
    assert "#tier4" in line and "#planned" in line
    built = next(x for x in OUT.splitlines() if "ask = you" in x)
    assert "#planned" not in built


def test_an_edge_back_to_an_earlier_node_is_a_back_edge():
    assert "comeni.shared.comeni_flow.toy_flow.s.check -[back]-> comeni.shared.comeni_flow.toy_flow.s.ask 'back to you'" in OUT
    assert "toy_flow.s.ask -[next]-> comeni.shared.comeni_flow.toy_flow.s.end" in OUT


def test_an_unbuilt_edge_is_planned():
    line = next(x for x in OUT.splitlines() if "'look again'" in x)
    assert "#planned" in line


def test_to_likec4_escapes_quotes():
    assert "'The registry\\'s check'" in OUT
    assert quote("it's") == "'it\\'s'"


def test_the_flow_has_one_view_of_itself():
    assert "view toy_flow of comeni.shared.comeni_flow.toy_flow {" in OUT
    assert "include comeni.shared.comeni_flow.toy_flow.**" in OUT


def test_to_likec4_is_deterministic():
    assert to_likec4(_flow(), "p") == to_likec4(_flow(), "p")
