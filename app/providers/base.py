import os
from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from pydantic import BaseModel, Field

from app.errors import ClearanceError


class ModelError(Exception):
    """The model provider failed while completing a turn."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class ToolCall(BaseModel):
    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class Turn(BaseModel):
    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    token_count: int | None = None
    output: list[Any] = Field(default_factory=list)


class Model(Protocol):
    def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]],
    ) -> Turn:
        """Return the next turn. Tool calls and text may both be empty."""


def provider_catalog() -> dict[str, Any]:
    active = os.environ.get("CLEARANCE_MODEL", "").strip().lower() or "unset"
    return {
        "active_mode": active,
        "providers": [
            {"id": "fake", "label": "Built-in Deterministic Demo Script", "configured": True},
            {"id": "gemini", "label": "Google Gemini (gemini-2.5-flash)", "configured": bool(os.environ.get("GEMINI_API_KEY", "").strip())},
            {"id": "openai", "label": "OpenAI (gpt-4o-mini)", "configured": bool(os.environ.get("OPENAI_API_KEY", "").strip())},
            {"id": "ollama", "label": "Ollama Local LLM", "configured": True},
            {"id": "xai", "label": "xAI (grok-4.7)", "configured": bool(os.environ.get("XAI_API_KEY", "").strip())},
        ],
    }


def model_for_request() -> Model:
    kind = os.environ.get("CLEARANCE_MODEL", "").strip().lower()
    xai_key = os.environ.get("XAI_API_KEY", "").strip()
    if kind == "fake":
        from app.providers.demo import DemoScript

        return DemoScript()
    if kind in {"gemini", "openai", "ollama", "xai"}:
        return open_model(kind)
    if kind == "live" or (not kind and xai_key):
        return open_model("live")
    if not kind and not xai_key:
        raise ClearanceError(
            "CLEARANCE_MODEL is not set and XAI_API_KEY is not set. Use fake, live, gemini, openai, or ollama.",
        )
    raise ClearanceError("CLEARANCE_MODEL must be fake, live, gemini, openai, ollama, or xai.")


def open_model(kind: str, script: Sequence[Turn] | None = None) -> Model:
    choice = kind.strip().lower()
    if choice == "fake":
        from app.providers.fake import FakeLLM

        return FakeLLM(list(script or []))
    if choice == "demo":
        from app.providers.demo import DemoScript

        return DemoScript()
    if choice == "gemini":
        from app.providers.gemini import GeminiClient

        return GeminiClient(os.environ.get("GEMINI_API_KEY", ""))
    if choice == "openai":
        from app.providers.openai_compat import OpenAICompatClient

        return OpenAICompatClient.for_openai()
    if choice == "ollama":
        from app.providers.openai_compat import OpenAICompatClient

        return OpenAICompatClient.for_ollama()
    if choice in {"xai", "live"}:
        xai_key = os.environ.get("XAI_API_KEY", "").strip()
        if xai_key:
            from app.providers.xai import XaiClient

            return XaiClient(xai_key)
        if choice == "live":
            if os.environ.get("GEMINI_API_KEY", "").strip():
                from app.providers.gemini import GeminiClient

                return GeminiClient(os.environ["GEMINI_API_KEY"])
            if os.environ.get("OPENAI_API_KEY", "").strip():
                from app.providers.openai_compat import OpenAICompatClient

                return OpenAICompatClient.for_openai()
        raise ClearanceError(
            "XAI_API_KEY is not set. Use fake, or set XAI_API_KEY, GEMINI_API_KEY, or OPENAI_API_KEY and choose live.",
        )
    raise ClearanceError("The model choice must be fake, live, gemini, openai, ollama, or xai.")
