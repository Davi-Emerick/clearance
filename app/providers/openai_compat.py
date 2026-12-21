import json
import os
from collections.abc import Mapping, Sequence
from typing import Any
from uuid import uuid4

import httpx

from app.errors import ClearanceError
from app.providers.base import ModelError, ToolCall, Turn

DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_OPENAI_URL = "https://api.openai.com/v1"
DEFAULT_OLLAMA_MODEL = "qwen2.5:7b"
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434/v1"
TIMEOUT_SECONDS = 180.0


class OpenAICompatClient:
    """Chat Completions tool-calling client for OpenAI and local Ollama endpoints."""

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_OPENAI_URL,
        model_id: str = DEFAULT_OPENAI_MODEL,
        require_key: bool = True,
    ):
        key = api_key.strip()
        if require_key and not key:
            raise ClearanceError("OPENAI_API_KEY is not set.")
        self._api_key = key
        self._base_url = base_url.rstrip("/")
        self.model_id = model_id.strip()

    @classmethod
    def for_openai(cls) -> "OpenAICompatClient":
        key = os.environ.get("OPENAI_API_KEY", "").strip()
        url = os.environ.get("OPENAI_BASE_URL", "").strip() or DEFAULT_OPENAI_URL
        model = os.environ.get("OPENAI_MODEL", "").strip() or DEFAULT_OPENAI_MODEL
        return cls(api_key=key, base_url=url, model_id=model, require_key=True)

    @classmethod
    def for_ollama(cls) -> "OpenAICompatClient":
        url = os.environ.get("OLLAMA_BASE_URL", "").strip() or DEFAULT_OLLAMA_URL
        model = os.environ.get("OLLAMA_MODEL", "").strip() or DEFAULT_OLLAMA_MODEL
        return cls(api_key="ollama", base_url=url, model_id=model, require_key=False)

    def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]],
    ) -> Turn:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        payload: dict[str, Any] = {
            "model": self.model_id,
            "messages": _chat_messages(messages),
            "temperature": 0,
        }
        if tools:
            payload["tools"] = [_chat_tool(item) for item in tools]

        response = httpx.post(
            f"{self._base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=TIMEOUT_SECONDS,
        )
        if response.status_code >= 400:
            raise ModelError(f"The model request failed with status {response.status_code}.")
        body = response.json()
        if not isinstance(body, Mapping):
            raise ModelError("The model response was not a JSON object.")
        return _parse_chat_turn(body)


def _chat_tool(item: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": str(item["name"]),
            "description": str(item.get("description") or ""),
            "parameters": item.get("parameters") or {"type": "object", "properties": {}},
        },
    }


def _chat_messages(messages: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    formatted: list[dict[str, Any]] = []
    for message in messages:
        role = str(message.get("role", "user"))
        if role == "assistant":
            entry: dict[str, Any] = {"role": "assistant", "content": message.get("content") or ""}
            calls = message.get("tool_calls") or []
            if calls:
                entry["tool_calls"] = [
                    {
                        "id": str(call.get("id") or ""),
                        "type": "function",
                        "function": {
                            "name": str(call.get("name") or ""),
                            "arguments": (
                                call["arguments"]
                                if isinstance(call.get("arguments"), str)
                                else json.dumps(call.get("arguments") or {})
                            ),
                        },
                    }
                    for call in calls
                ]
            formatted.append(entry)
            continue
        if role == "tool":
            formatted.append({
                "role": "tool",
                "tool_call_id": str(message.get("tool_call_id") or ""),
                "content": str(message.get("content") or "{}"),
            })
            continue
        formatted.append({"role": role, "content": str(message.get("content") or "")})
    return formatted


def _parse_chat_turn(body: Mapping[str, Any]) -> Turn:
    choices = body.get("choices") or []
    if not choices or not isinstance(choices[0], Mapping):
        return Turn()
    msg = choices[0].get("message") or {}
    if not isinstance(msg, Mapping):
        return Turn()
    text = str(msg.get("content") or "")
    calls: list[ToolCall] = []
    for raw_call in msg.get("tool_calls") or []:
        if not isinstance(raw_call, Mapping):
            continue
        fn = raw_call.get("function") or {}
        if not isinstance(fn, Mapping):
            continue
        raw_args = fn.get("arguments", "{}")
        if isinstance(raw_args, str):
            try:
                args = json.loads(raw_args) if raw_args.strip() else {}
            except json.JSONDecodeError as exc:
                raise ModelError("The model returned a tool call that is not JSON.") from exc
        elif isinstance(raw_args, Mapping):
            args = dict(raw_args)
        else:
            raise ModelError("The model returned a tool call that is not JSON.")
        if not isinstance(args, dict):
            raise ModelError("The model returned a tool call that is not JSON.")
        calls.append(
            ToolCall(
                id=str(raw_call.get("id") or f"call-{uuid4().hex[:8]}"),
                name=str(fn.get("name") or ""),
                arguments=args,
            )
        )
    usage = body.get("usage")
    token_count = None
    if isinstance(usage, Mapping) and "total_tokens" in usage:
        token_count = int(usage["total_tokens"])
    return Turn(text=text, tool_calls=calls, token_count=token_count)
