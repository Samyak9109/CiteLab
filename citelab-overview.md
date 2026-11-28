---
name: citelab-project-overview
description: CiteLab project overview and contributor guide
metadata:
  node_type: memory
  type: project
  originSessionId: 597b0121-e12e-4b3d-9b91-8f0495e41491
  modified: 2026-11-28T13:04:03.641Z
---

# CiteLab — Contributor Guide

**Read this first.** This document gives you everything you need to understand the project, contribute code, and run the system.

---

## What Is CiteLab?

CiteLab is an **eval-driven EU AI Act compliance assistant**. It answers one question with data: *which retrieval strategy gives correct, verifiable answers on a long legal text, and what does each cost?*

### The Problem
Teams building "chat with your documents" pick vector search by default, never measure it, and ship bots that invent citations. On legal text the failure is worse: answers cite articles that don't exist or quote old drafts.

### The Solution (v1)
Two layers:

1. **Benchmark Layer** — Dense, hybrid, vectorless (PageIndex) and agentic (LangGraph) retrieval run on the same 80-question golden set over the EU AI Act. Output: `verdict.json` (winner per question type, with cost and latency).
2. **Product Layer** — The winning strategy (or a per-question router) powers an MCP server for Claude/Cursor and a React web app. Every answer passes a citation verifier: each claim maps to a quoted span of the Act, and unsupported claims are flagged red.

**Why one document?** A fair comparison needs identical text and questions for every strategy. The golden set's answers are only valid for that text. One hard 140-page law with cross-references tests retrieval better than many easy documents.

**Why the EU AI Act?** Clean Chapter > Article > Paragraph tree, heavy cross-referencing ("as referred to in Article 6(2)"), public text, and it is AI law, which fits an AI-engineer portfolio.

---

## Architecture (Modular Monolith)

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
│ dense + bm25  │    │ cache, logs,  │    │ PDF, tree.json,│
│ vectors       │    │ eval runs     │    │ sections, rpts │
└───────────────┘    └───────────────┘    └───────────────┘
                              │
                              ▼
                      ┌───────────────┐
                      │   Langfuse    │
                      │  (traces)     │
                      └───────────────┘
```

### Key Architectural Decisions

| Area | Choice | Why |
|------|--------|-----|
| Process | Modular monolith | One deploy, one cold start, clean package boundary |
| Ingestion | Offline, CI-built | Act is static; runtime stays read-only |
| State | Qdrant + Neon + R2 | Queryable eval history, cheap artifacts |
| Agentic | Composes hybrid + vectorless | Reuses tested code; benchmark isolates loop value |
| Router | LLM classifier + verdict lookup | Accurate at ~300ms |
| LLM Access | LiteLLM in-process | No extra service; fallback chain, semaphores, BYOK |
| Observability | Langfuse + JSON logs | Free hosted traces for prod and evals |
| MCP | FastMCP on FastAPI | Works locally (stdio) and remotely (HTTP) |

### Tech Stack

| Layer | Pick | Why |
|-------|------|-----|
| Language | Python 3.12, uv | Fast installs, lockfile for reproducible CI |
| Core | `citelab` package | One place for strategies, verifier, metrics |
| PDF/Tree | PageIndex SDK (local) | Section tree with page refs, no chunking |
| Chunking | Article-aware splitter | Chunks never cross article boundary |
| Vector DB | Qdrant Cloud free | Dense + sparse in one collection |
| Sparse/BM25 | Qdrant qdrant/bm25 | Exact terms like "Annex III" |
| Reranker | fastembed MiniLM-L6 | Free, CPU-only |
| Agent | LangGraph | Explicit graph: route → rewrite → retrieve → grade → retry |
| LLM Client | LiteLLM | One interface for Gemini, Groq, Ollama, BYOK |
| API | FastAPI + Pydantic v2 | Typed models shared with MCP |
| MCP | FastMCP SDK | stdio + streamable HTTP |
| Evals | Custom + DeepEval + Langfuse | Deterministic + LLM-judged |
| Frontend | React + Vite + TS + Tailwind v4 | TanStack Query for server state |
| Rate Limit | slowapi (per-IP) | Protects free LLM quota |
| Cache | Neon + R2 | Demo stays instant and free |
| CI | GitHub Actions | Lint, unit tests, eval gate |
| Hosting | Render + Vercel | Zero cost, all free tiers |

---

## Repo Layout

```
citelab/
├── packages/citelab/              # Core library (imported by API, MCP, evals)
│   ├── ingest/                    # PageIndex tree build, chunker, Qdrant/R2 upload
│   ├── strategies/                # Retriever protocol + 4 implementations
│   │   ├── base.py               # Retriever protocol
│   │   ├── dense.py              # Dense (e5-small)
│   │   ├── hybrid.py             # RRF + cross-encoder
│   │   ├── vectorless.py         # PageIndex tree walk
│   │   └── agentic/              # LangGraph agent
│   ├── router.py                 # Question-type classifier + verdict lookup
│   ├── generate.py               # Shared answer prompt + citation format
│   ├── verify.py                 # Exists / quote / support checks
│   ├── llm.py                    # LiteLLM wrapper, BYOK, semaphores, cache
│   ├── store/                    # postgres.py, r2.py, qdrant.py
│   ├── models.py                 # Pydantic types shared everywhere
│   └── config.py                 # Settings + models.yaml loader
├── apps/
│   ├── api/                      # FastAPI routes, rate limits, /mcp mount
│   ├── mcp/                      # FastMCP server, stdio entrypoint
│   └── web/                      # React + Vite + TS + Tailwind v4
├── evals/
│   ├── golden/golden_v1.jsonl    # 80 reviewed questions
│   ├── metrics.py                # hit@k, MRR, abstention, latency, cost
│   ├── test_eval.py              # DeepEval suites (pytest)
│   └── baseline.json             # CI gate baseline scores
├── design/                       # DESIGN.md, tokens.css, prototype.html
├── models.yaml                   # Every model id lives here
├── .github/workflows/            # ci.yml, eval-nightly.yml, keepalive.yml
└── docker/Dockerfile
```

---

## Commands

```bash
# Install
uv sync

