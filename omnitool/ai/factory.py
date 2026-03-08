from __future__ import annotations

from omnitool.ai.base import AIProvider
from omnitool.ai.bedrock import BedrockProvider
from omnitool.ai.claude import ClaudeProvider
from omnitool.ai.gemini import GeminiProvider
from omnitool.config import AppConfig


def make_provider(config: AppConfig, provider_name: str | None = None) -> AIProvider:
    selected = (provider_name or config.default_provider).strip().lower()
    if selected == "gemini":
        return GeminiProvider(api_key=config.gemini_api_key or "", model=config.gemini_model)
    if selected == "claude":
        return ClaudeProvider(api_key=config.anthropic_api_key or "", model=config.claude_model)
    if selected == "bedrock":
        return BedrockProvider(
            model=config.bedrock_model,
            aws_region=config.aws_region,
            aws_profile=config.aws_profile,
        )
    raise ValueError(f"unsupported provider: {selected}")
