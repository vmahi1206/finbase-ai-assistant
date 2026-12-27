# Phase 9 Backend Report

## Architecture

FastAPI app loads the existing RAG factory once in lifespan; synchronous route work runs in FastAPI's worker threadpool. Shared RAG access is bounded by a process-local semaphore, and turns for a session are serialized with a per-session lock. One Uvicorn worker is required because sessions and credentials are in memory. CORS is explicit. Generic errors are sanitized.

## Dependencies and endpoints

Verified Python 3.11.9; added FastAPI 0.115.12 and pytest 8.3.5. Existing Uvicorn 0.58.0 and HTTPX 0.29.0 were retained. See `api_documentation.md` for endpoint contracts: root, health, docs, chat, sessions create/history/delete, categories.

## Validation

- Mocked API suite: 5 passed (including unsupported-status and sanitized upstream failure). These tests do not contact Gemini.
- Phase 8 conversation regression script: 17/17 offline tests passed. No live Gemini call was made by that regression run.
- `pip check`: passed. `compileall backend/app tests`: passed.
- Automated live runner completed two Gemini turns. Health was ready with 1,254 vectors; follow-up, history (4 messages), invalid credential rejection (403), authorized deletion, and citation serialization passed. Turn 1 was 8.402 s / 862 total tokens; turn 2 was 7.084 s / 947 total tokens. Follow-up rewrite resolved the product and foreclosure topic. Sanitized actual response/citations are in `backend/evaluation/live_api_test_results.json`.
- Source-reviewed numeric and condition claims were checked against the local PDF; the two answers omitted a material source restriction. The live result correctly marks policy-completeness validation failed. Exact policy text and values are omitted from this public report; financial answer completeness remains a known limitation.
- All six original PDF SHA-256 hashes matched `backend/data/processed/extraction_validation.json`. ChromaDB inspection reported 1,254 records, unique IDs, and 384-dimensional embeddings; no PDF, ChromaDB, or embedding data files were modified.

## Protections and limitations

Session tokens are generated with `secrets.token_urlsafe(32)`; only SHA-256 digests are retained, compared constant-time, and required for continuing/history/delete. Rate limiting is process-local/IP-based; RAG concurrency and per-session message locks are process-local. This is prototype-level access control, not production authentication. Session loss on restart, single-worker limitation, synchronous model costs, heuristic citation claim validation, 232 unverified table page records, and known answer correctness limitations remain. Rate limiter and credential store are volatile.

## Startup

From project root (recommended guardrails and thread limits):
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1
```
The automated test runner starts and safely cleans up its own one-worker process when no ready server is present. Prior shell logs prove startup had succeeded; the later missing listener was the ended managed process. Uvicorn 0.58.0 rejects `--no-reload`, so the explicit unsupported option was removed (reload is off by default).
