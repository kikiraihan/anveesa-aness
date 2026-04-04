# Anveesa Aness — Project Plan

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
- **Model-agnostic** — swap embedding and generation models via `config.yaml`
- **Cost-efficient** — routes simple queries to free/cheap models, complex ones to powerful models; Cognee reduces token usage by only injecting relevant graph subsets
- **Agentic** — Cognee's `GRAPH_COMPLETION` mode enables multi-hop reasoning across document entities

All LLM and embedding calls are made via cloud API keys — no local model hosting required.

---

## 2. Problem Statement

Teams with large Markdown-based knowledge bases (API docs, internal rules, SOPs) struggle with:
- Slow, keyword-only search that misses semantic meaning
- Developers asking repetitive questions answered in docs
- No way to query across hundreds of `.md` files conversationally

**Anveesa Aness** solves this by converting static docs into a live, conversational knowledge agent.

---

## 3. Tech Stack

| Layer | Technology | Reason |
|---|---|---|
| Language | Python 3.12+ | Best AI/ML ecosystem |
| Web framework | FastAPI | Async, fast, auto-generates OpenAPI docs |
| Vector store | PostgreSQL + pgvector | Familiar, battle-tested, no extra infra |
| ORM | SQLAlchemy 2 (async) + asyncpg | Async-native, works well with pgvector |
| **Graph memory** | **Cognee** | **Entity extraction + knowledge graph + session memory** |
| LLM interface | LiteLLM | Single unified API for 100+ LLMs |
| Embedding interface | OpenAI / Google (via API) | Provider-agnostic via adapter pattern |
| MD processing | `mistune` + custom chunker | Markdown-aware parsing, preserves heading hierarchy |
| Background jobs | ARQ (async Redis Queue) | Lightweight async job queue for ingestion tasks |
| Cache | Redis | Caches frequent query embeddings and responses |
| Config | Pydantic Settings + YAML | Type-safe config, supports env var overrides |
| Containerization | Docker + Docker Compose | Single `docker compose up` to run everything |
| Optional UI | Vue 3 (Vite) | Simple chat interface |

---

## 4. Model Stack

All models are accessed via cloud API keys. See [MODELS.md](MODELS.md) for full details.

### 4.1 Embedding Models

| Model | Provider | API Key Needed | Dimensions | Cost |
|---|---|---|---|---|
| `text-embedding-3-small` | OpenAI | `OPENAI_API_KEY` | 1536 | $0.02/1M tokens |
| `text-embedding-004` | Google | `GOOGLE_API_KEY` | 768 | Free tier |

**Default: `text-embedding-3-small` (OpenAI)**

---

### 4.2 Generation Models — 3-Tier Routing

| Tier | When | Default Model | Provider | API Key |
|---|---|---|---|---|
| Tier 1 — Simple | < 15 tokens, single chunk, similarity > 0.88 | `google/gemma-3-12b-it:free` | OpenRouter | `OPENROUTER_API_KEY` |
| Tier 2 — Balanced | 15–50 tokens, multi-chunk | `google/gemini-2.0-flash-001` | OpenRouter | `OPENROUTER_API_KEY` |
| Tier 3 — Complex | > 50 tokens, synthesis, low similarity | `claude-sonnet-4-6` | Anthropic | `ANTHROPIC_API_KEY` |

**OpenRouter** is used for Tier 1 and Tier 2 — it provides access to many models (including free-tier Google models) under a single API key. Tier 3 goes directly to Anthropic for best reasoning quality.

### 4.3 Query Complexity Router

```
Simple  → token count < 15 AND no multi-part connectors
          AND high similarity score (>0.88) → Tier 1

Moderate → token count 15–50 OR multiple retrieved chunks → Tier 2

Complex  → token count > 50 OR low similarity score (<0.72)
          OR synthesis keywords (summarize/compare/explain why/how does) → Tier 3
```

Routing reduces LLM costs by **60–80%** since most KB queries are simple factual lookups.

---

## 5. Core Components

### 5.0 Cognee Memory Layer (Agentic RAG Foundation)

Cognee sits **between retrieval and generation** as a graph-powered memory system.

**A. Knowledge Graph (permanent memory)**

When a KB is ingested, chunks are also processed by Cognee's `cognify()` pipeline:
- Extracts named entities (API endpoints, concepts, rules, people, services)
- Detects relationships between entities across documents
- Stores a queryable graph (Kuzu, or Neo4j at scale)

At query time, Cognee's `GRAPH_COMPLETION` mode:
1. Runs vector search to find candidate entities
2. Traverses the graph to expand context via relationships
3. Returns a subgraph of relevant entities — not raw chunks

**B. Session Memory (short-term conversation memory)**

Each conversation gets a `session_id`. Cognee tracks Q&A history per session:
- Last 10 turns are injected as structured context
- As history grows, Cognee summarizes instead of appending — token count stays bounded
- Sessions are isolated per conversation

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

---

### 5.1 Ingestion Pipeline

```
MD files → Parser → Semantic Chunker → Embedding Model (API) → pgvector
                                     ↘ Cognee.add() → Cognee.cognify() → graph (Kuzu)
```

**Semantic Chunker:**
- Splits by heading hierarchy (H1 → H2 → H3 → paragraph)
- Max chunk size: **512 tokens**, overlap: **64 tokens**
- Code blocks and tables kept intact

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
User query → Embed (API) → pgvector similarity → Rerank (Tier 2+)
                        ↘ Cognee.search(GRAPH_COMPLETION, session_id)
                              → merge contexts → complexity router → LLM
