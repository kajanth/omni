from __future__ import annotations

from omnitool.ai.base import AIProvider, AIResponse
from omnitool.ai.http import post_json


class ClaudeProvider(AIProvider):
    name = "claude"

    def __init__(self, api_key: str, model: str) -> None:
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is required for Claude provider")
        self._api_key = api_key
        self._model = model

    def ask(self, prompt: str, *, max_tokens: int = 800, temperature: float = 0.2) -> AIResponse:
        payload = {
            "model": self._model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        data = post_json(
            url="https://api.anthropic.com/v1/messages",
            payload=payload,
            headers={
                "x-api-key": self._api_key,
                "anthropic-version": "2023-06-01",
            },
        )

        text_parts: list[str] = []
        for block in data.get("content", []):
            if block.get("type") == "text":
                chunk = (block.get("text") or "").strip()
                if chunk:
                    text_parts.append(chunk)

        text = "\n".join(text_parts).strip()
        if not text:
            raise RuntimeError("Claude response did not contain text")
        return AIResponse(text=text)
