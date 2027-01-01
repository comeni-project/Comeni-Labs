"""The model providers a person can connect, one class each (audit 4, X15). A provider is what
is picked when connecting; a dialect (`comeni_ai.dialects`) is how its model ids are called.
Data only, so the settings catalogue, the probe and the browser all read the one list."""

from abc import ABC
from typing import ClassVar, Literal

Server = Literal["ollama", "openai_compatible", "hosted"]


class Provider(ABC):
    id: ClassVar[str]
    label: ClassVar[str]
    category: ClassVar[str]
    mark: ClassVar[str]
    """The two letters on its card, when it has no logo."""
    logo: ClassVar[str | None] = None
    """Which logo the browser draws on its card, from the one set it ships (`ProviderMark`);
    `None` for a server the lab runs itself, which keeps its letters."""
    server: ClassVar[Server]
    """What its server speaks, the preset's default for `connection.server`."""
    endpoint: ClassVar[str] = ""
    detail: ClassVar[str]
    docs: ClassVar[str]
    key_url: ClassVar[str] = ""
    listed: ClassVar[str] = "openai/"
    """The prefix a model it lists gets, so it is called through its dialect."""
    detect: ClassVar[tuple[str, ...]] = ()
    """Local addresses tried when looking for a running server of it."""
    probed: ClassVar[bool] = True
    """Its models are listed by asking its server; `False` for a subscription."""
    custom: ClassVar[bool] = False
    """The person gives its address and says what it speaks."""

    def prefix(self, server: str) -> str:
        return self.listed

    def headers(self, key: str | None) -> dict[str, str]:
        return {"Authorization": f"Bearer {key}"} if key else {}

    def host(self) -> str | None:
        """Its hosted hostname, or `None` for a server the lab runs."""
        if self.server != "hosted" or "//" not in self.endpoint:
            return None
        return self.endpoint.split("//", 1)[1].split("/", 1)[0].split(":", 1)[0]


class CustomProvider(Provider):
    id, label, category, mark, server = "custom", "Custom server", "Local server", "<>", \
        "openai_compatible"
    detail = "vLLM or another OpenAI-compatible API"
    docs = "https://docs.litellm.ai/docs/providers/openai_compatible"
    custom = True

    def prefix(self, server):
        """What the person said its server speaks: Ollama's own, or OpenAI's."""
        return "ollama_chat/" if server == "ollama" else "openai/"


class OllamaProvider(Provider):
    id, label, category, mark, server = "ollama", "Ollama", "Local server", "Ol", "ollama"
    logo = "ollama"
    endpoint = "http://ollama:11434"
    detail = "Models on your machine or network"
    docs = "https://docs.ollama.com/"
    listed = "ollama_chat/"  # not `ollama/`: issue 179
    detect = ("http://ollama:11434", "http://host.docker.internal:11434", "http://127.0.0.1:11434")


class LmStudioProvider(Provider):
    id, label, category, mark, server = "lmstudio", "LM Studio", "Local server", "LM", \
        "openai_compatible"
    logo = "lmstudio"
    endpoint = "http://host.docker.internal:1234/v1"
    detail = "Connect a running local server"
    docs = "https://lmstudio.ai/docs/developer/core/server"
    detect = ("http://host.docker.internal:1234/v1", "http://127.0.0.1:1234/v1")


class OpenAIProvider(Provider):
    id, label, category, mark, server = "openai", "OpenAI API", "API key", "O", "hosted"
    logo = "openai"
    endpoint = "https://api.openai.com/v1"
    detail = "Connect with an OpenAI API key"
    docs = "https://developers.openai.com/api/docs/quickstart"
    key_url = "https://platform.openai.com/api-keys"


class AnthropicProvider(Provider):
    id, label, category, mark, server = "anthropic", "Anthropic API", "API key", "A", "hosted"
    logo = "anthropic"
    endpoint = "https://api.anthropic.com"
    detail = "Claude models through the API"
    docs = "https://platform.claude.com/docs/en/get-api-key"
    key_url = "https://platform.claude.com/settings/keys"
    listed = "anthropic/"

    def headers(self, key):
        return {"anthropic-version": "2023-06-01", **({"x-api-key": key} if key else {})}


class GeminiProvider(Provider):
    id, label, category, mark, server = "gemini", "Google Gemini", "API key", "G", "hosted"
    logo = "gemini"
    endpoint = "https://generativelanguage.googleapis.com/v1beta/openai"
    detail = "Connect with a Google AI Studio key"
    docs = "https://ai.google.dev/gemini-api/docs/openai"
    key_url = "https://aistudio.google.com/apikey"


class OpenRouterProvider(Provider):
    id, label, category, mark, server = "openrouter", "OpenRouter", "API key", "OR", "hosted"
    logo = "openrouter"
    endpoint = "https://openrouter.ai/api/v1"
    detail = "Multiple providers through one API"
    docs = "https://openrouter.ai/docs/quickstart"
    key_url = "https://openrouter.ai/settings/keys"


class ChatGptProvider(Provider):
    id, label, category, mark, server = "chatgpt", "ChatGPT subscription", "Subscription", "C", \
        "hosted"
    logo = "openai"
    detail = "Use the installation’s ChatGPT sign-in"
    docs = "https://docs.litellm.ai/docs/providers/chatgpt"
    listed = "chatgpt/"
    probed = False

    def host(self):
        return "chatgpt.com"


PROVIDERS: tuple[Provider, ...] = (CustomProvider(), OllamaProvider(), LmStudioProvider(),
                                   OpenAIProvider(), AnthropicProvider(), GeminiProvider(),
                                   OpenRouterProvider(), ChatGptProvider())
"""Every provider, in the order the settings menu offers them."""


def provider_of(id: str) -> Provider:
    """The provider called `id`; `KeyError` for one Comeni does not offer."""
    found = next((p for p in PROVIDERS if p.id == id), None)
    if found is None:
        raise KeyError(id)
    return found
