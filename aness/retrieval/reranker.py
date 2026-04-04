"""Cross-encoder re-ranking using ms-marco-MiniLM-L-6-v2."""
from __future__ import annotations

import asyncio
from functools import lru_cache

from aness.retrieval.search import SearchResult

_MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"


@lru_cache(maxsize=1)
def _get_cross_encoder():
    from sentence_transformers import CrossEncoder
    return CrossEncoder(_MODEL_NAME)


async def rerank(query: str, results: list[SearchResult]) -> list[SearchResult]:
    """
    Re-rank search results using a cross-encoder model.
    Returns the same list reordered by relevance score (highest first).
    """
    if not results:
        return results

    cross_encoder = await asyncio.to_thread(_get_cross_encoder)
    pairs = [[query, r.content] for r in results]
    scores = await asyncio.to_thread(cross_encoder.predict, pairs)

    ranked = sorted(
        zip(results, scores),
        key=lambda x: x[1],
        reverse=True,
    )
    return [r for r, _ in ranked]
