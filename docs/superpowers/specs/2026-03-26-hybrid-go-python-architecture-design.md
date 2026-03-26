# Hybrid Go + Python Architecture — Design Spec

**Date:** 2026-03-26
**Project:** Anveesa Aness — Agentic RAG Framework
**Status:** Approved

---

## 1. Summary

Shift dari full-Python (FastAPI) ke arsitektur hybrid:
- **Go** sebagai primary service — HTTP API, business logic, DB management, caching
- **Python** sebagai AI computation service — embedding, reranking, Cognee graph memory, LLM generation
- **Komunikasi:** gRPC (sync, latency-sensitive) + Redis Queue (async ingestion)
- **Monorepo** dengan dua folder utama: `go/` dan `python/`

---

## 2. Tech Stack

### Go Service (`go/`)

| Layer | Library | Tugas |
|---|---|---|
| Web framework | Gin | HTTP API endpoints |
| gRPC client | google.golang.org/grpc | Panggil Python AI service |
| DB queries | sqlc + pgx | Query PostgreSQL langsung |
| Migration | golang-migrate | Primary DB migrations |
| Cache | go-redis | Redis cache & publish ingestion jobs |
| Config | Viper | YAML + env var config |

### Python Service (`python/`)

| Layer | Library | Tugas |
|---|---|---|
| gRPC server | grpcio + grpcio-tools | Serve AI endpoints (port 50051) |
| Embedding | LiteLLM / Ollama | Text → vector |
| Re-ranking | sentence-transformers | Cross-encoder rerank |
| Graph memory | Cognee | Knowledge graph + session memory |
| LLM generation | LiteLLM | Multi-provider LLM calls |
| Background worker | ARQ | Consume ingestion jobs dari Redis |
| DB access | SQLAlchemy async + asyncpg | Baca/tulis pgvector chunks langsung |

---

## 3. Project Structure

```
anveesa-aness/
├── proto/                        # Shared gRPC contracts
│   └── ai_service.proto          # Embed, Rerank, CogneeSearch, Generate, SaveSession RPCs
│
├── go/                           # Go primary service
│   ├── cmd/
│   │   └── api/
│   │       └── main.go
│   ├── internal/
│   │   ├── api/                  # Gin HTTP handlers
│   │   │   ├── kb.go             # Knowledge base CRUD
│   │   │   ├── chat.go           # Chat endpoints
│   │   │   └── admin.go          # Config & health
│   │   ├── db/                   # sqlc generated queries + pgx pool
│   │   │   ├── queries/
│   │   │   └── migrations/       # golang-migrate SQL files (primary migrations)
│   │   ├── ai/                   # gRPC client wrapper
│   │   │   └── client.go         # Panggil Python AI service
│   │   ├── cache/                # Redis client (go-redis)
│   │   ├── queue/                # Publish ingestion jobs ke Redis
│   │   └── config/               # Viper config loader
│   ├── gen/                      # Generated gRPC Go stubs (dari proto/)
│   ├── config.yaml
│   └── go.mod
│
├── python/                       # Python AI service
│   ├── core/                     # Shared code antara gRPC server & worker
│   │   ├── embedder.py           # Embedding adapter (LiteLLM/Ollama)
│   │   ├── reranker.py           # Cross-encoder reranker
│   │   ├── llm.py                # LiteLLM wrapper
│   │   └── memory/               # Cognee layer
│   │       ├── cognee_client.py
│   │       └── session_manager.py
│   ├── ai_service/               # gRPC server (port 50051)
│   │   ├── server.py             # gRPC servicer implementation
│   │   └── gen/                  # Generated gRPC Python stubs (dari proto/)
│   ├── worker/                   # ARQ ingestion worker
│   │   ├── worker.py             # ARQ entry point
│   │   └── tasks/
│   │       ├── parser.py         # Markdown parser
│   │       ├── chunker.py        # Semantic chunker
│   │       └── ingest.py         # Orchestrate: parse→chunk→embed→pgvector→cognee
│   ├── db/                       # SQLAlchemy models (baca/tulis pgvector)
│   │   └── models.py
│   └── pyproject.toml
│
├── web/                          # Optional Vue 3 UI
├── docker-compose.yml
├── Dockerfile.go
├── Dockerfile.python
└── PLAN.md
```

---

## 4. gRPC Contract

