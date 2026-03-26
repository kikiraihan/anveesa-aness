# Anveesa Aness — Project Plan & Architecture

> **Agentic RAG framework — Markdown knowledge bases + Cognee graph memory layer**

---

## 1. Executive Summary

**Anveesa Aness** is an open-source boilerplate/framework that turns Markdown files (API docs, rulebooks, internal wikis, etc.) into a queryable chatbot. It ingests `.md` files, chunks and embeds them into a PostgreSQL vector store (pgvector), and serves a chat API that retrieves relevant context before generating answers via a configurable LLM.

What makes it **agentic RAG** (not plain RAG) is the **Cognee graph memory layer**:
- Conversation history is managed as a knowledge graph — not a raw message stack — so context stays token-efficient as conversations grow
- Entity relationships extracted from the KB enable cross-document reasoning that vector similarity alone cannot do
- Each user session has isolated graph memory that persists across turns and auto-summarizes

The framework is designed to be:
- **Drop-in ready** — point it at a folder of `.md` files and get a chat API in minutes
- **Model-agnostic** — swap embedding and generation models via config
- **Cost-efficient** — routes simple queries to lightweight free models, complex ones to powerful models; Cognee reduces token usage by only injecting relevant graph subsets
- **Self-hosted** — no data leaves your infrastructure unless you choose a cloud LLM
- **Agentic** — Cognee's `GRAPH_COMPLETION` mode enables multi-hop reasoning across document entities

---

## 2. Problem Statement

Teams with large Markdown-based knowledge bases (API docs, internal rules, SOPs) struggle with:
- Slow, keyword-only search that misses semantic meaning
- Developers asking repetitive questions answered in docs
- No way to query across hundreds of `.md` files conversationally

**Anveesa Aness** solves this by converting static docs into a live, conversational knowledge agent.

---

## 3. Tech Stack

Arsitektur hybrid: **Go** sebagai primary service, **Python** sebagai AI computation service. Go call Python via gRPC untuk operasi AI; ingestion tetap async via Redis Queue.

### Go Service (primary)

| Layer | Technology | Reason |
|---|---|---|
| Language | Go 1.22+ | High performance, low latency, excellent concurrency |
| Web framework | Gin | Fast HTTP router, minimal overhead |
| gRPC client | google.golang.org/grpc | Panggil Python AI service — binary protocol, ~2–5ms overhead |
| DB queries | sqlc + pgx | Type-safe SQL codegen, async PostgreSQL |
| Migration | golang-migrate | Primary DB migrations — single source of truth |
| Cache | go-redis | Redis cache & publish ingestion jobs ke queue |
| Config | Viper | YAML + env var config |

### Python Service (AI computation)

| Layer | Technology | Reason |
|---|---|---|
| Language | Python 3.12+ | Best AI/ML ecosystem |
| gRPC server | grpcio + grpcio-tools | Serve AI endpoints (port 50051) |
| **Graph memory** | **Cognee** | **Entity extraction + knowledge graph + session memory — agentic RAG** |
| LLM interface | LiteLLM | Single unified API for 100+ LLMs |
| Embedding | LiteLLM | Provider-agnostic embedding (Google / OpenAI / OpenRouter) |
| Re-ranking | sentence-transformers | Cross-encoder rerank |
| Background jobs | ARQ (async Redis Queue) | Ingestion worker — consume jobs dari Redis |
| DB access | SQLAlchemy 2 (async) + asyncpg | Baca/tulis pgvector langsung dari Python |
| MD processing | `mistune` + custom chunker | Markdown-aware parsing |

### Shared Infrastructure

| Layer | Technology | Reason |
|---|---|---|
| Vector store | PostgreSQL + pgvector | Familiar, battle-tested, no extra infra |
| Cache + Queue | Redis | Cache (Go) + ingestion queue (Go publish, Python consume) |
| gRPC contract | Protocol Buffers (`proto/`) | Shared contracts, compile ke Go & Python |
| Containerization | Docker + Docker Compose | Single `docker compose up` |
| Optional UI | Vue 3 (Vite) | Simple chat interface |

---

## 4. Model Recommendations

### 4.1 Embedding Models

The embedding model converts text chunks and queries into vectors. Run **once at ingestion** and **once per query**. Semua provider harus cloud-based — tidak ada local model.

