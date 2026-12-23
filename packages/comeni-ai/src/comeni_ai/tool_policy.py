"""Optional provider enforcement; the caller's tool protocol must work without it."""

from urllib.parse import urlsplit

from comeni_ai.access import ModelAccess
from comeni_ai.dialects import dialect_of

HOSTED = {
    "api.openai.com",
    "api.anthropic.com",
    "generativelanguage.googleapis.com",
    "openrouter.ai",
    "chatgpt.com",
}


def is_local(access: ModelAccess) -> bool:
    """A model on this machine or the lab's own server: its dialect says so, or its endpoint is
    not a hosted provider's (an LM Studio model, `openai/…` at a local address)."""
    return dialect_of(access.model).local or (
        bool(access.base_url) and urlsplit(access.base_url).hostname not in HOSTED)


def complete(
    access: ModelAccess, parameters: dict, *, required: bool, unsupported: set[tuple[str, str]]
) -> tuple[object, str | None]:
    """Retry only a specific unsupported-tool-choice refusal, never a general provider error.

    Local/custom servers default to auto even when their protocol claims OpenAI compatibility.
    Negative capability knowledge belongs to the transport instance and exact model/endpoint.
    """
    import litellm

    endpoint = (access.model, access.base_url or "")
    local = is_local(access)
    enforce = False
    if required and parameters.get("tools") and not local and endpoint not in unsupported:
        try:
            supported = litellm.get_supported_openai_params(model=access.model) or []
        except (litellm.BadRequestError, ValueError):
            supported = []
        enforce = "tool_choice" in supported
    if not enforce:
        return litellm.completion(**parameters), None
    try:
        return litellm.completion(**parameters, tool_choice="required"), "required"
    except litellm.UnsupportedParamsError as error:
        if "tool_choice" not in str(error):
            raise
        unsupported.add(endpoint)
        return litellm.completion(**parameters), None