```protobuf
service AIService {
  rpc Embed          (EmbedRequest)         returns (EmbedResponse);
  rpc Rerank         (RerankRequest)        returns (RerankResponse);
  rpc CogneeSearch   (CogneeSearchRequest)  returns (CogneeSearchResponse);
  rpc Generate       (GenerateRequest)      returns (GenerateResponse);
  rpc SaveSession    (SaveSessionRequest)   returns (SaveSessionResponse);
}
```

| RPC | Dipanggil saat | Return |
|---|---|---|
| `Embed` | Setiap query & ingestion | vector [768-dim] |
| `Rerank` | Tier 2+ query | chunks diurutkan ulang |
| `CogneeSearch` | Tier 2+ query | graph context + session history |
| `Generate` | Setiap query (semua tier) | answer text + usage |
| `SaveSession` | Setelah response dikirim ke client | ack |

---

## 5. Communication Flow

### Chat Request

```
Client
  → Go API (Gin :8000)
  → Go: check Redis cache → hit? return immediately
  → Go: sqlc query PostgreSQL (get KB metadata)
  → Go gRPC → Python: Embed(query) → vector
  → Go: pgvector similarity search (sqlc + pgx)
  → Go: classify complexity (Tier 1/2/3) — logic di Go
  → if Tier 2+:
        Go gRPC → Python: Rerank(query, chunks)        [parallel]
        Go gRPC → Python: CogneeSearch(query, session_id)  [parallel]
  → Go: merge context (chunks + graph context + session history)
  → Go gRPC → Python: Generate(prompt, merged_context, tier_model)
  → Go: save message ke PostgreSQL (sqlc)
  → Go gRPC → Python: SaveSession(session_id, query, answer)
  → Go: store ke Redis cache (TTL: 1h)
  → Go → Client: { answer, sources, model, tier, latency_ms }
```

### Ingestion

```
Client → Go API: POST /kb/{id}/ingest
  → Go: create ingestion_job record (sqlc)
  → Go: RPUSH ke Redis queue "ingestion_jobs"
  → Go → Client: { job_id }  ← langsung return, async

Python ARQ Worker (listening Redis):
  → consume job
  → parser.py: parse .md files
  → chunker.py: split chunks (512 tok, 64 overlap)
  → hash check: skip unchanged chunks
  → embedder.py (via core/): embed new chunks
  → SQLAlchemy: INSERT ke pgvector (langsung ke DB)
  → cognee.add() + cognee.cognify() → Kuzu graph
  → SQLAlchemy: UPDATE ingestion_job status = done
```

---

## 6. Cognee: Dua Peran

**A. Session Memory (conversation context)**
- Setiap conversation punya `session_id`
- Setelah response dikirim, Go call `SaveSession` → Python simpan Q&A ke Cognee
- Query berikutnya: `CogneeSearch` inject history percakapan (auto-summarized, token-bounded)

**B. Knowledge Graph (dari KB docs)**
- Saat ingestion: `cognee.add()` + `cognee.cognify()` extract entities & relationships
- Saat query (Tier 2+): `CogneeSearch` traverse graph → return graph context + session history dalam satu call

Storage Cognee (embedded, tidak perlu container tambahan):
- Graph: Kuzu (file-based)
- Vector: LanceDB (file-based)
- Metadata: SQLite (file-based)

---

## 7. Database Ownership

| Resource | Primary Owner | Secondary Access |
|---|---|---|
| PostgreSQL schema | Go (golang-migrate) | Python baca/tulis via SQLAlchemy |
| pgvector chunks | Python worker (write), Go (read metadata) | — |
| Redis cache | Go | — |
| Redis queue | Go (publish) | Python ARQ (consume) |
| Kuzu graph | Python (Cognee) | — |
| LanceDB | Python (Cognee) | — |

---

## 8. Docker Compose Services

| Service | Image | Port |
|---|---|---|
| `go-api` | Dockerfile.go | 8000 |
| `python-ai` | Dockerfile.python | 50051 (gRPC) |
| `python-worker` | Dockerfile.python | — |
| `postgres` | pgvector/pgvector:pg17 | 5432 |
| `redis` | redis:7-alpine | 6379 |
| `ollama` (optional) | ollama/ollama | 11434 |
| `web` (optional) | node:22-alpine | 3000 |

`python-ai` dan `python-worker` pakai image yang sama, beda entry point (`server.py` vs `worker.py`).
