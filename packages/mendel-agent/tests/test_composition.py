"""`mendel-agent` composes Mendel's app and workers (#660): what it must bring with it."""

import asyncio
from importlib.resources import files

import pytest
from mendel_api import agent_hook


@pytest.mark.parametrize("name", ["prompt.md", "forge_prompt.md", "compaction.md"])
def test_prompt_files_ship_with_the_package(name):
    """They are read by path at run time; a wheel without them starts and fails on a turn."""
    assert files("mendel_agent").joinpath(name).is_file()


def test_worker_startup_requires_the_agent(monkeypatch):
    """The worker wraps a rebuild in a broad `except`: uncomposed, it must not start at all."""
    from mendel_api import worker

    monkeypatch.setattr(agent_hook, "_registered", None)
    with pytest.raises(agent_hook.AgentNotComposed):
        asyncio.run(worker.startup({}))


def test_the_composed_app_and_workers_register_the_agent(monkeypatch):
    monkeypatch.setattr(agent_hook, "_registered", None)
    from mendel_agent import main

    main.create_app()
    assert isinstance(agent_hook.agent(), main.BuilderAgent)
