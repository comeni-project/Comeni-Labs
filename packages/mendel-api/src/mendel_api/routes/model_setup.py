"""Explicit connection setup: discover models before saving, or authorize a subscription."""

import asyncio
from typing import Literal

from comeni_core.diagnostics import coded
from comeni_core.settings.providers import provider_of
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, SecretStr, field_validator

from mendel_api.services import chatgpt_signin, probe
from mendel_api.services.settings_actions import ActionResult

router = APIRouter(prefix="/settings/models", tags=["settings"])


class ConnectionDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    server: Literal["ollama", "openai_compatible", "hosted"]
    provider: str = "custom"
    endpoint: str
    key: SecretStr | None = None

    @field_validator("provider")
    @classmethod
    def listable(cls, value: str) -> str:
        """A provider Comeni offers whose server can be asked for its models (`probed`)."""
        try:
            if provider_of(value).probed:
                return value
        except KeyError:
            pass
        raise ValueError(coded("MI0236", f"{value!r} is not a provider whose models can be "
                               "listed here"))

    @field_validator("endpoint")
    @classmethod
    def http_endpoint(cls, value: str) -> str:
        from urllib.parse import urlsplit

        parts = urlsplit(value)
        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or parts.username
            or parts.password
        ):
            raise ValueError(
                "Use an http:// or https:// server address without embedded credentials."
            )
        return value


@router.post("/discover", operation_id="discoverConnectionModels")
async def discover(draft: ConnectionDraft) -> ActionResult:
    try:
        models = await probe.listed(
            draft.endpoint,
            provider_of(draft.provider),
            draft.server,
            draft.key.get_secret_value() if draft.key else None,
        )
    except probe.ProbeFailed as error:
        return ActionResult(ok=False, says=str(error))
    return ActionResult(
        ok=True, says=f"Connection checked. Found {len(models)} models.", values=models
    )


class LocalProvider(BaseModel):
    provider: str

    @field_validator("provider")
    @classmethod
    def detectable(cls, value: str) -> str:
        """A provider whose local server can be looked for (`detect`)."""
        try:
            if provider_of(value).detect:
                return value
        except KeyError:
            pass
        raise ValueError(coded("MI0236", f"{value!r} is not a provider whose server can be "
                               "looked for here"))


class DetectedServer(BaseModel):
    endpoint: str
    models: list[str]


@router.post("/detect", operation_id="detectLocalModelServers")
async def detect(draft: LocalProvider) -> list[DetectedServer]:
    provider = provider_of(draft.provider)

    async def check(endpoint: str) -> DetectedServer | None:
        try:
            return DetectedServer(endpoint=endpoint, models=await probe.listed(
                endpoint, provider, provider.server))
        except probe.ProbeFailed:
            return None

    return [
        found
        for found in await asyncio.gather(*(check(endpoint) for endpoint in provider.detect))
        if found is not None
    ]


class SigninStatus(BaseModel):
    signed_in: bool


class DeviceSignin(BaseModel):
    session: str
    user_code: str
    verification_url: str
    interval: int
    expires_at: float
    state: Literal["pending"]


class SigninProgress(BaseModel):
    state: Literal["pending", "connected", "expired"]


@router.get("/chatgpt", operation_id="chatgptSigninStatus")
def signin_status() -> SigninStatus:
    try:
        return SigninStatus(signed_in=chatgpt_signin.status())
    except OSError:
        raise HTTPException(503, "The shared ChatGPT sign-in folder is not writable.") from None


@router.post("/chatgpt/models", operation_id="listSubscriptionModels")
def subscription_models() -> ActionResult:
    try:
        models = chatgpt_signin.models()
        return ActionResult(
            ok=True, says=f"Found {len(models)} subscription models.", values=models
        )
    except Exception:
        return ActionResult(
            ok=False,
            says="Could not load subscription models. Sign in again, or enter a model ID manually.",
        )


@router.post("/chatgpt/sign-in", operation_id="startChatgptSignin")
def start_signin() -> DeviceSignin:
    try:
        return DeviceSignin(**chatgpt_signin.start())
    except PermissionError:
        raise HTTPException(
            503,
            "Comeni cannot write its ChatGPT sign-in folder. "
            "The installation's folder ownership or permissions need to be repaired.",
        ) from None
    except OSError:
        raise HTTPException(
            503, "Comeni could not store the ChatGPT sign-in. Check disk space and permissions."
        ) from None
    except Exception:
        # Provider exceptions can contain credentials or response bodies; keep them server-side.
        raise HTTPException(503, "Could not start ChatGPT sign-in. Try again shortly.") from None


@router.post("/chatgpt/sign-in/{session}", operation_id="pollChatgptSignin")
def poll_signin(session: str) -> SigninProgress:
    try:
        return SigninProgress(state=chatgpt_signin.poll(session))
    except Exception:
        raise HTTPException(503, "Could not check ChatGPT sign-in. Please try again.") from None
