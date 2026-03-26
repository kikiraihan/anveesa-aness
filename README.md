# Anveesa Aness

**Agentic RAG framework** — turn Markdown knowledge bases into a queryable chat API with graph memory.

## Features

- **Drop-in ready** — point at a folder of `.md` files, get a chat API in minutes
- **Agentic RAG** — Cognee graph memory layer for cross-document entity reasoning
- **3-tier LLM routing** — routes simple queries to free models, complex ones to powerful models (60–80% cost savings)
- **Model-agnostic** — swap embedding and LLM providers via `config.yaml`
- **Self-hosted** — full Docker Compose setup with Ollama for local LLMs

## Quickstart

### 1. Start services

```bash
cp .env.example .env
# Edit .env with your API keys (or leave defaults for Ollama)
docker compose up -d
```

### 2. Run database migrations

```bash
docker compose exec api alembic upgrade head
```

### 3. Create a knowledge base

```bash
curl -X POST http://localhost:8000/api/kb \
  -H "Content-Type: application/json" \
  -d '{"name": "My Docs", "description": "Internal documentation"}'
# Returns: {"id": "<kb_id>", ...}
```

### 4. Ingest Markdown files

```bash
curl -X POST http://localhost:8000/api/kb/<kb_id>/ingest \
  -F "files=@docs/api.md" \
  -F "files=@docs/guide.md"
# Returns: {"id": "<job_id>", "status": "pending", ...}
```

### 5. Check ingestion status

```bash
curl http://localhost:8000/api/kb/<kb_id>/ingest/<job_id>
# Returns: {"status": "done", "processed": 2, ...}
```

### 6. Chat

```bash
curl -X POST http://localhost:8000/api/kb/<kb_id>/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "How does authentication work?"}'
```

### 7. Semantic search (no generation)

```bash
curl -X POST http://localhost:8000/api/kb/<kb_id>/search \
  -H "Content-Type: application/json" \
  -d '{"query": "OAuth2 token refresh", "top_k": 5}'
```

## Configuration

All settings live in `config.yaml`. Override any value via environment variables using `__` as a nested delimiter:

```bash
EMBEDDING__PROVIDER=openai
EMBEDDING__MODEL=text-embedding-3-small
GENERATION__TIER3__MODEL=claude-sonnet-4-6
```

### Embedding Models

| Provider | Model | Cost |
|----------|-------|------|
| `ollama` (default) | `nomic-embed-text` | Free (local) |
| `openai` | `text-embedding-3-small` | $0.02/1M tokens |
| `google` | `text-embedding-004` | Free tier |
| `huggingface` | `all-MiniLM-L6-v2` | Free (local) |

### LLM Tiers

| Tier | When | Default Model |
|------|------|---------------|
| Tier 1 | Simple lookups (< 15 tokens) | `gemma3:12b` via Ollama |
| Tier 2 | Moderate reasoning | `gemini-2.0-flash` via Google |
| Tier 3 | Complex synthesis | `claude-sonnet-4-6` via Anthropic |

## API Reference

### Knowledge Bases
```
POST   /api/kb                         Create KB
GET    /api/kb                         List KBs
DELETE /api/kb/{kb_id}                 Delete KB
POST   /api/kb/{kb_id}/ingest          Ingest files
GET    /api/kb/{kb_id}/ingest/{job_id} Check job status
GET    /api/kb/{kb_id}/chunks          List chunks
```

### Chat
```
POST   /api/kb/{kb_id}/chat            Send message
GET    /api/kb/{kb_id}/chat/{conv_id}  Get conversation history
DELETE /api/kb/{kb_id}/chat/{conv_id}  Clear conversation
POST   /api/kb/{kb_id}/search          Semantic search
```

### Admin
```
GET    /api/health    Health check
GET    /api/config    Current config
```

Interactive docs: http://localhost:8000/docs

## Project Structure

```
aness/
├── api/           # FastAPI routers
├── ingestion/     # Markdown parser, chunker, ARQ worker
├── retrieval/     # Embedder, pgvector search
├── memory/        # Cognee graph memory layer
├── generation/    # Query router, prompt builder, LiteLLM wrapper
├── db/            # SQLAlchemy models, Alembic migrations
└── main.py        # FastAPI app entry
```

## Tech Stack

Python 3.12 · FastAPI · PostgreSQL + pgvector · Cognee · LiteLLM · ARQ · Redis · Docker
