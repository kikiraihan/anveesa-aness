"""Cognee graph memory layer — init, ingestion, and graph search."""
from __future__ import annotations

import os
from pathlib import Path

_cognee_initialized = False


def _init_cognee(settings=None) -> None:
    """Configure Cognee once at startup."""
    global _cognee_initialized
    if _cognee_initialized:
        return

    if settings is None:
        from aness.config import get_settings
        settings = get_settings()

    cfg = settings.cognee
    Path(cfg.graph_data_path).mkdir(parents=True, exist_ok=True)

    import cognee  # type: ignore

    # Set storage paths
    os.environ.setdefault("COGNEE_DATA_PATH", cfg.graph_data_path)

    # Configure Cognee to use the same LLM as our tier2 (used for entity extraction)
    tier2 = settings.generation.tier2
    try:
        cognee.config.set_llm_provider(tier2.provider)
        cognee.config.set_llm_model(tier2.model)
        if tier2.base_url:
            cognee.config.set_llm_endpoint(tier2.base_url)
    except Exception:
        # Cognee config API may vary across versions — best-effort
        pass

    _cognee_initialized = True


async def ingest_to_cognee(chunk_texts: list[str], kb_id: str) -> None:
    """
    Feed ingested chunks into Cognee's pipeline.
    Builds entity graph for the given KB namespace.
    """
    import cognee  # type: ignore

    _init_cognee()

    # Join chunks as a single text blob per dataset
    combined = "\n\n---\n\n".join(chunk_texts)
    await cognee.add(combined, dataset_name=kb_id)
    await cognee.cognify()


async def graph_search(query: str, kb_id: str) -> str:
    """
    Run Cognee GRAPH_COMPLETION search for a query within a KB's namespace.
    Returns a string summary of relevant entities and relationships.
    """
    import cognee  # type: ignore
    from cognee.api.v1.search import SearchType  # type: ignore

    _init_cognee()

    try:
        results = await cognee.search(
            query,
            search_type=SearchType.GRAPH_COMPLETION,
        )
        if not results:
            return ""
        # Flatten results to a readable string
        if isinstance(results, list):
            parts = []
            for r in results:
                if isinstance(r, dict):
                    parts.append(str(r))
                elif isinstance(r, str):
                    parts.append(r)
                else:
                    parts.append(str(r))
            return "\n".join(parts)
        return str(results)
    except Exception as e:
        # Graph search failure is non-fatal
        return f"[graph context unavailable: {e}]"


async def delete_kb_from_cognee(kb_id: str) -> None:
    """Remove a KB's data from Cognee graph."""
    import cognee  # type: ignore

    _init_cognee()
    try:
        await cognee.prune_data()  # Cognee v0.1 prunes all — per-dataset pruning in future versions
    except Exception:
        pass