| Model | Provider | Dimensions | Cost | Recommended For |
|---|---|---|---|---|
| `text-embedding-004` | Google AI Studio | 768 | Free (generous tier) | **Default — best free option** |
| `text-embedding-3-small` | OpenAI | 1536 | $0.02/1M tokens | Highest quality, worth paying |
| `text-embedding-3-small` | OpenRouter | 1536 | ~$0.02/1M tokens | Single API key untuk semua provider |

**Default: `text-embedding-004` via Google AI Studio**
- Free tier yang sangat generous, 768-dim cukup untuk kualitas retrieval yang baik
- Fallback: `text-embedding-3-small` via OpenAI atau OpenRouter

---

### 4.2 Generation Models (LLM)

The generation model receives retrieved context + user query and produces the answer.

Anveesa Aness uses a **query complexity router** to automatically select the right model tier:

#### Tier 1 — Fast / Free (simple factual Q&A)
> Short questions, direct lookups, single-chunk answers

| Model | Provider | Cost | Context Window |
|---|---|---|---|
| `gemini-2.0-flash` | Google AI Studio | Free tier | 1M |
| `gemini-2.0-flash` | OpenRouter | ~$0.10/1M input | 1M |
| `gpt-4o-mini` | OpenAI / OpenRouter | $0.15/1M input | 128k |

**Default Tier 1: `gemini-2.0-flash` via Google AI Studio (free tier)**

---

#### Tier 2 — Balanced (multi-step reasoning, longer context)
> Multi-part questions, cross-referencing multiple doc sections

| Model | Provider | Cost | Context Window |
|---|---|---|---|
| `gemini-2.0-flash` | Google / OpenRouter | ~$0.10/1M input | 1M |
| `claude-haiku-4-5` | Anthropic / OpenRouter | $0.80/1M input | 200k |
| `gpt-4o-mini` | OpenAI / OpenRouter | $0.15/1M input | 128k |

**Default Tier 2: `gemini-2.0-flash` (best free-tier ceiling) or `claude-haiku-4-5` (best quality/cost)**

---

#### Tier 3 — High Quality (complex, ambiguous, synthesis tasks)
> Long explanations, conflicting information, code generation from docs

| Model | Provider | Cost | Context Window |
|---|---|---|---|
| `claude-sonnet-4-6` | Anthropic / OpenRouter | $3/1M input | 200k |
| `gpt-4o` | OpenAI / OpenRouter | $2.50/1M input | 128k |
| `gemini-2.5-pro` | Google / OpenRouter | $1.25/1M input | 1M |

**Default Tier 3: `claude-sonnet-4-6` — best reasoning quality for complex doc synthesis**

---

### 4.3 Query Complexity Router

The router classifies each query before sending to a model tier. It uses a lightweight heuristic + optional classifier:

```
Simple  → token count < 15 AND no multi-part connectors (and/or/compare/difference)
          AND high similarity score (>0.88) on retrieved chunk
          → Tier 1

Moderate → token count 15–50 OR multiple retrieved chunks needed
          → Tier 2

Complex  → token count > 50 OR low similarity score (<0.72) across chunks
          OR contains synthesis keywords (summarize/compare/explain why/how does)
          → Tier 3
```

This routing alone can reduce LLM costs by **60–80%** since most knowledge-base queries are simple factual lookups.

---

## 5. Core Components

### 5.0 Cognee Memory Layer (Agentic RAG Foundation)

Cognee sits **between retrieval and generation** as a graph-powered memory system. It adds two capabilities plain RAG lacks:

**A. Knowledge Graph (permanent memory)**

When a KB is ingested, chunks are also processed by Cognee's `cognify()` pipeline:
- Extracts named entities (API endpoints, concepts, rules, people, services)
- Detects relationships between entities across documents (subject → relation → object triplets)
- Stores a queryable graph (Kuzu, or Neo4j at scale) alongside the pgvector index

At query time, Cognee's `GRAPH_COMPLETION` mode:
1. Runs vector search to find candidate entities
2. Traverses the graph to expand context via relationships
3. Returns a subgraph of relevant entities — not raw chunks

This enables **multi-hop reasoning**: e.g., "What services depend on the auth module?" can traverse graph edges that vector similarity would miss.

