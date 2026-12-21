import json
import os
from collections.abc import Mapping, Sequence
from typing import Any
from uuid import uuid4

import httpx

from app.errors import ClearanceError
from app.providers.base import ModelError, ToolCall, Turn

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
TIMEOUT_SECONDS = 120.0


class GeminiClient:
    def __init__(self, api_key: str, model_id: str | None = None):
        key = api_key.strip()
        if not key:
            raise ClearanceError("GEMINI_API_KEY is not set.")
        self._api_key = key
        self.model_id = (model_id or os.environ.get("GEMINI_MODEL", "")).strip() or DEFAULT_GEMINI_MODEL

    def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]],
    ) -> Turn:
        system_instruction, contents = _gemini_contents(messages)
        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {"temperature": 0},
        }
        if system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
        if tools:
            payload["tools"] = [{"functionDeclarations": [_gemini_tool(item) for item in tools]}]

        response = httpx.post(
            f"{GEMINI_BASE_URL}/{self.model_id}:generateContent",
            headers={"x-goog-api-key": self._api_key},
            json=payload,
            timeout=TIMEOUT_SECONDS,
        )
        if response.status_code >= 400:
            raise ModelError(f"The Gemini request failed with status {response.status_code}.")
        body = response.json()
        if not isinstance(body, Mapping):
            raise ModelError("The Gemini response was not a JSON object.")
        return _parse_gemini_turn(body)


def _gemini_tool(item: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "name": str(item["name"]),
        "description": str(item.get("description") or ""),
        "parameters": item.get("parameters") or {"type": "object", "properties": {}},
    }


def _gemini_contents(messages: Sequence[Mapping[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    system_parts: list[str] = []
    contents: list[dict[str, Any]] = []
    call_names: dict[str, str] = {}

    for message in messages:
        role = str(message.get("role", "user"))
        if role == "system":
            text = str(message.get("content") or "").strip()
            if text:
                system_parts.append(text)
            continue
        if role == "assistant":
            parts: list[dict[str, Any]] = []
            text = str(message.get("content") or "")
            if text:
                parts.append({"text": text})
            for call in message.get("tool_calls") or []:
                call_id = str(call.get("id") or "")
                call_name = str(call.get("name") or "")
                if call_id and call_name:
                    call_names[call_id] = call_name
                args = call.get("arguments") or {}
                if isinstance(args, str):
                    args = json.loads(args) if args.strip() else {}
                parts.append({"functionCall": {"name": call_name, "args": args}})
            if parts:
                contents.append({"role": "model", "parts": parts})
            continue
        if role == "tool":
            call_id = str(message.get("tool_call_id") or "")
            name = call_names.get(call_id, "tool")
            raw = message.get("content") or "{}"
            if isinstance(raw, str):
                try:
                    parsed = json.loads(raw)
                except json.JSONDecodeError:
                    parsed = {"output": raw}
            elif isinstance(raw, Mapping):
                parsed = dict(raw)
            else:
                parsed = {"output": raw}
            contents.append({
                "role": "user",
                "parts": [{"functionResponse": {"name": name, "response": parsed}}],
            })
            continue
        text = str(message.get("content") or "")
        if text:
            contents.append({"role": "user", "parts": [{"text": text}]})

    return "\n\n".join(system_parts), contents


def _parse_gemini_turn(body: Mapping[str, Any]) -> Turn:
    candidates = body.get("candidates") or []
    texts: list[str] = []
    calls: list[ToolCall] = []
    if candidates and isinstance(candidates[0], Mapping):
        content = candidates[0].get("content") or {}
        for part in content.get("parts") or []:
            if not isinstance(part, Mapping):
                continue
            if "text" in part and part["text"]:
                texts.append(str(part["text"]))
            if "functionCall" in part and isinstance(part["functionCall"], Mapping):
                fc = part["functionCall"]
                args = fc.get("args") or {}
                if not isinstance(args, Mapping):
                    raise ModelError("Gemini returned functionCall args that are not an object.")
                calls.append(
                    ToolCall(
                        id=str(fc.get("id") or f"gemini-{uuid4().hex[:8]}"),
                        name=str(fc.get("name") or ""),
                        arguments=dict(args),
                    )
                )
    usage = body.get("usageMetadata")
    token_count = None
    if isinstance(usage, Mapping) and "totalTokenCount" in usage:
        token_count = int(usage["totalTokenCount"])
    return Turn(text="".join(texts), tool_calls=calls, token_count=token_count)
