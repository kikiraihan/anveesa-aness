# Anveesa Aness — Model Reference

> All models are accessed via cloud API keys. No local inference required.

---

## API Keys

| Key | Used For | Where to Get |
|---|---|---|
| `GROQ_API_KEY` | All LLM tiers (**testing stack**) | console.groq.com |
| `OPENAI_API_KEY` | Embedding (production default) | platform.openai.com |
| `OPENROUTER_API_KEY` | Tier 1 + Tier 2 generation (production) | openrouter.ai |
| `ANTHROPIC_API_KEY` | Tier 3 generation (production) | console.anthropic.com |
| `GOOGLE_API_KEY` | Embedding alt (free) | aistudio.google.com |

Set in `.env`. Only keys for your active providers are required.

### Testing Stack (zero cost — only `GROQ_API_KEY` needed)

| Component | Model | Provider | Cost |
|---|---|---|---|
| Embedding | `all-MiniLM-L6-v2` | Local (sentence-transformers) | Free |
| Tier 1 | `llama-3.1-8b-instant` | Groq | Free tier |
| Tier 2 | `gemma2-9b-it` | Groq | Free tier |
| Tier 3 | `llama-3.3-70b-versatile` | Groq | Free tier |

> Note: Testing stack uses 384-dim vectors (`all-MiniLM-L6-v2`). Switching to OpenAI embeddings (1536-dim) in production requires a new Alembic migration to alter the embedding column dimension.

---

## Embedding Models

The embedding model converts text chunks and queries into vectors. Runs once at ingestion and once per query.

| Model | Provider | Key | Dimensions | Cost |
|---|---|---|---|---|
| `text-embedding-3-small` *(default)* | OpenAI | `OPENAI_API_KEY` | 1536 | $0.02/1M tokens |
| `text-embedding-004` | Google | `GOOGLE_API_KEY` | 768 | Free (generous tier) |

**Change via config:**
```yaml
embedding:
  provider: google
  model: text-embedding-004
  dimensions: 768
```

> Note: Changing embedding model after ingestion requires a full re-index — vectors are incompatible across models.

---

## Generation Models — 3-Tier Routing

The complexity router automatically selects the model tier per query.

### Tier 1 — Fast / Free
> Simple factual lookups, short questions, high-confidence single-chunk answers

**Routing criteria:** token count < 15 AND similarity > 0.88 AND no multi-part connectors

| Model | Provider | Key | Cost | Context |
|---|---|---|---|---|
| `google/gemma-3-12b-it:free` *(default)* | OpenRouter | `OPENROUTER_API_KEY` | Free | 128k |
| `google/gemini-2.0-flash-001` | OpenRouter | `OPENROUTER_API_KEY` | ~$0.001/1M | 1M |
| `openai/gpt-4o-mini` | OpenRouter | `OPENROUTER_API_KEY` | $0.15/1M | 128k |

---

### Tier 2 — Balanced
> Multi-step reasoning, cross-referencing multiple doc sections

**Routing criteria:** token count 15–50 OR multiple retrieved chunks needed

| Model | Provider | Key | Cost | Context |
|---|---|---|---|---|
| `google/gemini-2.0-flash-001` *(default)* | OpenRouter | `OPENROUTER_API_KEY` | ~$0.001/1M | 1M |
| `anthropic/claude-haiku-4-5` | OpenRouter | `OPENROUTER_API_KEY` | $0.80/1M | 200k |
| `openai/gpt-4o-mini` | OpenRouter | `OPENROUTER_API_KEY` | $0.15/1M | 128k |

---

### Tier 3 — High Quality
> Complex explanations, conflicting information, synthesis tasks, code generation from docs

**Routing criteria:** token count > 50 OR low similarity (<0.72) OR synthesis keywords

| Model | Provider | Key | Cost | Context |
|---|---|---|---|---|
| `claude-sonnet-4-6` *(default)* | Anthropic (direct) | `ANTHROPIC_API_KEY` | $3/1M input | 200k |
| `gpt-4o` | OpenAI (direct) | `OPENAI_API_KEY` | $2.50/1M input | 128k |
| `gemini/gemini-2.5-pro` | Google (direct) | `GOOGLE_API_KEY` | $1.25/1M input | 1M |

> Tier 3 calls go directly to the provider API (not OpenRouter) for reliability and lowest latency on complex queries.

---

## Complexity Router Logic

```
Simple  → token count < 15
          AND no multi-part connectors (and/or/compare/difference)
          AND similarity score > 0.88 on top chunk
          → Tier 1

Moderate → token count 15–50
          OR multiple retrieved chunks needed
          → Tier 2

Complex  → token count > 50
          OR low similarity score < 0.72 across chunks
          OR contains synthesis keywords:
             summarize, compare, explain why, how does, difference between
          → Tier 3
```

Routing saves ~60–80% LLM cost — most KB queries are simple factual lookups that Tier 1 handles for free.

---

## Cost Estimates (approximate)

For a medium-traffic deployment (~10k queries/day, typical mix):

| Component | Estimated Cost/Month |
|---|---|
| Embedding (OpenAI, 10k queries) | ~$0.02 |
| Tier 1 (70% of queries, free) | $0 |
| Tier 2 (25% of queries, OpenRouter) | ~$1–5 |
| Tier 3 (5% of queries, Anthropic) | ~$5–15 |
| **Total** | **~$6–20/month** |

---

## Swapping Models

All model choices live in `config.yaml`. No code changes required.

```yaml
generation:
  tier3:
    provider: openai
    model: gpt-4o
    max_tokens: 4096
```

Or via environment variable:
```bash
GENERATION__TIER3__PROVIDER=openai
GENERATION__TIER3__MODEL=gpt-4o
```
