# Anveesa Aness — Architecture Diagrams

> Agentic RAG: pgvector (chunk retrieval) + Cognee (graph memory + session management)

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

    subgraph Models["Model Layer (configurable)"]
        EM["Embedding Model\n─────────────\ndefault: nomic-embed-text\nalt: text-embedding-3-small\nalt: text-embedding-004"]
        LLM1["Tier 1 LLM (Simple)\n─────────────\ndefault: gemma-3-12b\nalt: gemini-2.0-flash\nalt: gpt-4o-mini"]
        LLM2["Tier 2 LLM (Balanced)\n─────────────\ndefault: gemini-2.0-flash\nalt: claude-haiku-4-5"]
        LLM3["Tier 3 LLM (Complex)\n─────────────\ndefault: claude-sonnet-4-6\nalt: gpt-4o"]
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
        D -->|"New / Changed"| E["Embedding Model\nnomic-embed-text (local)\nor text-embedding-3-small\nor text-embedding-004"]
        D -->|"Unchanged"| F["⏭ Skip"]
        E --> G["pgvector INSERT\n• Vector (768-dim)\n• Content text\n• Metadata JSON\n• source_file, section_path\n• token_count, content_hash"]
        D -->|"New / Changed"| CGA["cognee.add(chunks, dataset=kb_id)\nFeed chunks to Cognee"]
        CGA --> CGB["cognee.cognify()\n• Entity extraction\n• Relationship detection\n• Graph construction\n• Hierarchical summarization"]
        CGB --> CGC["Kuzu Graph Store\n• Entity nodes\n• Relationship edges\n• Semantic embeddings (LanceDB)"]
    end

    G --> H["✅ Job Complete\nUpdate ingestion_jobs table"]
    CGC --> H
    H --> I["🔔 Webhook (optional)\nNotify on completion"]

    subgraph Meta["Metadata stored per chunk"]
        M1["source_file: docs/api/auth.md"]
        M2["section_path: Auth > OAuth2 > Token Refresh"]
        M3["heading_level: 3"]
        M4["chunk_index: 2 of 5"]
        M5["token_count: 384"]
        M6["content_hash: sha256(...)"]
    end

    G -.-> Meta

    style IP fill:#fff8e6,stroke:#fbbc04
    style Meta fill:#f0f7f0,stroke:#34a853
```

---

## 3. Query / Chat Pipeline

```mermaid
flowchart TD
    A["💬 User Query\n'How do I refresh an OAuth token?'\n+ session_id (per conversation)"] --> B

    subgraph RP["Retrieval Pipeline"]
        B["Embed Query\n(same model as ingestion)"]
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
        MG["Merge:\n• pgvector chunks (XML-tagged)\n• Cognee graph context\n• Cognee session history\nTotal context = relevant only\n→ Token-efficient"]
    end

    subgraph ROUTER["Query Complexity Router"]
        H{"Classify\nComplexity"}
        H -->|"Simple\n< 15 tokens\nsingle chunk\nsimilarity > 0.88"| T1["Tier 1\ngemma-3-12b (free)\nor gemini-2.0-flash\n(pgvector only, no Cognee)"]
        H -->|"Moderate\n15–50 tokens\nmulti-chunk"| T2["Tier 2\ngemini-2.0-flash\nor claude-haiku-4-5\n(+ Cognee graph)"]
        H -->|"Complex\n> 50 tokens\nlow similarity\nor synthesis keywords"| T3["Tier 3\nclaude-sonnet-4-6\nor gpt-4o\n(+ Cognee graph)"]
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

    LLM --> RESP["📤 Response\n• Answer text\n• Source citations (pgvector + graph)\n• Model used + tier\n• Latency ms\n• Confidence score"]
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
    participant Embedder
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
        API->>Embedder: embed(query)
        Embedder-->>API: query_vector [768-dim]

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
                    Cognee-->>API: graph_context + session_history (token-bounded)
                end
            end

            Note over API: Merge: pgvector chunks + graph_context + session_history

            API->>LLM: generate(prompt, merged_context, model=tier_model)
            LLM-->>API: answer + usage

            API->>Cognee: auto-save Q&A to session (session_id)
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
        direction TB
        CA["cognee.add(chunks, dataset=kb_id)\nFeed KB chunks to Cognee"]
        CB["cognee.cognify()\n1. Classify document type\n2. Chunk semantically\n3. Extract entities (LLM)\n4. Detect relationships\n5. Build graph\n6. Generate summaries"]
        CC[("Kuzu Graph\nEntity nodes + edges\nRelationship triplets\n(subject → relation → object)")]
        CD[("LanceDB\nSemantic embeddings\nfor graph nodes")]
        CA --> CB --> CC
        CB --> CD
    end

    subgraph SESSION["Session Memory (Conversation History)"]
        direction TB
        SE["session_id = conversation_id\n(1 session per chat thread)"]
        SF["cognee.search(query, session_id\nGRAPH_COMPLETION)"]
        SG["Auto-inject last N Q&A turns\nAuto-summarize when limit hit\n→ token count stays bounded"]
        SH["cognee auto-saves each\nQ&A turn to session\nafter response is sent"]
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

