"""Admin endpoints — health check and config inspection."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from aness.config import Settings, get_settings

router = APIRouter(prefix="/api", tags=["admin"])


@router.get("/health")
async def health():
    return {"status": "ok"}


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
