"""A tool says what it did and is doing, and which family it is in (audit 4, X10): its words
were in two tables beside the tools, and the browser kept a third for the families."""

import pytest
from comeni_ai.agent.tools import UNKNOWN, Tool, ToolFamily, Toolset
from pydantic import BaseModel

READ = ToolFamily(name="read", one="read something", many="read {n} things")


class _In(BaseModel):
    pass


def _tool(**words) -> Tool:
    return Tool("look", "Look.", _In, lambda ctx, given: given,
                **{"done": "Looked", "doing": "Looking", "family": READ, **words})


def test_a_toolset_refuses_a_tool_without_words():
    with pytest.raises(ValueError, match="look"):
        Toolset([_tool(done="")])


def test_a_tool_says_its_family_and_whether_it_writes():
    assert Toolset([_tool()]).facts("look") == (READ, False)


def test_an_unknown_name_has_the_unknown_family():
    assert Toolset([_tool()]).facts("gone") == (UNKNOWN, False)
