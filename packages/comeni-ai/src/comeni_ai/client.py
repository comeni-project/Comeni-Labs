"""Validated generation and the provider transport beneath it.

Every entry point validates returned JSON against a caller-supplied Pydantic model. Invalid or
empty replies return ``None`` with a coded explanation in ``Client.last_refusal``; replies are
never repaired into partial values. Provider-enforced response formats may move a schema out of
the prompt, but local validation still runs for every response.

The transport protocols form the network seam used by real providers, fakes, and recorded
fixtures.
"""

import json
import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Literal, Protocol, TypeVar, runtime_checkable

from comeni_core.diagnostics import coded
from pydantic import BaseModel, ConfigDict, ValidationError

from comeni_ai.access import ModelAccess, NoModelError

if TYPE_CHECKING:
    from comeni_ai.agent import AgentReply
from comeni_ai.formats import InPrompt, ReplyFormat, reply_format_for, with_choices

T = TypeVar("T", bound=BaseModel)

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


__all__ = [
    "Client",
    "LiteLLMTransport",
    "Metered",
    "ModelUnavailableError",
    "NoModelError",
    "Transport",
    "Usage",
]


class ModelUnavailableError(ValueError):
    """The provider rejected credentials or the request, or could not be reached.

    `transient` says whether trying the same call again could help (#557): set by `converse`
    for a server error, an overloaded provider or a plain rate limit."""

    transient: bool = False


_PASSING = ("overloaded", "internal server error", "service unavailable", "bad gateway",
            "gateway timeout", "temporarily unavailable", " 500", " 502", " 503", " 504", " 529")


def transient(failure: Exception) -> bool:
    """Whether a provider failure may pass if the same call is sent again (#557). A reached
    usage limit does not pass for hours, and refused credentials never do."""
    said = f" {failure}".lower()
    if "usage_limit" in said or "usage limit" in said or "resets_at" in said:
        return False
    import litellm

    if isinstance(failure, (litellm.InternalServerError, litellm.ServiceUnavailableError,
                            litellm.APIConnectionError, litellm.BadGatewayError)):
        return True
    return any(word in said for word in _PASSING)


@runtime_checkable
class Transport(Protocol):
    """Minimal prompt-delivery interface implemented by real and test transports."""

    def send(
        self,
        access: ModelAccess,
        prompt: "str | list[dict]",
        response_format: dict | None = None,
    ) -> str:
        """Send a prompt, optionally with a provider response format."""
        ...


