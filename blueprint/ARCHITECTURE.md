# Anveesa Aness — Architecture Diagrams

> Agentic RAG: pgvector (chunk retrieval) + Cognee (graph memory + session management)
> All LLM and embedding calls via cloud API keys — no local model hosting.

---

## 1. System Overview

```mermaid
graph TB
    subgraph Client["Client Layer"]
        UI["Vue 3 Chat UI\n(optional)"]
        EXT["External Apps\n(API consumers)"]
    end

    subgraph API["API Layer — FastAPI :8000"]
        CHAT["POST /kb/{id}/chat"]
        INGEST["POST /kb/{id}/ingest"]
        SEARCH["POST /kb/{id}/search"]
        ADMIN["Admin / Config"]
    end

    subgraph Pipelines["Core Pipelines"]
        IP["Ingestion Pipeline"]
        RP["Retrieval Pipeline"]
        GP["Generation Pipeline"]
    end

    subgraph Memory["Memory Layer — Cognee"]
        CG["Knowledge Graph\n─────────────\nEntity extraction\nRelationship mapping\nCross-doc reasoning"]
        CS["Session Memory\n─────────────\nPer-conversation history\nAuto-summarized\nToken-bounded"]
    end

    subgraph Models["Model Layer (via API keys)"]
        EM["Embedding Model\n─────────────\ndefault: text-embedding-3-small (OpenAI)\nalt: text-embedding-004 (Google)"]
        LLM1["Tier 1 LLM — Simple\n─────────────\ndefault: gemma-3-12b-it:free (OpenRouter)\nalt: gemini-2.0-flash (OpenRouter)"]
        LLM2["Tier 2 LLM — Balanced\n─────────────\ndefault: gemini-2.0-flash (OpenRouter)\nalt: claude-haiku-4-5 (OpenRouter)"]
        LLM3["Tier 3 LLM — Complex\n─────────────\ndefault: claude-sonnet-4-6 (Anthropic)\nalt: gpt-4o (OpenAI)"]
    end

    subgraph Storage["Storage Layer"]
        PG[("PostgreSQL\n+ pgvector")]
        REDIS[("Redis\nCache + Queue")]
        FS["File System\n.md source files"]
        KUZU[("Kuzu\nGraph DB\n(Cognee)")]
        LANCE[("LanceDB\nVector\n(Cognee)")]
    end

    UI --> CHAT
    EXT --> CHAT
    EXT --> INGEST
    EXT --> SEARCH

    CHAT --> RP
    CHAT --> GP
    CHAT --> CS
    INGEST --> IP
    SEARCH --> RP

    IP --> EM
    IP --> PG
    IP --> REDIS
    IP --> CG

    RP --> EM
    RP --> PG
    RP --> CG

    GP --> LLM1
    GP --> LLM2
    GP --> LLM3

    CG --> KUZU
    CG --> LANCE
    CS --> KUZU

    FS --> IP

    style Client fill:#e8f4f8,stroke:#4285f4
    style API fill:#f0f7f0,stroke:#34a853
    style Pipelines fill:#fff8e6,stroke:#fbbc04
    style Memory fill:#e8f0fe,stroke:#4285f4,stroke-width:2px
    style Models fill:#fce8e6,stroke:#ea4335
    style Storage fill:#f3e8ff,stroke:#9c27b0
```

---

## 2. Ingestion Pipeline

```mermaid
flowchart TD
    A["📁 .md Files\n(folder or upload)"] --> B

    subgraph IP["Ingestion Pipeline (runs as background job)"]
        B["MD Parser\n• Extracts headings H1–H6\n• Identifies code blocks\n• Extracts tables\n• Reads frontmatter metadata"]
        B --> C["Semantic Chunker\n• Splits by heading hierarchy\n• Max 512 tokens per chunk\n• 64 token overlap\n• Code blocks kept intact\n• Tables kept intact"]
        C --> D["Hash Check\n• SHA256 per chunk\n• Skip if hash unchanged\n• Only embed new/changed chunks"]
        D -->|"New / Changed"| E["Embedding API\ntext-embedding-3-small (OpenAI)\nor text-embedding-004 (Google)"]
        D -->|"Unchanged"| F["⏭ Skip"]
        E --> G["pgvector INSERT\n• Vector (1536-dim or 768-dim)\n• Content text\n• Metadata JSON\n• source_file, section_path\n• token_count, content_hash"]
        D -->|"New / Changed"| CGA["cognee.add(chunks, dataset=kb_id)\nFeed chunks to Cognee"]
        CGA --> CGB["cognee.cognify()\n• Entity extraction\n• Relationship detection\n• Graph construction\n• Hierarchical summarization"]
        CGB --> CGC["Kuzu Graph Store\n• Entity nodes\n• Relationship edges\n• Semantic embeddings (LanceDB)"]
    end

    G --> H["✅ Job Complete\nUpdate ingestion_jobs table"]
    CGC --> H
    H --> I["🔔 Webhook (optional)\nNotify on completion"]

    style IP fill:#fff8e6,stroke:#fbbc04
```

