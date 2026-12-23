"""How each family of model ids is called (audit 4, X15, X16, X19): one class per prefix
family, in `DIALECTS`. Whether it is local, whether its prompt is marked for the cache, which
reply format it enforces, which parameters it fixes and how it is told a conversation continues
are its answers; nothing else matches a model's prefix."""

from collections.abc import Mapping
from typing import ClassVar

from comeni_ai.formats import AnthropicFormat, InPrompt, OllamaFormat, OpenAIFormat, ReplyFormat


class Dialect:
    prefixes: ClassVar[tuple[str, ...]] = ()
    local: ClassVar[bool] = False
    """It runs on this machine or the lab's own server, never a hosted provider."""
    marks_cache: ClassVar[bool] = False
    """Its prompt caches only what a request marks (Claude), so the repeated prompt is marked."""
    keeps_all_choices: ClassVar[bool] = False
    """Its reply's choices are parts of one generation, not alternatives (ChatGPT's bridge)."""
    reply_format: ClassVar[type[ReplyFormat]] = InPrompt
    """The reply format its transport enforces, when it can enforce one."""
    fixed: ClassVar[Mapping[str, object]] = {}
    """Call settings its models accept only one value of, whatever was configured."""

    def claims(self, model: str) -> bool:
        return model.startswith(self.prefixes) if self.prefixes else False

    def cache_key_params(self, cache_key: str) -> dict:
        """How it is told which conversation a call continues (#555); nothing by default, as a
        provider may refuse a parameter it does not map."""
        return {}


class AnthropicDialect(Dialect):
    prefixes = ("anthropic/",)
    marks_cache = True
    reply_format = AnthropicFormat


class ClaudeElsewhereDialect(Dialect):
    """Claude reached through another provider's ids: marked for the cache, as Claude caches only
    what is marked, with no enforced format of its own."""

    prefixes = ("claude", "bedrock/anthropic", "vertex_ai/claude", "openrouter/anthropic/")
    marks_cache = True


class OpenAIDialect(Dialect):
    prefixes = ("openai/",)
    reply_format = OpenAIFormat

    def cache_key_params(self, cache_key):
        return {"prompt_cache_key": cache_key}


class ChatGptDialect(Dialect):
    """A ChatGPT subscription through LiteLLM's bridge (#457). Its reasoning models refuse a
    temperature other than 1, so 1 is fixed here rather than added by the settings page."""

    prefixes = ("chatgpt/",)
    keeps_all_choices = True
    fixed = {"temperature": 1.0}

    def cache_key_params(self, cache_key):
        # The subscription route keys its cache by session (#555).
        return {"litellm_session_id": cache_key}


class OllamaDialect(Dialect):
    prefixes = ("ollama_chat/", "ollama/")
    local = True
    reply_format = OllamaFormat


class LocalOpenAIDialect(Dialect):
    """An OpenAI-compatible server the lab runs: vLLM, LM Studio."""

    prefixes = ("vllm/", "hosted_vllm/", "lm_studio/")
    local = True


GENERIC = Dialect()
"""Any other model: hosted, unmarked, its reply format in the prompt."""

DIALECTS: tuple[Dialect, ...] = (AnthropicDialect(), ClaudeElsewhereDialect(), OpenAIDialect(),
                                 ChatGptDialect(), OllamaDialect(), LocalOpenAIDialect())


def dialect_of(model: str) -> Dialect:
    return next((d for d in DIALECTS if d.claims(model)), GENERIC)
