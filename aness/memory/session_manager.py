"""Session manager — per-conversation Cognee memory using conversation_id as namespace."""
from __future__ import annotations

import uuid


def _make_session_dataset(conversation_id: str) -> str:
    """Cognee dataset name for a conversation's session memory."""
    return f"session_{conversation_id}"


async def add_to_session(conversation_id: str, role: str, content: str) -> None:
    """
    Persist a turn (user or assistant message) into Cognee session memory.
    The session is namespaced by conversation_id.
    """
    from aness.memory.cognee_client import _init_cognee
    import cognee  # type: ignore

    _init_cognee()
    dataset = _make_session_dataset(conversation_id)
    turn_text = f"{role.upper()}: {content}"
    try:
        await cognee.add(turn_text, dataset_name=dataset)
    except Exception:
        pass  # Session memory failure is non-fatal


async def get_session_context(conversation_id: str, query: str) -> str:
    """
    Retrieve session history context relevant to the current query.
    Returns a string suitable for inclusion in the LLM prompt.
    """
    import cognee  # type: ignore
    from cognee.api.v1.search import SearchType  # type: ignore
    from aness.memory.cognee_client import _init_cognee

    _init_cognee()
    try:
        results = await cognee.search(
            query,
            search_type=SearchType.CHUNKS,
        )
        if not results:
            return ""
        if isinstance(results, list):
            parts = [str(r) for r in results[:10]]
            return "\n".join(parts)
        return str(results)
    except Exception:
        return ""


async def clear_session(conversation_id: str) -> None:
    """Clear session memory for a conversation."""
    import cognee  # type: ignore
    from aness.memory.cognee_client import _init_cognee

    _init_cognee()
    try:
        # Cognee v0.1: prune_data clears all — per-dataset delete in future
        await cognee.prune_data()
    except Exception:
        pass


def new_session_id() -> str:
    return str(uuid.uuid4())
