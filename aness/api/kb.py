"""Knowledge base CRUD and ingestion endpoints."""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aness.config import Settings, get_settings
from aness.db.models import Chunk, IngestionJob, KnowledgeBase
from aness.db.session import get_db

router = APIRouter(prefix="/api/kb", tags=["knowledge-base"])

UPLOAD_DIR = Path("/tmp/aness_uploads")


# --- Schemas ---

class KBCreate(BaseModel):
    name: str
    description: str | None = None


class KBOut(BaseModel):
    id: str
    name: str
    description: str | None
    created_at: str

    @classmethod
    def from_orm(cls, kb: KnowledgeBase) -> "KBOut":
        return cls(
            id=str(kb.id),
            name=kb.name,
            description=kb.description,
            created_at=kb.created_at.isoformat(),
        )


class JobOut(BaseModel):
    id: str
    kb_id: str
    status: str
    total: int | None
    processed: int
    error: str | None
    created_at: str

    @classmethod
    def from_orm(cls, job: IngestionJob) -> "JobOut":
        return cls(
            id=str(job.id),
            kb_id=str(job.kb_id),
            status=job.status,
            total=job.total,
            processed=job.processed,
            error=job.error,
            created_at=job.created_at.isoformat(),
        )


class ChunkOut(BaseModel):
    id: str
    source_file: str
    section_path: str | None
    token_count: int | None
    content_hash: str


# --- Endpoints ---

@router.post("", response_model=KBOut, status_code=201)
async def create_kb(
    body: KBCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    kb = KnowledgeBase(name=body.name, description=body.description)
    db.add(kb)
    await db.flush()
    await db.refresh(kb)
    return KBOut.from_orm(kb)


@router.get("", response_model=list[KBOut])
async def list_kbs(db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(KnowledgeBase).order_by(KnowledgeBase.created_at.desc()))
    return [KBOut.from_orm(kb) for kb in result.scalars()]


@router.delete("/{kb_id}", status_code=204)
async def delete_kb(kb_id: str, db: Annotated[AsyncSession, Depends(get_db)]):
    kb = await _get_kb_or_404(db, kb_id)
    await db.delete(kb)


@router.post("/{kb_id}/ingest", response_model=JobOut, status_code=202)
async def trigger_ingest(
    kb_id: str,
    files: list[UploadFile],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    kb = await _get_kb_or_404(db, kb_id)
    kb_uuid = uuid.UUID(kb_id)

    # Save uploaded files
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    file_paths: list[str] = []
    for upload in files:
        dest = UPLOAD_DIR / f"{kb_id}_{upload.filename}"
        content = await upload.read()
        dest.write_bytes(content)
        file_paths.append(str(dest))

    # Create job record
    job = IngestionJob(kb_id=kb_uuid, status="pending", total=len(file_paths))
    db.add(job)
    await db.flush()
    await db.refresh(job)
    job_id = str(job.id)
    # Commit first so the worker can see the job row as soon as it picks up the task
    await db.commit()

    # Enqueue background task
    from aness.ingestion.worker import enqueue_ingest_job
    await enqueue_ingest_job(job_id, kb_id, file_paths)

    return JobOut.from_orm(job)


@router.get("/{kb_id}/ingest/{job_id}", response_model=JobOut)
async def get_job_status(
    kb_id: str,
    job_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await _get_kb_or_404(db, kb_id)
    job = await db.get(IngestionJob, uuid.UUID(job_id))
    if not job or str(job.kb_id) != kb_id:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobOut.from_orm(job)


@router.get("/{kb_id}/chunks", response_model=list[ChunkOut])
async def list_chunks(
    kb_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    offset: int = 0,
    limit: int = 50,
):
    await _get_kb_or_404(db, kb_id)
    kb_uuid = uuid.UUID(kb_id)
    result = await db.execute(
        select(Chunk)
        .where(Chunk.kb_id == kb_uuid)
        .order_by(Chunk.created_at)
        .offset(offset)
        .limit(limit)
    )
    chunks = result.scalars().all()
    return [
        ChunkOut(
            id=str(c.id),
            source_file=c.source_file,
            section_path=c.section_path,
            token_count=c.token_count,
            content_hash=c.content_hash,
        )
        for c in chunks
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
