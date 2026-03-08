from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AIResponse:
    text: str


class AIProvider:
    name: str

    def ask(self, prompt: str, *, max_tokens: int = 800, temperature: float = 0.2) -> AIResponse:
        raise NotImplementedError