**B. Session Memory (short-term conversation memory)**

Each conversation gets a `session_id`. Cognee tracks Q&A history per session automatically:
- Last 10 turns are injected as structured context — not as raw message strings
- As history grows, Cognee summarizes instead of appending — token count stays bounded
- Sessions are isolated per user/conversation, no cross-contamination

**Two-layer memory architecture:**

```
┌──────────────────────────────────────────────┐
│  Session Memory (short-term)                 │
│  → Cognee session per conversation_id        │
│  → Last N turns, auto-summarized             │
├──────────────────────────────────────────────┤
│  KB Memory (permanent)                       │
│  → pgvector: raw chunk similarity search     │
│  → Cognee graph: entity + relationship graph │
│    built from same chunks after ingestion    │
└──────────────────────────────────────────────┘
```

**Cognee API used:**

| API | When | Purpose |
|---|---|---|
| `cognee.add(chunks, dataset_name=kb_id)` | After ingestion | Feed chunks to Cognee |
| `cognee.cognify()` | After add() | Extract entities + build graph |
| `cognee.search(query, session_id, GRAPH_COMPLETION)` | At chat time | Graph-aware retrieval + session context |
| `cognee.prune_data()` | KB deletion | Remove graph data for that KB |

**Cognee default storage (zero extra infra needed):**
- Graph: Kuzu (file-based, embedded)
- Vector: LanceDB (file-based, embedded)
- Metadata: SQLite (file-based, embedded)
- Scales to Neo4j + PostgreSQL via config when needed

---

### 5.1 Ingestion Pipeline

Responsible for converting `.md` files into searchable vector chunks AND a queryable knowledge graph.

```
MD files → Parser → Semantic Chunker → Embedding Model → pgvector
                                     ↘ Cognee.add() → Cognee.cognify() → graph (Kuzu)
```

**Markdown Parser**
- Preserves document structure: headings (H1–H6), paragraphs, code blocks, tables, lists
- Extracts metadata: filename, section path, last modified date

**Semantic Chunker**
- Splits by heading hierarchy first (H1 → H2 → H3 → paragraph)
- Max chunk size: **512 tokens** (sweet spot for retrieval quality)
- Overlap: **64 tokens** between adjacent chunks (prevents context loss at boundaries)
- Code blocks are kept intact and never split mid-block
- Tables are kept as single chunks

**Metadata stored per chunk:**
```json
{
  "source_file": "docs/api/authentication.md",
  "section_path": "Authentication > OAuth2 > Token Refresh",
  "heading_level": 3,
  "chunk_index": 2,
  "token_count": 384,
  "last_modified": "2026-03-21T10:00:00Z"
}
```

---

### 5.2 Retrieval Pipeline

```
User query → Embed query → pgvector similarity search → Re-rank → Context assembly
                        ↘ Cognee.search(GRAPH_COMPLETION, session_id) → graph context + session history
                                                                       ↗
                                          Merge: vector chunks + graph context
```

**Similarity Search (pgvector)**
- Cosine similarity search on pgvector (IVFFlat index for large collections)
- Top-K: 5 chunks by default (configurable)
- Minimum similarity threshold: 0.65 (below = "not found in knowledge base")

**Graph Search (Cognee)**
- Runs in parallel with pgvector search
- `GRAPH_COMPLETION` mode: vector hint → graph traversal → entity subgraph
- Returns entities and relationships relevant to the query
- Injects session history (last N turns, token-bounded via Cognee summarization)
- Only used for Tier 2+ queries (Tier 1 uses pgvector only — latency priority)

**Re-ranking (optional)**
- Cross-encoder re-ranker (`ms-marco-MiniLM-L-6-v2`) scores retrieved chunks for relevance
- Reorders top-K before passing to LLM
- Only runs on Tier 2 and 3 queries (not worth the latency for simple lookups)

**Context Assembly**
- Merges pgvector chunks + Cognee graph context
- Deduplicates overlapping chunks
- Orders by section path to preserve document flow
- Injects metadata as XML-style tags for LLM context:
```
<source file="api/auth.md" section="OAuth2 > Token Refresh">
...chunk content...
</source>
<graph_context>
...entity relationships from Cognee...
</graph_context>
<session_history>
...summarized prior turns from Cognee session...
</session_history>
```

