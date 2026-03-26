"""pgvector cosine similarity search."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aness.db.models import Chunk


@dataclass
class SearchResult:
    chunk_id: str
    source_file: str
    section_path: str | None
    content: str
    similarity: float
    token_count: int | None
    metadata: dict[str, Any] | None


async def similarity_search(
    db: AsyncSession,
    kb_id: str,
    query_embedding: list[float],
    top_k: int = 5,
    min_similarity: float = 0.65,
) -> list[SearchResult]:
    """
    Find the top-K most similar chunks in the given KB using cosine similarity.
    Returns results with similarity >= min_similarity, ordered by similarity desc.
    """
    kb_uuid = uuid.UUID(kb_id)

    # Use pgvector's <=> operator (cosine distance); similarity = 1 - distance
    stmt = (
        select(
            Chunk.id,
            Chunk.source_file,
            Chunk.section_path,
            Chunk.content,
            Chunk.token_count,
            Chunk.chunk_metadata,
            (1 - Chunk.embedding.cosine_distance(query_embedding)).label("similarity"),
        )
        .where(Chunk.kb_id == kb_uuid)
        .where(Chunk.embedding.is_not(None))
        .order_by(Chunk.embedding.cosine_distance(query_embedding))
        .limit(top_k * 2)  # fetch extra to filter by min_similarity
    )

    result = await db.execute(stmt)
    rows = result.fetchall()

    results = []
    for row in rows:
        sim = float(row.similarity)
        if sim >= min_similarity:
            results.append(
                SearchResult(
                    chunk_id=str(row.id),
                    source_file=row.source_file,
                    section_path=row.section_path,
                    content=row.content,
                    similarity=sim,
                    token_count=row.token_count,
                    metadata=row.chunk_metadata,
                )
            )
        if len(results) >= top_k:
            break

    return results
