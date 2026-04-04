"""Admin endpoints — health check and config inspection."""
from __future__ import annotations

from pathlib import Path
from typing import Annotated

import yaml
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from aness.config import Settings, get_settings

router = APIRouter(prefix="/api", tags=["admin"])

_CONFIG_PATH = Path("config.yaml")


class TierUpdate(BaseModel):
    provider: str | None = None
    model: str | None = None
    max_tokens: int | None = None


class ModelsUpdate(BaseModel):
    tier1: TierUpdate | None = None
    tier2: TierUpdate | None = None
    tier3: TierUpdate | None = None


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.put("/config/models")
async def update_models(body: ModelsUpdate):
    """Hot-swap generation model config. Writes to config.yaml and reloads settings."""
    data: dict = {}
    if _CONFIG_PATH.exists():
        with open(_CONFIG_PATH) as f:
            data = yaml.safe_load(f) or {}

    generation = data.setdefault("generation", {})
    for tier_name, tier_update in [("tier1", body.tier1), ("tier2", body.tier2), ("tier3", body.tier3)]:
        if tier_update is None:
            continue
        tier_data = generation.setdefault(tier_name, {})
        if tier_update.provider is not None:
            tier_data["provider"] = tier_update.provider
        if tier_update.model is not None:
            tier_data["model"] = tier_update.model
        if tier_update.max_tokens is not None:
            tier_data["max_tokens"] = tier_update.max_tokens

    with open(_CONFIG_PATH, "w") as f:
        yaml.safe_dump(data, f, default_flow_style=False, allow_unicode=True)

    get_settings.cache_clear()
    updated = get_settings()

    return {
        "tier1": {"model": updated.generation.tier1.model, "provider": updated.generation.tier1.provider},
        "tier2": {"model": updated.generation.tier2.model, "provider": updated.generation.tier2.provider},
        "tier3": {"model": updated.generation.tier3.model, "provider": updated.generation.tier3.provider},
    }


@router.get("/config")
async def get_config(settings: Annotated[Settings, Depends(get_settings)]):
    """Return sanitized config (no secrets)."""
    return {
        "embedding": {
            "provider": settings.embedding.provider,
            "model": settings.embedding.model,
            "dimensions": settings.embedding.dimensions,
        },
        "generation": {
            "tier1": {"model": settings.generation.tier1.model, "provider": settings.generation.tier1.provider},
            "tier2": {"model": settings.generation.tier2.model, "provider": settings.generation.tier2.provider},
            "tier3": {"model": settings.generation.tier3.model, "provider": settings.generation.tier3.provider},
        },
        "retrieval": {
            "top_k": settings.retrieval.top_k,
            "min_similarity": settings.retrieval.min_similarity,
            "rerank": settings.retrieval.rerank,
        },
        "chunking": {
            "max_tokens": settings.chunking.max_tokens,
            "overlap_tokens": settings.chunking.overlap_tokens,
        },
        "cognee": {
            "enabled": settings.cognee.enabled,
            "graph_store": settings.cognee.graph_store,
            "search_mode": settings.cognee.search_mode,
            "use_graph_for_tier": settings.cognee.use_graph_for_tier,
        },
    }