## 7. Model Selection Decision Tree



```mermaid
flowchart TD
    A["Query received"] --> B{"Hosting\npreference?"}

    B -->|"Fully local / privacy-first"| LOCAL["Local Stack\n─────────\nEmbedding: nomic-embed-text via Ollama\nTier 1: gemma3:4b via Ollama\nTier 2: gemma3:12b via Ollama\nTier 3: gemma3:27b via Ollama"]

    B -->|"Cloud / free tier priority"| FREE["Free Cloud Stack\n─────────\nEmbedding: text-embedding-004 (Google)\nTier 1: gemini-2.0-flash (free)\nTier 2: gemini-2.0-flash (free)\nTier 3: gemini-2.5-pro (paid fallback)"]

    B -->|"Best quality / hybrid"| HYBRID["Recommended Hybrid Stack\n─────────\nEmbedding: nomic-embed-text (local)\nTier 1: gemma-3-12b via Google AI Studio (free)\nTier 2: gemini-2.0-flash or claude-haiku-4-5\nTier 3: claude-sonnet-4-6 (paid, rarely triggered)"]

    LOCAL --> NOTE1["⚠ Requires GPU\nor accepts slower CPU inference"]
    FREE --> NOTE2["✅ Zero cost for low-medium volume\nCheck Google AI Studio rate limits"]
    HYBRID --> NOTE3["✅ Recommended default\nPays only for genuinely complex queries"]
```

---

## 8. Deployment Architecture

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

        subgraph Optional["Optional Local AI"]
            OLLAMA["ollama\n:11434\n(gemma, nomic-embed-text)"]
        end
    end

    subgraph External["External LLM APIs (optional)"]
        ANTHROPIC["Anthropic API\nclaude-sonnet-4-6"]
        GOOGLE["Google AI Studio\ngemini-2.0-flash"]
        OPENAI["OpenAI API\ngpt-4o-mini / gpt-4o"]
    end

    USER["👤 Users / Apps"] --> API
    USER --> UI
    UI --> API

    API --> PG
    API --> REDIS
    API --> OLLAMA
    API --> KUZU
    API --> LANCE
    API --> SQLITE
    WORKER --> PG
    WORKER --> REDIS
    WORKER --> OLLAMA
    WORKER --> KUZU
    WORKER --> LANCE

    API -.->|"Tier 3 queries"| ANTHROPIC
    API -.->|"Tier 2 queries"| GOOGLE
    API -.->|"alt fallback"| OPENAI

    FS["📁 .md files\n(volume mount)"] --> WORKER

    style CogneeData fill:#e8f0fe,stroke:#4285f4,stroke-width:2px
```

> **Note on Cognee scaling**: Default embedded stores (Kuzu + LanceDB + SQLite) require no additional containers and work for small-to-medium deployments. When KB size exceeds ~10M chunks or multi-instance deployment is needed, swap to Neo4j (graph) + Qdrant (vector) + PostgreSQL (metadata) via `config.yaml` — no code changes required.