---

## 3. Query / Chat Pipeline

```mermaid
flowchart TD
    A["💬 User Query\n+ session_id (per conversation)"] --> B

    subgraph RP["Retrieval Pipeline"]
        B["Embed Query\n(same model as ingestion, via API)"]
        B --> C["pgvector Search\nCosine similarity, top-K=5\nMin threshold: 0.65"]
        C --> D{"Similarity\nScore?"}
        D -->|"< 0.65"| E["❌ Return:\n'Not found in knowledge base'"]
        D -->|">= 0.65"| F["Cross-Encoder Re-ranker\nms-marco-MiniLM-L-6-v2\n(Tier 2 & 3 only)"]
        F --> G["pgvector Context\n• Deduplicate overlapping chunks\n• Order by section path\n• Inject metadata tags"]
    end

    subgraph CM["Cognee Memory Layer (Tier 2+ only)"]
        CS["cognee.search(query, session_id\nGRAPH_COMPLETION)\n• Vector hint → graph traversal\n• Returns entity subgraph\n• Injects session history\n  (last N turns, auto-summarized)"]
    end

    subgraph MERGE["Context Merger"]
        MG["Merge:\n• pgvector chunks (XML-tagged)\n• Cognee graph context\n• Cognee session history"]
    end

    subgraph ROUTER["Query Complexity Router"]
        H{"Classify\nComplexity"}
        H -->|"Simple\n< 15 tokens\nsimilarity > 0.88"| T1["Tier 1\ngemma-3-12b-it:free (OpenRouter)\n(pgvector only, no Cognee)"]
        H -->|"Moderate\n15–50 tokens\nmulti-chunk"| T2["Tier 2\ngemini-2.0-flash (OpenRouter)\n(+ Cognee graph)"]
        H -->|"Complex\n> 50 tokens\nor synthesis keywords"| T3["Tier 3\nclaude-sonnet-4-6 (Anthropic)\n(+ Cognee graph)"]
    end

    subgraph GP["Generation Pipeline"]
        PB["Prompt Builder\n• System prompt\n• pgvector chunks (XML-tagged)\n• Cognee graph context\n• Cognee session history\n• User query"]
        LLM["Selected LLM\n(via LiteLLM)"]
        PB --> LLM
    end

    G --> H
    G --> CS
    CS --> MG
    G --> MG
    MG --> PB

    T1 --> LLM
    T2 --> LLM
    T3 --> LLM

    LLM --> RESP["📤 Response\n• Answer text\n• Source citations\n• Model used + tier\n• Latency ms\n• Confidence score"]
    RESP --> SESS["Cognee auto-saves Q&A\nto session memory"]

    style RP fill:#e8f4f8,stroke:#4285f4
    style CM fill:#e8f0fe,stroke:#4285f4,stroke-width:2px
    style MERGE fill:#e8f0fe,stroke:#4285f4
    style ROUTER fill:#fce8e6,stroke:#ea4335
    style GP fill:#f0f7f0,stroke:#34a853
```

---

## 4. Component Interaction

```mermaid
sequenceDiagram
    participant User
    participant API as FastAPI
    participant Cache as Redis Cache
    participant Embedder as Embedding API
    participant VectorDB as pgvector
    participant Reranker
    participant Cognee as Cognee Memory
    participant Router as Complexity Router
    participant LLM as LiteLLM

    User->>API: POST /kb/{id}/chat { query, conversation_id? }

    API->>Cache: Check cached response for query hash
    alt Cache hit
        Cache-->>API: Cached response
        API-->>User: Response (instant)
    else Cache miss
        API->>Embedder: embed(query) via API
        Embedder-->>API: query_vector

        API->>VectorDB: similarity_search(query_vector, top_k=5)
        VectorDB-->>API: top_k chunks + scores

        alt max_score < 0.65
            API-->>User: "Not found in knowledge base"
        else
            API->>Router: classify_complexity(query, chunks, scores)
            Router-->>API: tier (1 | 2 | 3)

            alt Tier 2 or 3
                API->>Reranker: rerank(query, chunks)
                Reranker-->>API: reordered chunks

                par Cognee graph search (parallel with rerank)
                    API->>Cognee: search(query, session_id, GRAPH_COMPLETION)
                    Cognee-->>API: graph_context + session_history
                end
            end

            Note over API: Merge: pgvector chunks + graph_context + session_history

            API->>LLM: generate(prompt, merged_context, model=tier_model)
            LLM-->>API: answer + usage

            API->>Cognee: auto-save Q&A to session
            API->>Cache: Store response (TTL: 1h)
            API-->>User: { answer, sources, graph_entities, model, tier, latency_ms }
        end
    end
```

---

## 5. Data Model