class Usage(BaseModel):
    """Provider-reported metadata for one completed call.

    Optional counters remain ``None`` when the provider omits them. ``model`` records the model
    that answered, which may be a resolved snapshot rather than the requested alias.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    model: str
    duration_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_tokens: int | None = None
    """Input tokens served from provider cache, or ``None`` when unreported."""
    finish_reason: str | None = None


@runtime_checkable
class Metered(Protocol):
    """Optional transport interface that returns provider usage with the response."""

    def deliver(
        self,
        access: ModelAccess,
        prompt: "str | list[dict]",
        response_format: dict | None = None,
    ) -> tuple[str, Usage]: ...


class Client:
    def __init__(self, access: ModelAccess, transport: "Transport | None" = None) -> None:
        self.access = access
        self._transport = transport if transport is not None else LiteLLMTransport()
        self.last_refusal: str | None = None
        """Coded reason the most recent call returned ``None``; cleared on success."""
        self.last_usage: Usage | None = None
        """Usage for the most recent call, cleared before each exchange."""
        self.last_response: str | None = None
        """Raw reply from the most recent call, retained even when validation rejects it."""
        self.last_format: str | None = None
        """Reply-format name used by the most recent call."""
        self.last_prompt: str | None = None
        """The exact text sent, for the caller that has to store a digest of it.

        `_prompt` composes the schema and the evidence around the instruction, so the
        instruction a caller passed in is *not* what crossed the wire — and a stored digest of
        the wrong string cannot be compared against a re-render later.
        """

    def generate(
        self,
        instruction: str,
        shape: type[T],
        evidence: list[str],
        choices: dict[str, list] | None = None,
    ) -> T | None:
        """Compose a prompt, send it, and validate the response as ``shape``."""
        chosen, schema = self._format(shape, choices)
        prompt = _prompt(instruction, schema, evidence, in_prompt=chosen.in_prompt)
        return self._send(prompt, prompt, shape, chosen, schema)

    def respond(
        self, prompt: str, shape: type[T], choices: dict[str, list] | None = None
    ) -> T | None:
        """Send an already composed prompt and validate the response as ``shape``.

        The prompt text is preserved. A provider response format may be attached separately.
        Call metadata is updated in the same way as :meth:`generate`.
        """
        chosen, schema = self._format(shape, choices)
        return self._send(prompt, prompt, shape, chosen, schema)

    def chat(
        self, system: str, user: str, shape: type[T], choices: dict[str, list] | None = None
    ) -> T | None:
        """Send a cacheable system prefix and a per-call user message.

        ``last_prompt`` stores both parts as one string so callers can digest the complete
        request. The user message ends with the JSON-only instruction.
        """
        chosen, schema = self._format(shape, choices)
        messages = _messages(self.access, system, user, schema, in_prompt=chosen.in_prompt)
        sent = "\n\n".join(_text_of(m["content"]) for m in messages)
        return self._send(messages, sent, shape, chosen, schema)

    def _format(
        self, shape: type[BaseModel], choices: dict[str, list] | None
    ) -> tuple[ReplyFormat, dict]:
        """Select the reply format and apply any server-enforced allowed values.

        Transports without format support retain the schema in the prompt. A format that cannot
        represent the schema also falls back to :class:`InPrompt`.
        """
        written = shape.model_json_schema()
        enforcing = getattr(self._transport, "enforces_formats", False)
        chosen = reply_format_for(self.access.model, enforcing=enforcing)
        # Apply allowed lists only to enforced schemas; in-prompt requests already state choices.
        schema = with_choices(written, choices) if choices and not chosen.in_prompt else written
        if not chosen.in_prompt and not chosen.extra(schema, shape.__name__):
            chosen, schema = InPrompt(), written
        self.last_format = chosen.name
        return chosen, schema

    def _send(
        self,
        payload: "str | list[dict]",
        sent: str,
        shape: type[T],
        chosen: ReplyFormat,
        schema: dict,
    ) -> T | None:
        extra = chosen.extra(schema, shape.__name__)
        if extra:
            # Include an enforced schema in the auditable prompt representation.
            sent += f"\n\n[reply format: {chosen.name}]\n" + json.dumps(
                schema, indent=2, sort_keys=True
            )
        return self._exchange(payload, sent, shape, extra.get("response_format"))

    def _exchange(
        self,
        payload: "str | list[dict]",
        sent: str,
        shape: type[T],
        response_format: dict | None = None,
    ) -> T | None:
        self._begin_exchange(sent)

        try:
            given = {"response_format": response_format} if response_format else {}
            if isinstance(self._transport, Metered):
                body, self.last_usage = self._transport.deliver(self.access, payload, **given)
            else:
                body = self._transport.send(self.access, payload, **given)
        except TimeoutError as failure:
            self.last_refusal = str(failure)
            return None
        self.last_response = body
        payload_json = _json_in(body)
        if payload_json is None:
            self.last_refusal = coded("MA0004", "the answer was empty")
            return None
        try:
            return shape.model_validate_json(payload_json)
        except ValidationError as failure:
            self.last_refusal = _why_refused(shape, failure)
            return None

    def _begin_exchange(self, sent: str) -> None:
        """Clear per-call results and retain the request about to be sent."""
        self.last_refusal = None
        self.last_usage = None
        self.last_response = None
        self.last_prompt = sent


CACHE_BREAK = "<!-- cache -->"
"""Separator between cacheable prompt blocks; the marker itself is not sent."""

_SCHEMA_INTRO = (
    "Answer with JSON only, matching this schema exactly. Output nothing else — no "
    "explanation, no commentary, no markdown outside the JSON:"
)
_CLOSING = "Answer with JSON only, matching the schema above."
_CLOSING_ENFORCED = "Answer with JSON only."


def _messages(
    access: ModelAccess, system: str, user: str, schema: dict, *, in_prompt: bool = True
) -> list[dict]:
    """Build system/user messages, including schema and supported cache markers.

    Server-enforced formats omit the schema from the prompt. Anthropic models receive explicit
    cache-control blocks; other providers receive plain text.
    """
    parts = [part.strip("\n") for part in system.split(CACHE_BREAK)]
    if in_prompt:
        written = json.dumps(schema, indent=2, sort_keys=True)
        parts[-1] = f"{parts[-1]}\n\n{_SCHEMA_INTRO}\n{written}"
    if access.model.startswith("anthropic/"):
        content: str | list[dict] = [
            {"type": "text", "text": part, "cache_control": {"type": "ephemeral"}}
            for part in parts
        ]
    else:
        content = "\n".join(parts)
    return [
        {"role": "system", "content": content},
        {
            "role": "user",
            "content": f"{user.rstrip()}\n\n{_CLOSING if in_prompt else _CLOSING_ENFORCED}",
        },
    ]


def _text_of(content: "str | list[dict]") -> str:
    return content if isinstance(content, str) else "\n".join(b["text"] for b in content)


def _prompt(instruction: str, schema: dict, evidence: list[str], *, in_prompt: bool = True) -> str:
    """Compose evidence, the instruction, and an optional JSON schema.

    Evidence comes first and the actionable instruction comes last. When the provider does not
    enforce a response format, the prompt includes the complete schema and its declared limits.
    """
    parts = []
    if evidence:
        parts += ["Evidence:", *(f"- {line}" for line in evidence), ""]
    if not in_prompt:
        # The server carries the schema; retain the JSON-only closing instruction.
        return "\n".join([*parts, instruction, "", _CLOSING_ENFORCED])
    parts += [instruction, "", _SCHEMA_INTRO, json.dumps(schema, indent=2, sort_keys=True)]
    return "\n".join(parts)


def _json_in(body: str) -> str | None:
    """The body, or the JSON inside a fenced block. Models fence constantly, and refusing a
    right answer for its wrapper is refusing a right answer."""
    fenced = _FENCE.search(body)
    candidate = (fenced.group(1) if fenced else body).strip()
    return candidate or None


def _why_refused(shape: type[BaseModel], failure: ValidationError) -> str:
    """Return a coded refusal naming safe field locations from a validation failure."""
    too_long = [e for e in failure.errors() if e["type"] == "string_too_long"]
    if too_long:
        fields = ", ".join(".".join(str(part) for part in e["loc"]) for e in too_long)
        return coded("MA0006", f"{fields} was longer than the field allows")
    # Report field locations without echoing the model-provided values.
    where = sorted({".".join(str(part) for part in e["loc"]) or "(root)" for e in failure.errors()})
    return coded("MA0004", f"the answer did not match {shape.__name__}: {', '.join(where)}")


class LiteLLMTransport:
    """Live LiteLLM transport, imported lazily when a request is delivered."""

    enforces_formats = True
    """Indicates support for provider response formats."""

    def __init__(self) -> None:
        self._auto_tool_endpoints: set[tuple[str, str]] = set()

    def send(
        self,
        access: ModelAccess,
        prompt: "str | list[dict]",
        response_format: dict | None = None,
    ) -> str:
        return self.deliver(access, prompt, response_format)[0]

    def deliver(
        self,
        access: ModelAccess,
        prompt: "str | list[dict]",
        response_format: dict | None = None,
    ) -> tuple[str, Usage]:
        import time

        import litellm

        started = time.monotonic()
        try:
            response = litellm.completion(
                model=access.model,
                messages=(
                    prompt if isinstance(prompt, list) else [{"role": "user", "content": prompt}]
                ),
                api_key=access.api_key,
                base_url=access.base_url,
                timeout=access.timeout_seconds,
                temperature=access.temperature,
                **({"reasoning_effort": access.reasoning_effort}
                   if access.reasoning_effort else {}),
                **({"response_format": response_format} if response_format else {}),
            )
        except litellm.AuthenticationError as failure:
            raise ModelUnavailableError(
                coded("MA0002", "the provider refused the credentials")
            ) from failure
        except litellm.Timeout as failure:
            raise TimeoutError(
                coded("MA0003", f"no answer within {access.timeout_seconds}s")
            ) from failure
        except litellm.RateLimitError as failure:
            raise ModelUnavailableError(coded("MA0010", _limited(failure))) from failure
        except Exception as failure:
            # Keep third-party failures behind the package's transport error contract.
            raise ModelUnavailableError(
                coded("MA0007", f"{access.model}: {failure}")
            ) from failure
        return response.choices[0].message.content or "", _usage(access, response, started)

    def converse(self, access: ModelAccess, messages: list[dict], tools: list, *,
                 tool_choice: "Literal['required'] | None" = None,
                 cache_key: str | None = None,
                 on_delta: "Callable[[str], None] | None" = None) -> "AgentReply":
        """A conversation with tools, through the provider's own tool calls (checked on the
        subscription route: `docs/notes/agent-tool-calling-check.md`). Failures map to the
        same coded errors as :meth:`deliver`.

        With `on_delta`, the reply streams: each piece of text goes to `on_delta` as it arrives,
        and the pieces are rebuilt into one response for `reply_of`. A stream that fails before
        its first piece is sent again without streaming, whole. Whatever `on_delta` raises (a
        stop) is raised as it is, never mapped to a provider error."""
        import time

        import litellm


        started = time.monotonic()
        try:
            parameters = dict(
                model=access.model,
                messages=_cacheable(access.model, messages),
                tools=[tool.as_provider() for tool in tools] or None,
                api_key=access.api_key,
                base_url=access.base_url,
                timeout=access.timeout_seconds,
                temperature=access.temperature,
                **({"reasoning_effort": access.reasoning_effort}
                   if access.reasoning_effort else {}),
                **_continuing(access.model, cache_key),
            )
            response, effective_choice = _answer(
                access, parameters, on_delta, required=tool_choice == "required",
                unsupported=self._auto_tool_endpoints)
        except _Interrupted as stop:
            raise stop.original from None
        except litellm.AuthenticationError as failure:
            raise ModelUnavailableError(
                coded("MA0002", "the provider refused the credentials")
            ) from failure
        except litellm.Timeout as failure:
            raise TimeoutError(
                coded("MA0003", f"no answer within {access.timeout_seconds}s")
            ) from failure
        except litellm.RateLimitError as failure:
            refused = ModelUnavailableError(coded("MA0010", _limited(failure)))
            # A rate limit passes; a usage limit, which names when it resets, does not.
            said = str(failure).lower()
            refused.transient = "usage_limit" not in said and "resets_at" not in said
            raise refused from failure
        except Exception as failure:
            refused = ModelUnavailableError(coded("MA0007", f"{access.model}: {failure}"))
            refused.transient = transient(failure)
            raise refused from failure
        return reply_of(access, response, started).model_copy(
            update={"tool_choice": effective_choice})


class _Interrupted(Exception):
    """`on_delta` raised: the stream stops and `original` is raised as it is."""

    def __init__(self, original: BaseException) -> None:
        super().__init__(str(original))
        self.original = original


def _reply_text(response: object) -> str:
    choices = getattr(response, "choices", None) or (
        response.get("choices") if isinstance(response, dict) else None) or []
    if not choices:
        return ""
    message = choices[0].get("message") if isinstance(choices[0], dict) else choices[0].message
    content = (message.get("content") if isinstance(message, dict)
               else getattr(message, "content", ""))
    return content or ""


def _send(on_delta, text: str) -> None:
    try:
        on_delta(text)
    except BaseException as original:  # noqa: BLE001 — the caller's, raised as it is
        raise _Interrupted(original) from original


def _answer(access, parameters: dict, on_delta, *, required: bool,
            unsupported: set) -> tuple[object, str | None]:
    """One call: streamed when `on_delta` is given, each text piece to it as it arrives and the
    pieces rebuilt into one response; whole otherwise. A stream that fails before its first
    piece is asked again whole, and that text goes to `on_delta` once. Whatever `on_delta`
    raises leaves as `_Interrupted`, never as a provider error."""
    import litellm

    from comeni_ai.tool_policy import complete

    if on_delta is None:
        return complete(access, parameters, required=required, unsupported=unsupported)
    chunks: list = []
    try:
        stream, choice = complete(access, {**parameters, "stream": True,
                                           "stream_options": {"include_usage": True}},
                                  required=required, unsupported=unsupported)
        for chunk in stream:
            chunks.append(chunk)
            for part in getattr(chunk, "choices", None) or []:
                text = getattr(getattr(part, "delta", None), "content", None)
                if text:
                    _send(on_delta, text)
    except _Interrupted:
        raise
    except Exception:
        if chunks:
            raise
        response, choice = complete(access, parameters, required=required,
                                    unsupported=unsupported)
        text = _reply_text(response)
        if text:
            _send(on_delta, text)
        return response, choice
    return litellm.stream_chunk_builder(chunks, messages=parameters.get("messages")), choice


def _continuing(model: str, cache_key: str | None) -> dict:
    """How to tell an OpenAI-shaped provider which conversation a call continues (#555).

    The ChatGPT subscription route keys its cache by session, and LiteLLM fell back to the
    per-call `litellm_call_id`, so every round looked new; `litellm_session_id` is the session.
    OpenAI's own API takes `prompt_cache_key`. Another provider is sent neither, as LiteLLM
    may refuse a parameter it does not map; Claude is marked by `_cacheable` instead."""
    if not cache_key:
        return {}
    if model.startswith("chatgpt/"):
        return {"litellm_session_id": cache_key}
    if model.startswith("openai/"):
        return {"prompt_cache_key": cache_key}
    return {}

def _limited(failure: Exception) -> str:
    """The usage limit, and when the provider says it resets (walk 2026-11-16)."""
    import datetime
    import re

    found = re.search(r'"resets_at"\s*:\s*(\d+)', str(failure))
    if not found:
        return "the model's usage limit is reached"
    at = datetime.datetime.fromtimestamp(int(found.group(1)), datetime.UTC)
    return f"the model's usage limit is reached; it resets at {at:%H:%M} UTC"


_CLAUDE = ("anthropic/", "claude", "bedrock/anthropic", "vertex_ai/claude", "openrouter/anthropic/")
_MARK = {"type": "ephemeral"}


def _cacheable(model: str, messages: list[dict]) -> list[dict]:
    """**The repeated prompt, marked for the provider's cache where it needs marking** (walk
    2026-11-15): every round of an agent's turn resends the system prompt and the tools. Claude
    caches only what a request marks, and the tools ahead of a marked system prompt are cached
    with it; OpenAI-shaped providers cache on their own. The caller's list is not changed.

    **And where this round ends** (#554): the last user or tool message is marked too, so the
    next round, which only adds to the end, reads everything before it from the cache rather
    than paying for the history and the turn's tool results again. Two marks of the four Claude
    allows. An assistant's tool call is never marked; it has no text to carry the mark."""
    if not model.startswith(_CLAUDE) or not messages:
        return messages
    marked = list(messages)
    if marked[0].get("role") == "system" and isinstance(marked[0].get("content"), str):
        marked[0] = {**marked[0], "content": [{"type": "text", "text": marked[0]["content"],
                                               "cache_control": _MARK}]}
    last = marked[-1]
    if len(marked) > 1 and last.get("role") in {"user", "tool"} \
            and isinstance(last.get("content"), str):
        marked[-1] = {**last, "content": [{"type": "text", "text": last["content"],
                                           "cache_control": _MARK}]}
    return marked


def _elapsed(started: float) -> int:
    import time

    return int((time.monotonic() - started) * 1000)


def _usage(access: ModelAccess, response: object, started: float) -> Usage:
    """Normalize optional provider metadata without failing a successful response."""
    import time

    elapsed = int((time.monotonic() - started) * 1000)
    usage = getattr(response, "usage", None)
    details = getattr(usage, "prompt_tokens_details", None)
    choices = getattr(response, "choices", None) or []
    return Usage(
        model=getattr(response, "model", None) or access.model,
        duration_ms=elapsed,
        input_tokens=getattr(usage, "prompt_tokens", None),
        output_tokens=getattr(usage, "completion_tokens", None),
        cached_tokens=getattr(details, "cached_tokens", None),
        finish_reason=getattr(choices[0], "finish_reason", None) if choices else None,
    )


def reply_of(access: ModelAccess, response: object, started: float) -> "AgentReply":
    """The model's text and tool calls, from a LiteLLM response or its plain-dict form.
    Arguments that are not a JSON object become `{}`, and the reply says so (MA0004)."""
    import json

    from comeni_ai.agent import AgentReply, ToolCall

    def field(thing: object, name: str) -> object:
        return thing.get(name) if isinstance(thing, dict) else getattr(thing, name, None)

    choices = field(response, "choices") or []
    # LiteLLM's subscription Responses bridge emits narration and function calls as
    # separate choices from ONE generation. Reading choices[0] loses its tool calls.
    # Other providers' choices are alternative generations, so keep their first one.
    parts = choices if access.model.startswith("chatgpt/") else choices[:1]
    messages = [field(choice, "message") for choice in parts]
    choice = next((part for part in parts if field(field(part, "message"), "tool_calls")),
                  parts[0] if parts else None)
    calls, refusal = [], None
    for raw in [call for message in messages for call in field(message, "tool_calls") or []]:
        function = field(raw, "function")
        text = field(function, "arguments") or "{}"
        try:
            arguments = json.loads(text) if isinstance(text, str) else dict(text)
            if not isinstance(arguments, dict):
                raise ValueError("not an object")
        except ValueError:
            arguments = {}
            refusal = coded("MA0004", f"the arguments to {field(function, 'name')} "
                                      "were not a JSON object")
        calls.append(ToolCall(id=str(field(raw, "id")), name=str(field(function, "name")),
                              arguments=arguments))
    usage = field(response, "usage")
    return AgentReply(
        text="\n\n".join(field(message, "content") for message in messages
                          if field(message, "content")),
        calls=calls,
        usage=Usage(
            model=field(response, "model") or access.model,
            duration_ms=0 if not started else _elapsed(started),
            input_tokens=field(usage, "prompt_tokens"),
            output_tokens=field(usage, "completion_tokens"),
            # Cached input, as OpenAI-shaped (`prompt_tokens_details.cached_tokens`) or Anthropic-
            # shaped (`cache_read_input_tokens`) providers report it; `None` when unreported.
            cached_tokens=(field(field(usage, "prompt_tokens_details"), "cached_tokens")
                           or field(usage, "cache_read_input_tokens")),
            finish_reason=field(choice, "finish_reason") if choice is not None else None,
        ),
        refusal=refusal,
    )


def context_window(model: str) -> int | None:
    """How many input tokens `model` takes, from LiteLLM's model information; `None` when it
    does not know the model (a local endpoint, a new name). Never raises: the chat's context
    ring then shows the count alone."""
    import litellm

    try:
        window = litellm.get_model_info(model).get("max_input_tokens")
    except Exception:  # noqa: BLE001 — an unmapped model is a normal answer here
        return None
    return int(window) if isinstance(window, int) and window > 0 else None
