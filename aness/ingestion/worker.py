"""ARQ background worker — handles ingestion jobs."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from arq import create_pool
from arq.connections import RedisSettings
from sqlalchemy import select, update

from aness.config import get_settings
from aness.db.models import Chunk as ChunkModel
from aness.db.models import IngestionJob
from aness.db.session import get_session_factory
from aness.ingestion.chunker import chunk_sections
from aness.ingestion.parser import parse_markdown
from aness.retrieval.embedder import get_embedder


async def ingest_job(ctx: dict, job_id: str, kb_id: str, file_paths: list[str]) -> dict:
    """
    ARQ task: parse → chunk → embed → store in pgvector → feed Cognee.

    Updates IngestionJob status throughout.
    """
    settings = get_settings()
    factory = get_session_factory()
    job_uuid = uuid.UUID(job_id)
    kb_uuid = uuid.UUID(kb_id)
    embedder = get_embedder(settings)

    async with factory() as db:
        # Mark job as running
        await db.execute(
            update(IngestionJob)
            .where(IngestionJob.id == job_uuid)
            .values(status="running", started_at=datetime.now(timezone.utc), total=len(file_paths))
        )
        await db.commit()

        all_chunk_texts: list[str] = []
        processed = 0
        error_msg = None

        try:
            for file_path in file_paths:
                path = Path(file_path)
                if not path.exists():
                    continue

                sections = parse_markdown(path, source_label=str(path.name))
                chunks = chunk_sections(
                    sections,
                    max_tokens=settings.chunking.max_tokens,
                    overlap_tokens=settings.chunking.overlap_tokens,
                )

                # Check existing hashes for incremental ingestion
                existing_hashes_result = await db.execute(
                    select(ChunkModel.content_hash).where(
                        ChunkModel.kb_id == kb_uuid,
                        ChunkModel.source_file == str(path.name),
                    )
                )
                existing_hashes = {row[0] for row in existing_hashes_result}

                new_chunks = [c for c in chunks if c.content_hash not in existing_hashes]

                for chunk in new_chunks:
                    embedding = await embedder.embed(chunk.content)
                    db_chunk = ChunkModel(
                        kb_id=kb_uuid,
                        source_file=chunk.source_file,
                        section_path=chunk.section_path,
                        content=chunk.content,
                        token_count=chunk.token_count,
                        content_hash=chunk.content_hash,
                        embedding=embedding,
                        chunk_metadata={
                            "heading_level": chunk.heading_level,
                            "chunk_index": chunk.chunk_index,
                            "is_code_block": chunk.is_code_block,
                            "is_table": chunk.is_table,
                        },
                    )
                    db.add(db_chunk)
                    all_chunk_texts.append(chunk.content)

                await db.commit()
                processed += 1

                await db.execute(
                    update(IngestionJob)
                    .where(IngestionJob.id == job_uuid)
                    .values(processed=processed)
                )
                await db.commit()

            # Feed chunks to Cognee graph after all files processed
            if all_chunk_texts and settings.cognee.enabled:
                try:
                    from aness.memory.cognee_client import ingest_to_cognee
                    await ingest_to_cognee(all_chunk_texts, kb_id)
                except Exception as e:
                    # Cognee failure is non-fatal — vector search still works
                    print(f"[worker] Cognee ingestion warning: {e}")

            await db.execute(
                update(IngestionJob)
                .where(IngestionJob.id == job_uuid)
                .values(status="done", finished_at=datetime.now(timezone.utc))
            )
            await db.commit()

        except Exception as exc:
            error_msg = str(exc)
            await db.execute(
                update(IngestionJob)
                .where(IngestionJob.id == job_uuid)
                .values(
                    status="failed",
                    error=error_msg,
                    finished_at=datetime.now(timezone.utc),
                )
            )
            await db.commit()
            raise

    return {"job_id": job_id, "processed": processed, "chunks_added": len(all_chunk_texts)}


async def startup(ctx: dict) -> None:
    pass


async def shutdown(ctx: dict) -> None:
    pass


class WorkerSettings:
    functions = [ingest_job]
    on_startup = startup
    on_shutdown = shutdown

    @classmethod
    def redis_settings(cls) -> RedisSettings:
        settings = get_settings()
        url = settings.redis_url
        # Parse redis://host:port
        url = url.replace("redis://", "")
        host, _, port_str = url.partition(":")
        port = int(port_str) if port_str else 6379
        return RedisSettings(host=host, port=port)


async def enqueue_ingest_job(kb_id: str, file_paths: list[str]) -> str:
    """Enqueue an ingestion job and return the job_id string."""
    import uuid as _uuid
    settings = get_settings()
    url = settings.redis_url.replace("redis://", "")
    host, _, port_str = url.partition(":")
    port = int(port_str) if port_str else 6379

    pool = await create_pool(RedisSettings(host=host, port=port))
    job_id = str(_uuid.uuid4())
    await pool.enqueue_job("ingest_job", job_id, kb_id, file_paths, _job_id=job_id)
    await pool.aclose()
    return job_id


def main() -> None:
    """Entry point for `aness-worker` CLI command."""
    import arq
    arq.run_worker(WorkerSettings)  # type: ignore[arg-type]
