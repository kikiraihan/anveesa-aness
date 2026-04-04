# Anveesa Aness

**Agentic RAG framework** — turn Markdown knowledge bases into a queryable chat API with graph memory.

> All LLM and embedding calls are made via cloud API keys. No local model hosting required.

## Prerequisites

- Docker + Docker Compose
- API keys (see below)

## API Keys

| Key | Required For |
|-----|-------------|
| `OPENAI_API_KEY` | Embedding (default) |
| `OPENROUTER_API_KEY` | Tier 1 + Tier 2 generation |
| `ANTHROPIC_API_KEY` | Tier 3 generation |
| `GOOGLE_API_KEY` | Embedding (alt, free) |

## Quickstart

### 1. Configure environment

```bash
cp .env.example .env
# Fill in your API keys
```

### 2. Start services

```bash
docker compose up -d
```

### 3. Run database migrations

```bash
docker compose exec api alembic upgrade head
```

### 4. Create a knowledge base

```bash
curl -X POST http://localhost:8000/api/kb \
  -H "Content-Type: application/json" \
  -d '{"name": "My Docs", "description": "Internal documentation"}'
# Returns: {"id": "<kb_id>", ...}
```

### 5. Ingest Markdown files

```bash
curl -X POST http://localhost:8000/api/kb/<kb_id>/ingest \
  -F "files=@docs/api.md" \
  -F "files=@docs/guide.md"
# Returns: {"id": "<job_id>", "status": "pending", ...}
```

### 6. Check ingestion status

```bash
curl http://localhost:8000/api/kb/<kb_id>/ingest/<job_id>
```

### 7. Chat

```bash
curl -X POST http://localhost:8000/api/kb/<kb_id>/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "How does authentication work?"}'
```

### 8. Semantic search (no generation)

```bash
curl -X POST http://localhost:8000/api/kb/<kb_id>/search \
  -H "Content-Type: application/json" \
  -d '{"query": "OAuth2 token refresh", "top_k": 5}'
```

## Configuration

All settings live in `config.yaml`. Override any value via environment variables using `__` as a nested delimiter:

```bash
EMBEDDING__PROVIDER=google
EMBEDDING__MODEL=text-embedding-004
GENERATION__TIER3__MODEL=gpt-4o
```

Default model stack:
- **Embedding**: `text-embedding-3-small` (OpenAI)
- **Tier 1** (simple queries): `google/gemma-3-12b-it:free` via OpenRouter — free
- **Tier 2** (moderate): `google/gemini-2.0-flash-001` via OpenRouter
- **Tier 3** (complex): `claude-sonnet-4-6` via Anthropic

## API Reference

```
POST   /api/kb                         Create KB
GET    /api/kb                         List KBs
DELETE /api/kb/{kb_id}                 Delete KB
POST   /api/kb/{kb_id}/ingest          Ingest files
GET    /api/kb/{kb_id}/ingest/{job_id} Check job status
GET    /api/kb/{kb_id}/chunks          List chunks

POST   /api/kb/{kb_id}/chat            Send message
GET    /api/kb/{kb_id}/chat/{conv_id}  Get conversation history
DELETE /api/kb/{kb_id}/chat/{conv_id}  Clear conversation
POST   /api/kb/{kb_id}/search          Semantic search

GET    /api/health    Health check
GET    /api/config    Current config
```

Interactive docs: http://localhost:8000/docs

## Further Reading

See the [`blueprint/`](blueprint/) folder for detailed documentation:

- [PLAN.md](blueprint/PLAN.md) — Full architecture & technical plan
- [ARCHITECTURE.md](blueprint/ARCHITECTURE.md) — System diagrams (Mermaid)
- [MODELS.md](blueprint/MODELS.md) — Model options, costs, and swapping guide
- [SUMMARY.md](blueprint/SUMMARY.md) — Project overview & design decisions
