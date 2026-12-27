# Phase 9 → Phase 10 Handoff

## State and startup

Phase 9 API and automated live runner are implemented. From project root, use:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1
```
Backend base `http://127.0.0.1:8000`; Swagger `/docs`; complete contract: `docs/api_documentation.md`.

The startup script resolves this project, uses its existing `.venv`, sets numerical-library thread limits to one before Python imports, refuses an occupied port, and runs one Uvicorn worker without auto-reload. This installed Uvicorn 0.58.0 does not accept `--no-reload`; reload is off by default.

Automated live integration:
```powershell
& .\.venv\Scripts\python.exe backend\scripts\test_live_api.py
```
It reuses an already-ready FinBase API. If no listener exists, it starts Uvicorn as its own child, waits for readiness, runs the flow, and terminates only that child. A non-ready port occupant causes a safe refusal. Sanitized output is `backend/evaluation/live_api_test_results.json`.

## Frontend contract

- `POST /api/v1/sessions` → ID and one-time opaque `session_token`.
- `POST /api/v1/chat`, JSON `{question, session_id, client_request_id?}`, header `X-Session-Token`.
- Authorized history `GET /api/v1/sessions/{id}/history`; authorized deletion `DELETE /api/v1/sessions/{id}`.
- Categories `GET /api/v1/categories`; health `GET /health`.
- Render answer/status/clarification/limitations. Citations contain source ID, filename, title, nullable verified page, verification boolean, section and excerpt. Never label an unverified page as verified.
- Errors have `{detail:{error,message}}`; handle 403/404/413/422/429/503 and structured answer statuses separately.
- Local Vite dev/preview CORS permits exact `localhost` and `127.0.0.1` origins on ports 5173/4173; add any other origins explicitly via `CORS_ORIGINS`.

## Live verification and root cause

Previous Uvicorn log proves application startup completed and `/health` returned ready with 1,254 vectors. At later diagnosis there was no listener/process: the managed shell session had ended, rather than the API crashing during startup. The first attempt in the automated runner then failed because `--no-reload` is unsupported by installed Uvicorn 0.58.0; removing it fixed startup. Memory at diagnosis: 5,607 MB free of 16,069 MB. The successful run showed no OpenBLAS or PyMuPDF startup failure. Thread caps are now set before child startup.

Live HTTP: health ready; two chat turns HTTP 200; four history messages; invalid credential 403; authorized delete succeeded. Two Gemini calls. Turn 1 latency **8.402 s**, usage **744 input / 118 output / 862 total**. Turn 2 latency **7.084 s**, usage **888 input / 59 output / 947 total**. Follow-up rewrote to “What are the personal loan foreclosure charges after 24 months”. Both turns cited `sample_5.pdf`; page numbers were withheld because the retrieved page metadata was unverified.

The source-reviewed numeric claims matched local policy evidence, but both generated answers omitted a material condition. **Completeness caveat:** policy-specific response facts are withheld from this public copy; policy-completeness validation is marked failed in the result JSON. HTTP/session/citation-shape/follow-up checks passed, but do not treat the model answer as complete. No RAG correctness limitation is claimed as resolved.

## Important files and limits

API app `backend/app/main.py`; endpoints `backend/app/routes/api.py`; schemas `backend/app/schemas/api_schema.py`; config `backend/app/core/config.py`; mocked tests `tests/test_api.py`; startup `scripts/start_backend.ps1`; live test `backend/scripts/test_live_api.py`.

Session tokens are prototype bearer protection, not production authentication. Sessions/locks/rate limits are process-local; keep one worker. Existing accuracy limitations, heuristic claim validation, and unverified page metadata remain.

## Phase 10 next steps

The API contract is ready for the React frontend: session state, chat/follow-up, citation display, clarification/safe error UI, and Vite CORS. Keep provider credentials out of the browser. Preserve and communicate the six-month answer-completeness caveat while implementing the frontend; do not assume frontend work resolves it.
