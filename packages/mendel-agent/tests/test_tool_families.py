"""Every tool says what it did and is doing, and which family it is in (audit 4, X10): the
chat's summary counted a read as a change for every tool its own table did not list."""

from mendel_agent import families
from mendel_agent.builder import BUILDER
from mendel_agent.forge import FORGE
from mendel_agent.routes.authoring_chat import ToolCallEvent

NEW = {"read_data", "add_reference", "set_reading_rule", "apply_fix", "suggest_command"}
"""The builder's tools that had no words before (audit 4)."""


def test_every_builder_and_forge_tool_has_words_and_a_family():
    tools = [*BUILDER.toolset, *FORGE.toolset]
    assert len(tools) > 30
    for tool in tools:
        assert tool.done and tool.doing, tool.name
        assert tool.writes or tool.family is not families.CHANGE, tool.name
    named = {t.name for t in BUILDER.toolset}
    assert named >= NEW


def test_a_stored_conversation_without_families_loads():
    """A tool call as the record kept it before tools had families."""
    stored = {"seq": 4, "kind": "tool_call", "turn": 1, "call_id": "c1", "name": "read_step",
              "arguments": {"node": "align"}, "note": {"label": "Read the step align"}}
    event = ToolCallEvent.model_validate(BUILDER.toolset.shown(stored))
    assert event.family == families.STEP and event.writes is False


def test_the_browser_tests_read_what_the_tools_say():
    """The browser's tests read each tool's family from this recording (`chat/testEvents.ts`);
    it is the toolsets' own answer, so a family changed here cannot leave them testing an old
    one."""
    import json

    from support.paths import ROOT

    recorded = json.loads((ROOT / "frontend/src/testing/tool-families.json").read_text())
    tools = [*BUILDER.toolset, *FORGE.toolset]
    assert recorded == {t.name: {"family": t.family.model_dump(), "writes": t.writes}
                        for t in sorted(tools, key=lambda t: t.name)}
