"""LiteLLM wrapper — routes to the correct model tier and returns a structured response."""
from __future__ import annotations

import time
from dataclasses import dataclass

from aness.config import Settings, TierConfig


@dataclass
class LLMResponse:
    answer: str
    model_used: str
    tier_used: int
    latency_ms: int


def _tier_config(settings: Settings, tier: int) -> TierConfig:
    if tier == 1:
        return settings.generation.tier1
    elif tier == 2:
        return settings.generation.tier2
    else:
        return settings.generation.tier3


def _litellm_model_string(cfg: TierConfig) -> str:
    """
    Build the LiteLLM model string per provider:
      - ollama:      "ollama/gemma3:12b"
      - openrouter:  "openrouter/google/gemma-3-12b-it:free"
      - anthropic:   "claude-sonnet-4-6"
      - openai:      "gpt-4o-mini"
      - google:      "gemini/gemini-2.0-flash"
    """
    if cfg.provider == "ollama":
        return f"ollama/{cfg.model}"
    if cfg.provider == "openrouter":
        # LiteLLM expects "openrouter/<model>" for OpenRouter
        if cfg.model.startswith("openrouter/"):
            return cfg.model
        return f"openrouter/{cfg.model}"
    return cfg.model


async def generate(
    system_prompt: str,
    user_message: str,
    tier: int,
    settings: Settings,
) -> LLMResponse:
    """Call LiteLLM with the appropriate model for the given tier."""
    import os
    import litellm  # type: ignore

    cfg = _tier_config(settings, tier)
    model = _litellm_model_string(cfg)

    kwargs: dict = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "max_tokens": cfg.max_tokens,
    }

    if cfg.provider == "ollama" and cfg.base_url:
        kwargs["api_base"] = cfg.base_url

    if cfg.provider == "openrouter":
        kwargs["api_base"] = "https://openrouter.ai/api/v1"
        kwargs["api_key"] = os.environ.get("OPENROUTER_API_KEY", "")

    start = time.monotonic()
    response = await litellm.acompletion(**kwargs)
    latency_ms = int((time.monotonic() - start) * 1000)

    answer = response.choices[0].message.content or ""
    return LLMResponse(
        answer=answer,
        model_used=model,
        tier_used=tier,
        latency_ms=latency_ms,
    )