```mermaid
erDiagram
    KNOWLEDGE_BASES {
        uuid id PK
        text name
        text description
        timestamptz created_at
    }

    INGESTION_JOBS {
        uuid id PK
        uuid kb_id FK
        text status
        int total
        int processed
        text error
        timestamptz started_at
        timestamptz finished_at
    }

    CHUNKS {
        uuid id PK
        uuid kb_id FK
        text source_file
        text section_path
        text content
        int token_count
        text content_hash
        vector embedding
        jsonb metadata
        timestamptz created_at
    }

    CONVERSATIONS {
        uuid id PK
        uuid kb_id FK
        timestamptz created_at
    }

    MESSAGES {
        uuid id PK
        uuid conversation_id FK
        text role
        text content
        jsonb sources
        text model_used
        int tier_used
        int latency_ms
        timestamptz created_at
    }

    KNOWLEDGE_BASES ||--o{ INGESTION_JOBS : "has"
    KNOWLEDGE_BASES ||--o{ CHUNKS : "contains"
    KNOWLEDGE_BASES ||--o{ CONVERSATIONS : "has"
    CONVERSATIONS ||--o{ MESSAGES : "contains"
```

---

## 6. Cognee Memory Architecture

```mermaid
flowchart TD
    subgraph PERM["Permanent Memory (Knowledge Graph)"]
        CA["cognee.add(chunks, dataset=kb_id)"]
        CB["cognee.cognify()\n1. Classify document type\n2. Chunk semantically\n3. Extract entities (LLM)\n4. Detect relationships\n5. Build graph\n6. Generate summaries"]
        CC[("Kuzu Graph\nEntity nodes + edges\nRelationship triplets")]
        CD[("LanceDB\nSemantic embeddings\nfor graph nodes")]
        CA --> CB --> CC
        CB --> CD
    end

    subgraph SESSION["Session Memory (Conversation History)"]
        SE["session_id = conversation_id"]
        SF["cognee.search(query, session_id\nGRAPH_COMPLETION)"]
        SG["Auto-inject last N Q&A turns\nAuto-summarize when limit hit"]
        SH["cognee auto-saves each Q&A turn\nafter response is sent"]
        SE --> SF --> SG
        SF --> SH
    end

    subgraph QUERY["At Query Time (Tier 2+)"]
        QA["1. Vector hint: find relevant entity nodes"]
        QB["2. Graph traversal: expand via edges"]
        QC["3. Subgraph assembled: only relevant entities"]
        QD["4. Session history prepended (summarized)"]
        QA --> QB --> QC --> QD
    end

    PERM --> QUERY
    SESSION --> QUERY

    QUERY --> OUT["Merged context passed to prompt builder\n→ Token-efficient: no full history dump\n→ Relationship-aware: cross-doc entities\n→ Session-aware: conversation continuity"]

    style PERM fill:#e8f0fe,stroke:#4285f4
    style SESSION fill:#e6f4ea,stroke:#34a853
    style QUERY fill:#fff8e6,stroke:#fbbc04
```

---

## 7. Deployment Architecture

```mermaid
graph TB
    subgraph Host["Single Server / Docker Compose"]
        subgraph App["Application Containers"]
            API["aness-api\nFastAPI :8000"]
            WORKER["aness-worker\nARQ ingestion worker"]
            UI["aness-ui\nVue 3 :3000 (optional)"]
        end

        subgraph Data["Data Containers"]
            PG[("postgres + pgvector\n:5432")]
            REDIS[("redis\n:6379")]
        end

        subgraph CogneeData["Cognee Storage (embedded, no extra container)"]
            KUZU[("Kuzu\nGraph DB\n(volume mount)")]
            LANCE[("LanceDB\nVector store\n(volume mount)")]
            SQLITE[("SQLite\nMetadata\n(volume mount)")]
        end
    end

    subgraph External["LLM APIs (cloud)"]
        ANTHROPIC["Anthropic API\nclaude-sonnet-4-6 (Tier 3)"]
        OPENROUTER["OpenRouter API\ngemma-3-12b / gemini-2.0-flash\n(Tier 1 + 2)"]
        OPENAI["OpenAI API\ntext-embedding-3-small\nor gpt-4o (alt Tier 3)"]
        GOOGLE["Google API\ntext-embedding-004 (alt embedding)"]
    end

    USER["👤 Users / Apps"] --> API
    USER --> UI
    UI --> API

    API --> PG
    API --> REDIS
    API --> KUZU
    API --> LANCE
    API --> SQLITE
    WORKER --> PG
    WORKER --> REDIS
    WORKER --> KUZU
    WORKER --> LANCE

    API -.->|"Tier 3"| ANTHROPIC
    API -.->|"Tier 1 + 2"| OPENROUTER
    API -.->|"Embedding / alt Tier 3"| OPENAI
    API -.->|"Alt embedding"| GOOGLE

    FS["📁 .md files\n(volume mount)"] --> WORKER

    style CogneeData fill:#e8f0fe,stroke:#4285f4,stroke-width:2px
    style External fill:#fce8e6,stroke:#ea4335
```

> **Cognee scaling note**: Default embedded stores (Kuzu + LanceDB + SQLite) work for small-to-medium deployments. For >10M chunks or multi-instance: swap to Neo4j (graph) + Qdrant (vector) + PostgreSQL (metadata) via `config.yaml` — no code changes required.
