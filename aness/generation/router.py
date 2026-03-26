"""Query complexity router — classifies queries into Tier 1, 2, or 3."""
from __future__ import annotations

import re

import tiktoken

from aness.config import RouterConfig

_MULTI_PART_CONNECTORS = re.compile(
    r"\b(and|or|compare|comparison|difference|between|versus|vs\.?)\b",
    re.IGNORECASE,
)

_SYNTHESIS_KEYWORDS = re.compile(
    r"\b(summarize|summary|compare|explain\s+why|explain\s+how|how\s+does|"
    r"what\s+is\s+the\s+relationship|overview|describe\s+all|list\s+all|"
    r"walk\s+me\s+through|tell\s+me\s+about)\b",
    re.IGNORECASE,
)

_enc = None


def _token_count(text: str) -> int:
    global _enc
    if _enc is None:
        _enc = tiktoken.get_encoding("cl100k_base")
    return len(_enc.encode(text))


def route_query(
    query: str,
    top_similarity: float | None,
    cfg: RouterConfig,
) -> int:
    """
    Classify query complexity and return the appropriate tier (1, 2, or 3).

    Tier 1 — simple factual lookup (fast/free models)
    Tier 2 — moderate reasoning (balanced models)
    Tier 3 — complex synthesis (high-quality models)
    """
    token_count = _token_count(query)
    has_connectors = bool(_MULTI_PART_CONNECTORS.search(query))
    has_synthesis = bool(_SYNTHESIS_KEYWORDS.search(query))

    # Tier 3: explicitly complex
    if (
        token_count > cfg.complex_token_threshold
        or has_synthesis
        or (top_similarity is not None and top_similarity < cfg.low_similarity_threshold)
    ):
        return 3

    # Tier 1: clearly simple
    if (
        token_count < cfg.simple_token_threshold
        and not has_connectors
        and not has_synthesis
        and (top_similarity is None or top_similarity >= cfg.high_similarity_threshold)
    ):
        return 1

    # Tier 2: everything in between
    return 2
