# CiteLab Architecture

**Version:** 1.0.0
**Process Shape:** Modular Monolith
**Core Stack:** Python 3.12, FastAPI, Qdrant, Neon Postgres, Cloudflare R2, LiteLLM, Langfuse, FastMCP, React + Vite + TS

---

## 1. System Topology

```
┌─────────────────────────────────────────────────────────────┐
│                    Browser / Claude / Cursor                 │
│  React (Vercel) ◄──REST──► FastAPI (Render) ◄──MCP──►      │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    citelab (pure Python)                     │
│  router → strategies → generator → verifier                  │
│  llm gateway (LiteLLM: Gemini, Groq, Ollama, BYOK)           │
└─────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        ▼                     ▼                     ▼
┌───────────────┐    ┌───────────────┐    ┌───────────────┐
│  Qdrant Cloud │    │ Neon Postgres │    │ Cloudflare R2 │
│ dense + bm25  │    │ cache, logs,  │    │ PDF, tree.json│
│ vectors       │    │ eval runs     │    │ sections, rpts│
└───────────────┘    └───────────────┘    └───────────────┘
                              │
                              ▼
                      ┌───────────────┐
                      │   Langfuse    │
                      │  (traces)     │
                      └───────────────┘
```

---

## 2. Component Breakdown

### 2.1 Core Package (`packages/citelab`)
Pure Python package containing all business logic. Completely decoupled from HTTP/MCP frameworks.

- **`ingest/`**: PageIndex tree construction, article-aware chunking, Qdrant vector embedding, R2 artifact upload.
- **`strategies/`**: Implements 4 distinct retrieval strategies behind a unified `Retriever` protocol.
- **`router.py`**: Classifies incoming query types via cheap LLM call and looks up optimal winning strategy from `verdict.json`.
- **`generate.py`**: Shared prompt generator forcing standardized citation formats (`[Art. N(p)]`) and quote extractions.
- **`verify.py`**: Mostly-deterministic citation verifier (exists check, fuzzy quote match via rapidfuzz, entailment check via LLM).
- **`llm.py`**: In-process LiteLLM gateway with rate limits, semaphores, prompt-hash caching, BYOK support, and fallback chains.
- **`store/`**: Data access abstraction for Neon Postgres, Cloudflare R2, and Qdrant Cloud.

### 2.2 API Layer (`apps/api`)
FastAPI application that imports `packages/citelab`. Handles REST requests, rate limiting (slowapi), BYOK headers, and mounts the streamable HTTP MCP server at `/mcp`.

### 2.3 MCP Layer (`apps/mcp`)
FastMCP wrapper for local tool use over stdio (via `uvx citelab-mcp`). Exposes tools (`ask`, `retrieve`, `get_section`, `verify`, `compare`) and resources (`corpus://`, `report://`).

### 2.4 Web App (`apps/web`)
React + Vite + TypeScript single-page app styled with Tailwind v4. Built with TanStack Query and Framer Motion, adhering to developer-editorial design principles.

---

## 3. Data Flow (Request Execution)

1. **Incoming Request:** User sends query via REST (`POST /api/ask`) or MCP (`ask` tool).
2. **Authentication & Rate Limit:** Adapter validates input, enforces IP rate limits, and extracts BYOK headers if present.
3. **Cache Lookup:** System checks Neon Postgres for a normalized `(question, strategy)` match.
   - *Cache Hit:* Returns verified answer in < 1s.
4. **Routing:** If `strategy=auto`, router calls Groq (`gpt-oss-20b`) to classify query type and retrieves optimal strategy from `verdict.json`.
5. **Retrieval Execution:**
   - *Dense:* Qdrant cosine similarity search over article-aware chunks.
   - *Hybrid:* Dual prefetch in Qdrant (dense + BM25) + RRF + cross-encoder rerank (`fastembed`).
   - *Vectorless:* PageIndex tree walk using LLM to select nodes from TOC, loading full text from R2.
   - *Agentic:* LangGraph state graph executing rewrite, retrieve, grade, retry loop.
6. **Answer Generation:** Passages passed to shared prompt generator (Gemini Flash / Groq fallback). Output includes claims with citations and quoted spans.
7. **Verification Pipeline:**
   - *Exists check:* Verifies cited article/paragraph exists in section tree.
   - *Quote check:* Fuzzy matches cited quote against source text (`rapidfuzz` ratio ≥ 0.9).
   - *Support check:* Small LLM entailment check (`yes` / `partial` / `no`).
8. **Logging & Tracing:** Execution details, costs, and verification results logged to Postgres and traced in Langfuse.

---

## 4. State & Infrastructure Strategy

| Component | Technology | Purpose | Free Tier Constraints |
|-----------|------------|---------|-----------------------|
| Vector Store | Qdrant Cloud | Dense & BM25 sparse vectors in 1 collection | 1 GB RAM, 4 GB disk, auto-sleep after 1 week idle |
| Relational DB | Neon Postgres | Answer cache, request logs, eval runs | 1 GB storage, 100 CU-hrs/mo, auto-sleep after 5 min idle |
| Object Storage | Cloudflare R2 | PDF source, `tree.json`, `sections.json`, reports | 10 GB storage, 1M writes/mo, 10M reads/mo, 0 egress cost |
| Observability | Langfuse | Live tracing for evaluation runs and prod requests | 50k units/mo (Hobby Plan) |
| Web API Host | Render | Docker container hosting FastAPI + MCP HTTP | 512 MB RAM, sleeps after 15 min idle, ~1 min cold start |
| Frontend Host | Vercel | Static React build distribution | Free tier static hosting |

---

## 5. Security & Isolation

- **Zero-Storage BYOK:** User-provided API keys are kept strictly in request context, used per-call via LiteLLM, and never logged, persisted, or echoed.
- **Read-Only Ingestion:** Ingestion runs exclusively offline during CI/CD scripts. Production runtime carries no ingestion routes, isolating database writes to caching/logging.
- **Quota Safeguards:** Strict per-IP rate limits protect server API keys. Public endpoints serve cached results unless accompanied by a BYOK header.