---

### 5.3 Generation Pipeline

```
Context + Query → Prompt Builder → Complexity Router → LLM → Response
```

**System Prompt Structure**
```
You are a helpful assistant for [knowledge base name].
Answer questions based ONLY on the provided context.
If the answer is not in the context, say so clearly.
Always cite the source section when referencing specific information.

Context:
{retrieved_chunks}
```

**Response includes:**
- Answer text
- Source citations (file + section)
- Confidence score (derived from similarity scores)
- Model used and tier

---

### 5.4 Knowledge Base Management

- **Multi-KB support** — one Anveesa Aness instance can serve multiple separate knowledge bases
- **Incremental ingestion** — only re-embeds changed files (hash-based change detection)
- **Namespace isolation** — each KB has its own pgvector namespace/table partition
- **REST API** for KB management: create, list, ingest, re-index, delete

---

## 6. API Design

### Knowledge Base Endpoints

```
POST   /api/kb                         Create a new knowledge base
GET    /api/kb                         List all knowledge bases
DELETE /api/kb/{kb_id}                 Delete a knowledge base

POST   /api/kb/{kb_id}/ingest          Trigger ingestion (upload files or specify path)
GET    /api/kb/{kb_id}/ingest/{job_id} Check ingestion job status
GET    /api/kb/{kb_id}/chunks          List all chunks (paginated)
DELETE /api/kb/{kb_id}/chunks          Re-index (clear and re-ingest)
```

### Chat Endpoints

```
POST   /api/kb/{kb_id}/chat            Send a message, get a response
GET    /api/kb/{kb_id}/chat/{conv_id}  Get conversation history
DELETE /api/kb/{kb_id}/chat/{conv_id}  Clear conversation

POST   /api/kb/{kb_id}/search         Raw semantic search (no generation)
```

### Admin Endpoints

```
GET    /api/health                     Health check
GET    /api/config                     Current model config (sanitized)
PUT    /api/config/models              Update model routing config
```

---

## 7. Configuration System

All model choices are driven by a single `config.yaml`, overridable via env vars:

```yaml
embedding:
  provider: google               # google | openai | openrouter
  model: text-embedding-004      # google default; openai: text-embedding-3-small
  # api_key: set via env var GOOGLE_API_KEY / OPENAI_API_KEY / OPENROUTER_API_KEY

generation:
  # Semua tier wajib pakai cloud provider — tidak ada local model
  # Untuk single API key semua model: set provider: openrouter
  tier1:
    provider: google             # Free tier via Google AI Studio
    model: gemini/gemini-2.0-flash
    max_tokens: 1024
  tier2:
    provider: google             # Atau: openrouter, anthropic
    model: gemini/gemini-2.0-flash
    max_tokens: 2048
  tier3:
    provider: anthropic          # Atau: openrouter dengan model yang sama
    model: claude-sonnet-4-6
    max_tokens: 4096

# OpenRouter alternative (satu API key untuk semua model):
# generation:
#   tier1:
#     provider: openrouter
#     model: openrouter/google/gemini-2.0-flash
#   tier2:
#     provider: openrouter
#     model: openrouter/anthropic/claude-haiku-4-5
#   tier3:
#     provider: openrouter
#     model: openrouter/anthropic/claude-sonnet-4-6

retrieval:
  top_k: 5
  min_similarity: 0.65
  rerank: true                   # Enable cross-encoder reranking for tier2+

chunking:
  max_tokens: 512
  overlap_tokens: 64

database:
  url: postgresql+asyncpg://user:pass@localhost:5432/aness

redis:
  url: redis://localhost:6379

cognee:
  # Graph memory layer — manages conversation history + entity graph
  enabled: true
  graph_store: kuzu                # kuzu (embedded, default) | neo4j (scale)
  vector_store: lancedb            # lancedb (embedded, default) | qdrant | pgvector
  metadata_store: sqlite           # sqlite (embedded, default) | postgres
  graph_data_path: ./.cognee_data  # local path for embedded stores
  search_mode: GRAPH_COMPLETION    # GRAPH_COMPLETION | RAG_COMPLETION | CHUNKS
  session_history_limit: 10        # max Q&A turns to include in context
  # For Tier 1 queries only pgvector is used (latency priority)
  # Cognee graph search runs on Tier 2+ queries only
  use_graph_for_tier: 2            # min tier to activate Cognee graph context

router:
  simple_token_threshold: 15
  complex_token_threshold: 50
  high_similarity_threshold: 0.88
  low_similarity_threshold: 0.72
```

