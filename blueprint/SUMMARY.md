# Anveesa Aness — Project Summary

## What is it?

Open-source **agentic RAG** framework/boilerplate. Converts Markdown files (API docs, rulebooks, internal wikis) into a queryable chat API with graph memory. Self-hosted infrastructure, cloud LLM APIs, Docker-ready.

Unlike plain RAG, uses **Cognee** as a graph memory layer — extracting entities and relationships from the KB into a knowledge graph, and managing conversation history as session memory (not raw message stacks).

## Core Flow

```
Ingestion:
.md files → parse → chunk → embed (API) → pgvector
                          ↘ cognee.add() → cognee.cognify() → knowledge graph (Kuzu)

Chat:
user query → embed (API) → pgvector similarity search → rerank (Tier 2+)
                        ↘ cognee.search(GRAPH_COMPLETION, session_id)
                              → graph context + session history (token-bounded)
                        → merge contexts → complexity router → LLM (API) → response + citations
```

## Tech Stack

- **Backend**: Python 3.12 + FastAPI
- **Vector DB**: PostgreSQL + pgvector
- **Graph memory**: Cognee (Kuzu + LanceDB + SQLite, embedded)
- **LLM interface**: LiteLLM (unified API for all cloud providers)
- **Job queue**: ARQ + Redis
- **Config**: Pydantic Settings + YAML
- **Optional UI**: Vue 3 (Vite)
- **Deploy**: Docker Compose

## Model Stack (all via cloud APIs)

| Tier | When | Default Model | Provider |
|---|---|---|---|
| Embedding | Always | `text-embedding-3-small` | OpenAI |
| Tier 1 — Simple | < 15 tokens, similarity > 0.88 | `gemma-3-12b-it:free` | OpenRouter |
| Tier 2 — Balanced | 15–50 tokens, multi-chunk | `gemini-2.0-flash-001` | OpenRouter |
| Tier 3 — Complex | > 50 tokens, synthesis, low similarity | `claude-sonnet-4-6` | Anthropic |

Router saves ~60–80% LLM cost. See [MODELS.md](MODELS.md) for full model options.

## Key Design Decisions

- **Chunk size**: 512 tokens, 64 token overlap, code blocks never split
- **Retrieval**: top-K=5, cosine similarity, min threshold 0.65
- **Re-ranking**: cross-encoder (`ms-marco-MiniLM-L-6-v2`) for Tier 2+ only
- **Graph memory**: Cognee `GRAPH_COMPLETION` for Tier 2+ — entity graph + cross-doc reasoning
- **Session memory**: Cognee session per conversation — auto-summarized, not raw message stack
- **Token efficiency**: Cognee injects only the relevant graph subgraph, not full history
- **Multi-KB**: one instance serves multiple isolated knowledge bases
- **Incremental ingestion**: hash-based, only re-embeds changed chunks
- **All models swappable** via `config.yaml` — no code changes needed

## Required API Keys

| Key | Used For |
|---|---|
| `OPENAI_API_KEY` | Embedding (default) |
| `OPENROUTER_API_KEY` | Tier 1 + Tier 2 generation |
| `ANTHROPIC_API_KEY` | Tier 3 generation |
| `GOOGLE_API_KEY` | Embedding (alt) |

## Project Structure

```
anveesa-aness/
├── aness/
│   ├── api/          # FastAPI routers (kb, chat, admin)
│   ├── ingestion/    # parser, chunker, ARQ worker
│   ├── retrieval/    # embedder, pgvector search, reranker
│   ├── memory/       # Cognee layer: cognee_client.py, session_manager.py
│   ├── generation/   # complexity router, prompt builder, LiteLLM wrapper
│   ├── db/           # SQLAlchemy models + Alembic migrations
│   └── main.py
├── blueprint/        # Architecture docs (PLAN, ARCHITECTURE, MODELS, SUMMARY)
├── web/              # Vue 3 chat UI (optional)
├── config.yaml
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

## Reference Files

- Full plan: [PLAN.md](PLAN.md)
- Architecture diagrams: [ARCHITECTURE.md](ARCHITECTURE.md)
- Model details & costs: [MODELS.md](MODELS.md)
