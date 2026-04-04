"""Chat and semantic search endpoints."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aness.config import Settings, get_settings
from aness.db.models import Conversation, KnowledgeBase, Message
from aness.db.session import get_db
from aness.generation.llm import generate
from aness.generation.prompt import (
    build_context_block,
    build_source_citations,
    build_system_prompt,
    build_user_message,
)
from aness.generation.router import route_query
from aness.retrieval.embedder import get_embedder
from aness.retrieval.search import SearchResult, similarity_search

router = APIRouter(prefix="/api/kb", tags=["chat"])


# --- Schemas ---

class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None  # omit to start a new conversation


class SourceCitation(BaseModel):
    source_file: str
    section_path: str | None
    similarity: float
    chunk_id: str


class ChatResponse(BaseModel):
    answer: str
    conversation_id: str
    message_id: str
    sources: list[SourceCitation]
    model_used: str
    tier_used: int
    latency_ms: int


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    sources: list | None
    model_used: str | None
    tier_used: int | None
    latency_ms: int | None
    created_at: str


class SearchRequest(BaseModel):
    query: str
    top_k: int = 5


class SearchResultOut(BaseModel):
    chunk_id: str
    source_file: str
    section_path: str | None
    content: str
    similarity: float


# --- Endpoints ---

@router.post("/{kb_id}/chat", response_model=ChatResponse)
async def chat(
    kb_id: str,
    body: ChatRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    kb = await _get_kb_or_404(db, kb_id)
    kb_uuid = uuid.UUID(kb_id)

    # Get or create conversation
    conv_id = body.conversation_id
    if conv_id:
        conv = await db.get(Conversation, uuid.UUID(conv_id))
        if not conv or str(conv.kb_id) != kb_id:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        conv = Conversation(kb_id=kb_uuid)
        db.add(conv)
        await db.flush()
        await db.refresh(conv)
        conv_id = str(conv.id)

    # Persist user message
    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=body.message,
    )
    db.add(user_msg)
    await db.flush()

    # Embed query
    embedder = get_embedder(settings)
    query_embedding = await embedder.embed(body.message)

    # Vector search
    results: list[SearchResult] = await similarity_search(
        db,
        kb_id=kb_id,
        query_embedding=query_embedding,
        top_k=settings.retrieval.top_k,
        min_similarity=settings.retrieval.min_similarity,
    )

    top_similarity = results[0].similarity if results else None

    # Route to tier
    tier = route_query(body.message, top_similarity, settings.router)

    # Re-rank for tier 2+ if enabled
    if settings.retrieval.rerank and tier >= 2 and results:
        try:
            from aness.retrieval.reranker import rerank
            results = await rerank(body.message, results)
        except Exception:
            pass

    # Cognee graph search for tier 2+
    graph_context = ""
    session_history = ""
    if settings.cognee.enabled and tier >= settings.cognee.use_graph_for_tier:
        try:
            from aness.memory.cognee_client import graph_search
            from aness.memory.session_manager import get_session_context
            graph_context = await graph_search(body.message, kb_id)
            session_history = await get_session_context(conv_id, body.message)
        except Exception:
            pass

    # Build prompt and generate
    system_prompt = build_system_prompt(kb_name=kb.name)
    context_block = build_context_block(results, graph_context, session_history)
    user_message = build_user_message(body.message, context_block)

    llm_resp = await generate(system_prompt, user_message, tier, settings)

    # Persist assistant message
    sources = build_source_citations(results)
    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=llm_resp.answer,
        sources=sources,
        model_used=llm_resp.model_used,
        tier_used=llm_resp.tier_used,
        latency_ms=llm_resp.latency_ms,
    )
    db.add(assistant_msg)
    await db.flush()
    await db.refresh(assistant_msg)

    # Add turn to Cognee session memory (non-blocking)
    if settings.cognee.enabled:
        try:
            from aness.memory.session_manager import add_to_session
            await add_to_session(conv_id, "user", body.message)
            await add_to_session(conv_id, "assistant", llm_resp.answer)
        except Exception:
            pass

    return ChatResponse(
        answer=llm_resp.answer,
        conversation_id=conv_id,
        message_id=str(assistant_msg.id),
        sources=[SourceCitation(**s) for s in sources],
        model_used=llm_resp.model_used,
        tier_used=llm_resp.tier_used,
        latency_ms=llm_resp.latency_ms,
    )


@router.get("/{kb_id}/chat/{conv_id}", response_model=list[MessageOut])
async def get_conversation(
    kb_id: str,
    conv_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await _get_kb_or_404(db, kb_id)
    conv = await db.get(Conversation, uuid.UUID(conv_id))
    if not conv or str(conv.kb_id) != kb_id:
        raise HTTPException(status_code=404, detail="Conversation not found")

    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.created_at)
    )
    messages = result.scalars().all()
    return [
        MessageOut(
            id=str(m.id),
            role=m.role,
            content=m.content,
            sources=m.sources,
            model_used=m.model_used,
            tier_used=m.tier_used,
            latency_ms=m.latency_ms,
            created_at=m.created_at.isoformat(),
        )
        for m in messages
    ]


@router.delete("/{kb_id}/chat/{conv_id}", status_code=204)
async def clear_conversation(
    kb_id: str,
    conv_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    await _get_kb_or_404(db, kb_id)
    conv = await db.get(Conversation, uuid.UUID(conv_id))
    if not conv or str(conv.kb_id) != kb_id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    await db.delete(conv)

    if settings.cognee.enabled:
        try:
            from aness.memory.session_manager import clear_session
            await clear_session(conv_id)
        except Exception:
            pass


@router.post("/{kb_id}/search", response_model=list[SearchResultOut])
async def semantic_search(
    kb_id: str,
    body: SearchRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    await _get_kb_or_404(db, kb_id)
    embedder = get_embedder(settings)
    query_embedding = await embedder.embed(body.query)
    results = await similarity_search(
        db,
        kb_id=kb_id,
        query_embedding=query_embedding,
        top_k=body.top_k,
        min_similarity=settings.retrieval.min_similarity,
    )
    return [
        SearchResultOut(
            chunk_id=r.chunk_id,
            source_file=r.source_file,
            section_path=r.section_path,
            content=r.content,
            similarity=r.similarity,
        )
        for r in results
    ]


# --- Helper ---

async def _get_kb_or_404(db: AsyncSession, kb_id: str) -> KnowledgeBase:
    try:
        kb_uuid = uuid.UUID(kb_id)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid kb_id format")
    kb = await db.get(KnowledgeBase, kb_uuid)
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return kb