---

## 8. Project Structure

```
anveesa-aness/
├── proto/                        # Shared gRPC contracts (compile ke Go & Python)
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
│   │   │   ├── queries/          # SQL query files (sqlc input)
│   │   │   └── migrations/       # golang-migrate SQL files ← primary migrations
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
│   ├── core/                     # Shared code antara gRPC server & ARQ worker
│   │   ├── embedder.py           # Embedding adapter (LiteLLM — Google/OpenAI/OpenRouter)
│   │   ├── reranker.py           # Cross-encoder reranker
│   │   ├── llm.py                # LiteLLM wrapper
│   │   └── memory/               # Cognee layer
│   │       ├── cognee_client.py  # Cognee init, config, KB namespace adapter
│   │       └── session_manager.py # Session CRUD — create, get history, clear
│   ├── ai_service/               # gRPC server (port 50051)
│   │   ├── server.py             # gRPC servicer implementation
│   │   └── gen/                  # Generated gRPC Python stubs (dari proto/)
│   ├── worker/                   # ARQ ingestion worker
│   │   ├── worker.py             # ARQ entry point
│   │   └── tasks/
│   │       ├── parser.py         # Markdown parser
│   │       ├── chunker.py        # Semantic chunker (512 tok, 64 overlap)
│   │       └── ingest.py         # Orchestrate: parse→chunk→embed→pgvector→cognee
│   ├── db/                       # SQLAlchemy models (baca/tulis pgvector langsung)
│   │   └── models.py
│   └── pyproject.toml
│
├── web/                          # Optional Vue 3 chat UI
│   ├── src/
│   │   ├── App.vue
│   │   ├── components/
│   │   │   ├── ChatWindow.vue
│   │   │   ├── MessageBubble.vue
│   │   │   └── SourceCitation.vue
│   │   └── composables/
│   │       └── useChat.js
│   └── package.json
├── docs/                         # Framework documentation
├── examples/                     # Example knowledge bases
│   ├── api-docs/                 # Example: API documentation KB
│   └── rulebook/                 # Example: Rule/policy KB
├── docker-compose.yml
├── Dockerfile.go                 # Go API image
├── Dockerfile.python             # Python AI service + worker image (same image, beda entrypoint)
└── README.md
```

---

## 9. Database Schema

```sql
-- Knowledge bases
CREATE TABLE knowledge_bases (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name        TEXT NOT NULL,
  description TEXT,
  created_at  TIMESTAMPTZ DEFAULT NOW()
);

-- Ingestion jobs
CREATE TABLE ingestion_jobs (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  kb_id       UUID REFERENCES knowledge_bases(id) ON DELETE CASCADE,
  status      TEXT NOT NULL,  -- pending | running | done | failed
  total       INT,
  processed   INT DEFAULT 0,
  error       TEXT,
  started_at  TIMESTAMPTZ,
  finished_at TIMESTAMPTZ,
  created_at  TIMESTAMPTZ DEFAULT NOW()
);

-- Vector chunks (one table per KB via row-level filtering, or partitioned)
CREATE TABLE chunks (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  kb_id         UUID REFERENCES knowledge_bases(id) ON DELETE CASCADE,
  source_file   TEXT NOT NULL,
  section_path  TEXT,
  content       TEXT NOT NULL,
  token_count   INT,
  content_hash  TEXT NOT NULL,    -- For change detection
  embedding     VECTOR(768),      -- Dimension matches embedding model
  metadata      JSONB,
  created_at    TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX ON chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
CREATE INDEX ON chunks (kb_id, content_hash);

-- Conversations
CREATE TABLE conversations (
  id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  kb_id     UUID REFERENCES knowledge_bases(id) ON DELETE CASCADE,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Messages
CREATE TABLE messages (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  conversation_id UUID REFERENCES conversations(id) ON DELETE CASCADE,
  role            TEXT NOT NULL,   -- user | assistant
  content         TEXT NOT NULL,
  sources         JSONB,           -- Retrieved chunk references
  model_used      TEXT,
  tier_used       INT,
  latency_ms      INT,
  created_at      TIMESTAMPTZ DEFAULT NOW()
);
```

