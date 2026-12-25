"""One dialect per model prefix owns how its models are called (audit 4, X15, X16, X19): five
places each matched prefixes their own way, two of them disagreeing about which models are
Claude, and the browser added the ChatGPT temperature itself."""

import pytest
from comeni_ai import client
from comeni_ai.access import ModelAccess
from comeni_ai.dialects import DIALECTS, GENERIC, dialect_of
from comeni_ai.formats import (
    AnthropicFormat,
    InPrompt,
    OllamaFormat,
    OpenAIFormat,
    reply_format_for,
)
from comeni_ai.tool_policy import is_local

MODELS = ["anthropic/x", "claude-x", "vertex_ai/claude-x", "openrouter/anthropic/x",
          "bedrock/anthropic.claude", "openai/x", "openai/anthropic/x", "chatgpt/x",
          "ollama_chat/x", "lm_studio/x", "vllm/x"]


@pytest.mark.parametrize("model", MODELS)
def test_exactly_one_dialect_claims_each_prefix(model):
    assert len([d for d in DIALECTS if d.claims(model)]) == 1
    assert dialect_of(model) is not GENERIC


@pytest.mark.parametrize("model", MODELS)
def test_claude_is_marked_on_both_paths(model):
    access = ModelAccess(model=model)
    system = client._messages(access, "system", "user", schema={}, in_prompt=False)[0]["content"]
    structured = isinstance(system, list)
    chat = isinstance(client._cacheable(model, [{"role": "system", "content": "s"}])[0]["content"],
                      list)
    assert structured == chat


def test_lm_studio_at_a_local_address_is_local():
    assert is_local(ModelAccess(model="openai/m", base_url="http://host.docker.internal:1234/v1"))
    assert not is_local(ModelAccess(model="openai/m"))


def test_chatgpt_is_called_at_temperature_one():
    access = ModelAccess.from_env({"COMENI_AI_MODEL": "chatgpt/x", "COMENI_AI_TEMPERATURE": "0"})
    assert access.temperature == 1.0
    assert ModelAccess(model="openai/x").temperature == 0.0


@pytest.mark.parametrize(("model", "format_type"), [
    ("ollama_chat/m", OllamaFormat), ("ollama/m", OllamaFormat), ("openai/m", OpenAIFormat),
    ("anthropic/m", AnthropicFormat), ("vllm/m", InPrompt), ("chatgpt/m", InPrompt)])
def test_formats_come_from_the_dialect(model, format_type):
    chosen = reply_format_for(model, enforcing=True)
    expected = format_type()
    assert type(chosen) is (format_type if expected.verified else InPrompt)


def test_a_tuned_copy_keeps_the_fixed_temperature():
    """A choice's own tuning is applied by copying the access (plan 2 review): a ChatGPT model
    tuned to 0 is still called at 1."""
    tuned = ModelAccess(model="chatgpt/x").model_copy(update={"temperature": 0.0})
    assert tuned.temperature == 1.0
    assert ModelAccess(model="openai/x").model_copy(update={"temperature": 0.3}).temperature == 0.3
