"""`mendel-api` reaches the agent only through `agent_hook` (#660): a slot the agent fills when
the app and workers are composed. **Nothing composed is a crash, never a skipped call**: two
callers wrap the rebuild in a broad `except`, which would hide a missing agent."""

import pytest
from fastapi.testclient import TestClient
from mendel_api import agent_hook
from mendel_api.main import create_app


@pytest.fixture
def uncomposed(monkeypatch):
    monkeypatch.setattr(agent_hook, "_registered", None)


def test_agent_raises_when_nothing_is_composed(uncomposed):
    with pytest.raises(agent_hook.AgentNotComposed):
        agent_hook.agent()


def test_uncomposed_app_refuses_to_start(uncomposed):
    with pytest.raises(agent_hook.AgentNotComposed), TestClient(create_app()):
        pass


def test_a_registered_agent_is_the_one_answered(monkeypatch, uncomposed):
    found = object()
    agent_hook.register(found)
    assert agent_hook.agent() is found
    agent_hook.require()
