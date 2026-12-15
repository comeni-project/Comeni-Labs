# mendel-agent

Mendel's agents. The engine's operations as tools (read, change, build, ask, data, console), the
builder agent and the forge's agent that use them, their conversations, and the same tools
served to other agents over MCP.

**In, not out.** `comeni-ai` carries Comeni's calls out to a model; this package holds what the
model may do back in the engine. Every tool call is validated by the engine, and every choice
the agent makes is recorded as the AI's, with its reason, for a person to review.

`mendel-agent` depends on `mendel-api` and composes Mendel's app (`mendel_agent.main:app`) and
workers (`mendel_agent.worker.WorkerSettings`, `mendel_agent.ai_worker.AIWorkerSettings`).
`mendel-api` never imports it: it reaches the agent through `mendel_api.agent_hook`.
