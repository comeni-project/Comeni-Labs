"""The builder's tools as the tool tests call them: by name, with a context."""

from mendel_api.agent.builder import BUILDER
from mendel_api.agent.tools import ToolResult
from mendel_api.agent.tools import call as _call

TOOLS = {tool.name: tool for tool in BUILDER.toolset}


def call(ctx, name: str, arguments: dict) -> ToolResult:
    return _call(BUILDER.toolset, ctx, name, arguments)
