# Anveesa Aness — Project Summary

## What is it?
Open-source **agentic RAG** framework/boilerplate. Converts Markdown files (API docs, rulebooks, internal wikis) into a queryable chat API with graph memory. Self-hosted, model-agnostic, Docker-ready.

Unlike plain RAG, Anveesa Aness uses **Cognee** as a graph memory layer — extracting entities and relationships from the KB into a knowledge graph, and managing conversation history as session memory (not raw message stacks). This makes context retrieval token-efficient and enables cross-document reasoning.

## Core Flow
```
Ingestion:
.md files → parse → chunk → embed → pgvector
                          ↘ cognee.add() → cognee.cognify() → knowledge graph (Kuzu)

Chat:
user query → embed → pgvector similarity search → rerank (Tier 2+)
                   ↘ cognee.search(GRAPH_COMPLETION, session_id)
                         → graph context + session history (token-bounded)
                   → merge contexts → complexity router → LLM → response + citations
```

## Tech Stack
- **Backend**: Python 3.12 + FastAPI
- **Vector DB**: PostgreSQL + pgvector
- **Graph memory**: Cognee (entity graph + session memory — Kuzu + LanceDB + SQLite, embedded)
- **LLM interface**: LiteLLM (unified API for all models)
- **Job queue**: ARQ + Redis
- **Config**: Pydantic Settings + YAML
- **Optional UI**: Vue 3 (Vite)
- **Deploy**: Docker Compose

## Model Decisions

### Embedding (default: `nomic-embed-text` via Ollama — free/local)
Alternatives: `text-embedding-3-small` (OpenAI), `text-embedding-004` (Google free tier)

### Generation — 3-tier routing (auto-selected per query)
| Tier | When | Default Model | Cost |
|---|---|---|---|
| 1 — Simple | < 15 tokens, single chunk, similarity > 0.88 | `gemma-3-12b` via Google AI Studio | Free |
| 2 — Balanced | 15–50 tokens, multi-chunk | `gemini-2.0-flash` | ~free / cheap |
| 3 — Complex | > 50 tokens, synthesis, low similarity | `claude-sonnet-4-6` | Paid, rarely triggered |

Router saves ~60–80% LLM cost by avoiding Tier 3 for simple queries.

## Key Design Decisions
- **Chunk size**: 512 tokens, 64 token overlap, code blocks never split
- **Retrieval**: top-K=5, cosine similarity, min threshold 0.65 (below = "not in KB")
- **Re-ranking**: cross-encoder (`ms-marco-MiniLM-L-6-v2`) for Tier 2+ only
- **Graph memory**: Cognee `GRAPH_COMPLETION` for Tier 2+ — entity graph + cross-doc reasoning
- **Session memory**: Cognee session per conversation — auto-summarized, not raw message stack
- **Token efficiency**: Cognee injects only the relevant graph subgraph, not full history
- **Multi-KB**: one instance serves multiple isolated knowledge bases (Cognee namespaced per KB)
- **Incremental ingestion**: hash-based, only re-embeds changed chunks + updates Cognee graph
- **All models swappable** via `config.yaml` — no code changes needed

## Project Structure
```
anveesa-aness/
├── aness/
│   ├── api/          # FastAPI routers (kb, chat, admin)
│   ├── ingestion/    # parser, chunker, ARQ worker (+ cognee.add/cognify)
│   ├── retrieval/    # embedder, pgvector search, reranker
│   ├── memory/       # Cognee layer: cognee_client.py, session_manager.py  ← NEW
│   ├── generation/   # complexity router, prompt builder, LiteLLM wrapper
│   ├── db/           # SQLAlchemy models + Alembic migrations
│   └── main.py
├── web/              # Vue 3 chat UI (optional)
├── examples/         # Sample knowledge bases
├── config.yaml       # All model/retrieval/cognee config here
└── docker-compose.yml
```

## Core API Endpoints
```
POST /api/kb                      Create knowledge base
POST /api/kb/{id}/ingest          Ingest .md files (async job)
GET  /api/kb/{id}/ingest/{job_id} Check job status
POST /api/kb/{id}/chat            Chat with knowledge base
POST /api/kb/{id}/search          Raw semantic search
PUT  /api/config/models           Hot-swap model config
```

## Database Tables
`knowledge_bases`, `ingestion_jobs`, `chunks` (with pgvector column), `conversations`, `messages`

## Roadmap
- **v0.1**: Ingestion pipeline + basic chat API + Docker
- **v0.2**: Conversation history + reranking + complexity router + citations
- **v0.3**: Multi-KB + job tracking + Vue UI
- **v0.4**: Hybrid search (BM25 + vector) + HyDE + webhooks
- **v1.0**: Auth (API keys) + rate limiting + cost tracking + full docs

## Reference Files
- Full plan: `PLAN.md`
- Architecture diagrams (Mermaid): `ARCHITECTURE.md`
