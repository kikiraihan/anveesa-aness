"""Prompt builder — assembles retrieval context + session history into LLM prompt."""
from __future__ import annotations

from aness.retrieval.search import SearchResult


def build_system_prompt(kb_name: str = "the knowledge base") -> str:
    return (
        f"You are a helpful assistant for {kb_name}.\n"
        "Answer questions based ONLY on the provided context.\n"
        "If the answer is not in the context, say so clearly — do not make up information.\n"
        "Always cite the source section when referencing specific information."
    )


def build_context_block(
    search_results: list[SearchResult],
    graph_context: str = "",
    session_history: str = "",
) -> str:
    """Build the context string to inject into the user message."""
    parts: list[str] = []

    if search_results:
        for result in search_results:
            section = result.section_path or result.source_file
            parts.append(
                f'<source file="{result.source_file}" section="{section}" '
                f'similarity="{result.similarity:.3f}">\n{result.content}\n</source>'
            )

    if graph_context and graph_context.strip():
        parts.append(f"<graph_context>\n{graph_context.strip()}\n</graph_context>")

    if session_history and session_history.strip():
        parts.append(f"<session_history>\n{session_history.strip()}\n</session_history>")

    return "\n\n".join(parts)


def build_user_message(query: str, context_block: str) -> str:
    """Combine context and user query into a single user message."""
    if context_block:
        return f"Context:\n{context_block}\n\nQuestion: {query}"
    return f"Question: {query}"


def build_source_citations(search_results: list[SearchResult]) -> list[dict]:
    """Extract source citation metadata from search results."""
    return [
        {
            "source_file": r.source_file,
            "section_path": r.section_path,
            "similarity": round(r.similarity, 4),
            "chunk_id": r.chunk_id,
        }
        for r in search_results
    ]
