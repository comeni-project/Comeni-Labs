"""Mendel's web app, composed (#660): `mendel-api`'s routes with the agent's, and the engine's
tools over MCP at `/api/mcp`, behind `MENDEL_MCP_TOKEN` (#463). This is the app that runs
(`uvicorn mendel_agent.main:app`) and the one the client is generated from."""

from fastapi import FastAPI
from mendel_api.main import create_app as create_mendel_app

from mendel_agent import mcp
from mendel_agent.compose import compose
from mendel_agent.hook import BuilderAgent
from mendel_agent.routes import authoring_chat, forge_chat

__all__ = ["BuilderAgent", "app", "create_app"]


def create_app() -> FastAPI:
    compose()
    served = mcp.app()
    # The MCP session manager runs for the app's lifetime: a mounted app's own lifespan never
    # runs. `mcp.app()` makes the manager, so the lifespan reads it when the app starts.
    return create_mendel_app(extra_routers=(authoring_chat.router, forge_chat.router),
                             mounts=(("/api/mcp", served),),
                             lifespans=(lambda: mcp.server.session_manager.run(),))


app = create_app()
