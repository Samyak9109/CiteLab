# CiteLab

CiteLab is an **eval-driven EU AI Act compliance assistant**. It answers one question with data: *which retrieval strategy gives correct, verifiable answers on a long legal text, and what does each cost?*

## Features
- **Benchmark Layer:** Tests 4 retrieval strategies (Dense, Hybrid, Vectorless, Agentic) against a frozen golden set of 80 EU AI Act questions.
- **Product Layer:** Serves verified answers via REST API, IDE-integrated MCP server, and React web app.
- **Citation Verification:** Every claim is checked for existence, verbatim quote match, and logical support.
- **Eval-Driven:** Every retrieval decision is backed by benchmarked metrics (`verdict.json`).

## Architecture
Modular monolith using Python 3.12, FastAPI, Qdrant, Neon, R2, and Langfuse. Designed for zero-cost operation on free cloud tiers.

## Getting Started
See [citelab-overview.md](citelab-overview.md) for full project architecture, setup, and contribution guidelines.

## Quick Start
```bash
uv sync
uv run python -m citelab.ingest
uv run fastapi dev apps/api/main.py
```
