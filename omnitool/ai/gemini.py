from __future__ import annotations

from omnitool.ai.base import AIProvider, AIResponse
from omnitool.ai.http import post_json


class GeminiProvider(AIProvider):
    name = "gemini"

    def __init__(self, api_key: str, model: str) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required for Gemini provider")
        self._api_key = api_key
        self._model = model

    def ask(self, prompt: str, *, max_tokens: int = 800, temperature: float = 0.2) -> AIResponse:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{self._model}:generateContent"
            f"?key={self._api_key}"
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            },
        }
        data = post_json(url=url, payload=payload, headers={})
        candidates = data.get("candidates", [])
        if not candidates:
            raise RuntimeError("Gemini returned no candidates")

        parts = candidates[0].get("content", {}).get("parts", [])
        text = "\n".join(part.get("text", "") for part in parts).strip()
        if not text:
            raise RuntimeError("Gemini response did not contain text")
        return AIResponse(text=text)