# Unit tests (no LLM calls)
uv run pytest -m "not eval"

# Smoke eval: 20 questions, retrieval metrics only, no LLM
uv run pytest evals -m smoke

# Full eval: with LLM judge (spends free quota)
uv run pytest evals -m full

# Rebuild corpus: tree, chunks, Qdrant, R2 artifacts
uv run python -m citelab.ingest

# Dev API
uv run fastapi dev apps/api/main.py

# MCP over stdio
uv run citelab-mcp

# Frontend dev
cd apps/web && npm i && npm run dev

# Lint + format + typecheck
uv run ruff check . && uv run ruff format . && uv run mypy packages
```

---

## Core Contracts

### Retriever Protocol
Every strategy implements:
```python
def retrieve(question: str, k: int) -> list[Passage]
```

**Passage** = text, article_id, paragraph, page, char_start, char_end, score, strategy

### Article ID Format
Canonical form only: `Art. 6(2)`, `Annex III 4(a)`. Normalized at ingest. Never invent new formats.

### Generation
Shared across strategies: passages numbered, model must cite `[Art. 6(2)]`-style ids and quote spans. Only retrieval differs → fair comparison.

### Verifier Output (per claim)
```python
status ∈ {supported, partial, unsupported}
citation, quote, offsets, reason
```

### Unanswerable Questions
Must return `not_found`, not a guess.

---

## Rules (Non-Negotiable)

1. **No hard-coded model ids.** Read from `models.yaml`.
2. **Never log, store, or echo API keys.** BYOK keys live only in request scope. Mask in errors and traces.
3. **Public endpoints:** Server key serves cached answers only; new questions need BYOK. Per-IP limits on all LLM routes.
4. **Golden set is frozen** once reviewed. Changes = new file version + PR note. Never tune on 20 holdout questions.
5. **Every eval run reproducible:** golden version, model ids, prompt hash, git SHA saved in Postgres.
6. **Do not lower `baseline.json` to make CI pass.** Fix regression or explain in PR.
7. **Not-legal-advice line** on every answer (API, MCP, UI).
8. **Async everywhere** on I/O paths. No blocking calls in FastAPI handlers.
9. **Type hints** on all public functions; Pydantic models at every boundary.
10. **Tests first** for metrics and verifier logic (deterministic). Mock LLMs in unit tests; real calls only in `evals/`.

---

## Code Style

- Python 3.12, ruff (format + lint), mypy strict on `packages/`
- Comments explain **why** and design intent, not what the code does
- Small modules, one responsibility. Pure functions in `citelab`; side effects in `store/` and `llm.py`
- Frontend: TypeScript strict, TanStack Query, tokens from `design/tokens.css` only (no raw hex)
- Components: Wensity UI **free (MIT)** + shadcn/ui only. Never Wensity Pro.
- Fonts: Geist + Geist Mono (free, OFL). No paid or personal-use-only fonts.

---

## Free-Tier Limits (Design Around These)

| Service | Limit |
|---------|-------|
| Groq gpt-oss-120b / 20b | 30 RPM, 1K req/day, 8K TPM, 200K tokens/day each |
| Gemini | Per-model in AI Studio; free prompts may improve Google products |
| Qdrant Cloud | 1 GB RAM, 4 GB disk; suspends after 1 week idle |
| Neon | 1 GB storage, 100 CU-hours/month, sleeps after 5 min |
| Cloudflare R2 | 10 GB storage, 1M writes, 10M reads/month, zero egress |
| Langfuse Hobby | 50K units/month, 30 days data |
| Render | Sleeps after 15 min, ~1 min cold start, 750 h/month |

**Strategies:** Cache every LLM response (prompt hash). Rerun only changed strategies. Split judge across Groq models.

---

## Phases (Work In Order)

Each phase ends with green CI and a pushed commit.

| Phase | Focus | Exit Criteria |
|-------|-------|---------------|
| **P0 Setup** | Repo, CI, accounts, config | FastAPI `/health` deploys to Render |
| **P1 Ingest** | Tree, sections, chunks, Qdrant, R2 | `get_section("Art. 6")` exact; 5 manual queries hit |
| **P2 Golden Set** | Draft, span-check, review, freeze | 80 reviewed, 100% span check |
| **P3 Dense + Hybrid** | Protocol, generator, metrics | Smoke eval prints scores for 2 strategies |
| **P4 Vectorless + Agentic + Verifier** | Tree walk, LangGraph, verification | Full verdict for 4; fake citation flagged red |
| **P5 Product** | Router, API, MCP, Web app | Claude Desktop answers via `ask` with green citations |
| **P6 Ship** | Gates, Docker, Deploy, README | Public URL works; broken PR fails CI |

**Cut order if time short:** Compare screen → HTTP MCP (keep stdio) → Write-up. **Never cut:** Golden set review, verifier, CI gate, verdict table.

---

## Risks & Fallbacks

| Risk | Impact | Fallback |
|------|--------|----------|
| Free LLM quotas exhausted | Eval runs stall | Cache responses, split judge across models |
| PageIndex misses paragraph IDs | Citations too coarse | Regex post-process → v2 parser |
| Golden set biased | Meaningless verdict | Draft from text without retriever; add 10 hard questions |
| e5-small too weak | Dense looks bad | Run Gemini Embedding ablation |
| Render 512MB too small | Crashes | Move rerank to Groq LLM; or HF Spaces |
| Cold starts break demo | Bad impression | Precomputed cache, wake banner, `/health` ping |
| Model IDs change | Builds break | `models.yaml` + LiteLLM fallback chain |
| Users treat as legal advice | Liability | Not-legal-advice line on every answer |

---

## Out of Scope (v1)

- Document upload, auth/accounts, multiple corpora
- Chat history, streaming responses, fine-tuning
- Multilingual queries, admin UI

## v2 (Framing C: "Which RAG Fits My Doc?")
- Own parser replacing PageIndex (regex + layout heuristics)
- BYO document: upload → auto golden set → run all 4 → recommendation report
- RBI Master Direction as second corpus (~30 questions)
- Streaming + per-user rate limits + simple auth

---

## How to Contribute

1. **Read this file and `CLAUDE.md`** (in repo root) fully.
2. **Pick an open task** from the current phase (check `PHASES.md` or GitHub Issues).
3. **Write tests first** for deterministic logic (metrics, verifier).
4. **Follow the rules** above — they are enforced in CI.
5. **Run the full check suite** before pushing:
   ```bash
   uv run ruff check . && uv run ruff format . && uv run mypy packages && uv run pytest -m "not eval"
   ```
6. **Open a PR** — CI runs lint, unit tests, and smoke eval. Full eval runs nightly.

---

## Key Files to Know

| File | Purpose |
|------|---------|
| `CLAUDE.md` | Project rules, commands, architecture decisions |
| `design/DESIGN.md` | Visual design system, tokens, components |
| `models.yaml` | All model IDs (never hardcode) |
| `evals/golden/golden_v1.jsonl` | Frozen golden set |
| `evals/baseline.json` | CI gate thresholds |
| `packages/citelab/config.py` | Settings + model loader |
| `packages/citelab/verify.py` | Citation verification logic |
| `packages/citelab/strategies/base.py` | Retriever protocol |
| `apps/api/main.py` | FastAPI entrypoint |
| `apps/mcp/server.py` | MCP server entrypoint |

---

*This document is the single source of truth for project context. If something here conflicts with code, the code wins — but open an issue to sync them.*