```

- Cosine similarity, top-K=5, min threshold 0.65
- Cross-encoder re-ranking (`ms-marco-MiniLM-L-6-v2`) for Tier 2+ only
- Cognee graph search runs in parallel with pgvector for Tier 2+

---

### 5.3 Generation Pipeline

Context assembly injects metadata as XML-style tags:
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

Response includes: answer text, source citations, confidence score, model used, tier used.

---

## 6. API Design

```
POST   /api/kb                         Create a new knowledge base
GET    /api/kb                         List all knowledge bases
DELETE /api/kb/{kb_id}                 Delete a knowledge base

POST   /api/kb/{kb_id}/ingest          Trigger ingestion (upload files or specify path)
GET    /api/kb/{kb_id}/ingest/{job_id} Check ingestion job status
GET    /api/kb/{kb_id}/chunks          List all chunks (paginated)
DELETE /api/kb/{kb_id}/chunks          Re-index (clear and re-ingest)

POST   /api/kb/{kb_id}/chat            Send a message, get a response
GET    /api/kb/{kb_id}/chat/{conv_id}  Get conversation history
DELETE /api/kb/{kb_id}/chat/{conv_id}  Clear conversation

POST   /api/kb/{kb_id}/search         Raw semantic search (no generation)

GET    /api/health                     Health check
GET    /api/config                     Current model config (sanitized)
PUT    /api/config/models              Update model routing config
```

---

## 7. Configuration

See `config.yaml` in the project root. Key sections:

```yaml
embedding:
  provider: openai               # openai | google
  model: text-embedding-3-small

generation:
  tier1:
    provider: openrouter
    model: google/gemma-3-12b-it:free
  tier2:
    provider: openrouter
    model: google/gemini-2.0-flash-001
  tier3:
    provider: anthropic
    model: claude-sonnet-4-6

cognee:
  enabled: true
  graph_store: kuzu
  vector_store: lancedb
  use_graph_for_tier: 2
```

Override via environment variables using `__` as delimiter:
```bash
EMBEDDING__MODEL=text-embedding-004
GENERATION__TIER3__MODEL=gpt-4o
```

---

## 8. Project Structure

```
anveesa-aness/
├── aness/
│   ├── api/            # FastAPI routers (kb, chat, admin)
│   ├── ingestion/      # parser, chunker, ARQ worker
│   ├── retrieval/      # embedder, pgvector search, reranker
│   ├── memory/         # Cognee layer: cognee_client.py, session_manager.py
│   ├── generation/     # complexity router, prompt builder, LiteLLM wrapper
│   ├── db/             # SQLAlchemy models + Alembic migrations
│   └── main.py
├── blueprint/          # Architecture docs
├── web/                # Vue 3 chat UI (optional)
├── examples/           # Sample knowledge bases
├── config.yaml
├── docker-compose.yml
└── README.md
```

---

## 9. Database Schema

```sql
CREATE TABLE knowledge_bases (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  description TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE ingestion_jobs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  kb_id UUID REFERENCES knowledge_bases(id) ON DELETE CASCADE,
  status TEXT NOT NULL,  -- pending | running | done | failed
  total INT,
  processed INT DEFAULT 0,
  error TEXT,
  started_at TIMESTAMPTZ,
  finished_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE chunks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  kb_id UUID REFERENCES knowledge_bases(id) ON DELETE CASCADE,
  source_file TEXT NOT NULL,
  section_path TEXT,
  content TEXT NOT NULL,
  token_count INT,
  content_hash TEXT NOT NULL,
  embedding VECTOR(1536),   -- 768 if using Google embedding
  metadata JSONB,
  created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX ON chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
CREATE INDEX ON chunks (kb_id, content_hash);

CREATE TABLE conversations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  kb_id UUID REFERENCES knowledge_bases(id) ON DELETE CASCADE,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE messages (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  conversation_id UUID REFERENCES conversations(id) ON DELETE CASCADE,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  sources JSONB,
  model_used TEXT,
  tier_used INT,
  latency_ms INT,
  created_at TIMESTAMPTZ DEFAULT NOW()
);
```

---

## 10. Roadmap

### v0.1 — Core (MVP)
- [x] Markdown ingestion pipeline (parse → chunk → embed → store in pgvector)
- [x] Cognee memory layer setup
- [x] Cognee graph build after ingestion
- [x] pgvector similarity search
- [x] Basic chat API with Cognee session memory
- [x] Config system (YAML + env)
- [x] Docker Compose setup

### v0.2 — Quality
- [x] Cognee `GRAPH_COMPLETION` search for Tier 2+ queries
- [x] Merged context: pgvector chunks + Cognee graph context
- [ ] Cross-encoder re-ranking (`aness/retrieval/reranker.py` belum dibuat)
- [x] Query complexity router (tier 1/2/3)
- [x] Source citations in responses
- [x] Incremental re-ingestion (hash-based)

### v0.3 — Management
- [x] Multi-KB support (Cognee namespace isolation per KB)
- [x] Ingestion job tracking API
- [ ] Admin config API — `PUT /api/config/models` hot-swap belum diimplementasikan
- [x] Basic Vue 3 chat UI

### v0.4 — Advanced
- [ ] Hybrid search (BM25 + vector + graph)
- [ ] Query rewriting (HyDE)
- [ ] Structured output mode
- [ ] Webhook on new ingestion

### v1.0 — Production
- [ ] Auth (API keys)
- [ ] Rate limiting
- [ ] Usage metrics & cost tracking
- [ ] Full documentation & examples