---

## 10. Deployment

### Docker Compose (recommended)

```yaml
# docker-compose.yml
services:
  go-api:
    build:
      context: .
      dockerfile: Dockerfile.go
    ports: ["8000:8000"]
    environment:
      - DATABASE_URL=postgresql://aness:aness@db:5432/aness
      - REDIS_URL=redis://redis:6379
      - AI_SERVICE_ADDR=python-ai:50051
    depends_on: [db, redis, python-ai]

  python-ai:                       # gRPC AI service
    build:
      context: .
      dockerfile: Dockerfile.python
    command: python -m ai_service.server
    ports: ["50051:50051"]
    environment:
      - DATABASE_URL=postgresql+asyncpg://aness:aness@db:5432/aness
      - REDIS_URL=redis://redis:6379
    depends_on: [db, redis]

  python-worker:                   # ARQ ingestion worker
    build:
      context: .
      dockerfile: Dockerfile.python
    command: python -m worker.worker
    environment:
      - DATABASE_URL=postgresql+asyncpg://aness:aness@db:5432/aness
      - REDIS_URL=redis://redis:6379
    depends_on: [db, redis]

  db:
    image: pgvector/pgvector:pg17
    environment:
      POSTGRES_DB: aness
      POSTGRES_USER: aness
      POSTGRES_PASSWORD: aness
    volumes: [pgdata:/var/lib/postgresql/data]

  redis:
    image: redis:7-alpine

volumes:
  pgdata:
  cognee-data:                     # Kuzu + LanceDB + SQLite (Cognee embedded stores)
```

---

## 11. Roadmap

### v0.1 — Core (MVP)
- [ ] Proto contract: `ai_service.proto` (Embed, Rerank, CogneeSearch, Generate, SaveSession)
- [ ] Python gRPC server (`python/ai_service/server.py`) — Embed + Generate endpoints
- [ ] Python ARQ worker: Markdown ingestion pipeline (parse → chunk → embed → pgvector → cognee)
- [ ] Cognee memory layer setup (`python/core/memory/`)
- [ ] Go API server (Gin): KB CRUD + Chat endpoints
- [ ] Go DB layer: sqlc + golang-migrate (primary migrations)
- [ ] Go gRPC client: panggil Python AI service
- [ ] Go: publish ingestion jobs ke Redis queue
- [ ] Basic chat flow: Go → gRPC Embed → pgvector search → gRPC Generate → response
- [ ] Config system (Go: Viper YAML, Python: env vars)
- [ ] Docker Compose: go-api + python-ai + python-worker + db + redis

### v0.2 — Quality
- [ ] gRPC Rerank endpoint + Cross-encoder re-ranking (Tier 2+)
- [ ] gRPC CogneeSearch: `GRAPH_COMPLETION` mode (graph context + session history)
- [ ] gRPC SaveSession: simpan Q&A ke Cognee session setelah response
- [ ] Go: query complexity router (Tier 1/2/3) — logic di Go
- [ ] Go: parallel gRPC calls (Rerank + CogneeSearch dijalankan bersamaan)
- [ ] Merged context: pgvector chunks + Cognee graph context + session history
- [ ] Source citations dalam response
- [ ] Incremental re-ingestion (hash-based) + incremental Cognee graph update

### v0.3 — Management
- [ ] Multi-KB support (Cognee namespace isolation per KB)
- [ ] Ingestion job tracking API (Go: status endpoint)
- [ ] Admin config API (hot-swap models via Go API)
- [ ] Basic Vue 3 chat UI

### v0.4 — Advanced
- [ ] Hybrid search (BM25 + vector + graph — triple hybrid)
- [ ] Cognee `memify()` — background graph optimization
- [ ] Query rewriting (HyDE — hypothetical document embeddings)
- [ ] Structured output mode (returns JSON from docs)
- [ ] Webhook on ingestion complete

### v1.0 — Production
- [ ] Auth (API keys — Go middleware)
- [ ] Rate limiting (Go)
- [ ] Usage metrics & cost tracking
- [ ] Full documentation & examples
- [ ] Optional: swap Cognee embedded stores → Neo4j + Qdrant for large-scale
