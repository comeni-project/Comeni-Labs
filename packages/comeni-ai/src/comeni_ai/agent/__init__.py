"""The agent core: a conversation with tools, recorded as events, any agent description runs on.

`transport` sends a conversation and its tools to a model and returns what it answered, streaming
text as it arrives. `events` is the closed record of a conversation; `tools` describes a tool and
what its result does to a turn; `history` turns the record into what the model is sent; `loop` is
Comeni's own backend. Nothing here touches a database: a caller supplies a `Sink`.
"""

from comeni_ai.agent.transport import (
    AgentReply,
    AgentTransport,
    ScriptedAgentTransport,
    ToolCall,
    ToolSpec,
)

__all__ = ["AgentReply", "AgentTransport", "ScriptedAgentTransport", "ToolCall", "ToolSpec"]
