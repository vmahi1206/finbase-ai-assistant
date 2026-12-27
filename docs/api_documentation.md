# FinBase API (Phase 9)

Local URL: `http://127.0.0.1:8000`; Swagger: `/docs`; API base: `/api/v1`.

## Workflow

1. `POST /api/v1/sessions` returns `session_id` and a random `session_token`.
2. Send that ID in chat JSON and token in `X-Session-Token` for each turn.
3. Use the same header for history and deletion. The token is returned once; retain it client-side for the session. Prototype ownership protection, not production authentication.

Create session: `POST /api/v1/sessions` (empty JSON/body) → `{"session_id":"<uuid>","session_token":"<opaque-secret>","expires_in_seconds":1800}`.

Chat: `POST /api/v1/chat`
```json
{"question":"What are the personal loan foreclosure charges?","session_id":"<uuid>","client_request_id":"turn-1"}
```
Header: `X-Session-Token: <opaque-secret>`.

Example response shape (illustrative, not a live result):
```json
{"session_id":"<uuid>","message_id":"<uuid>","answer":"Grounded policy answer","status":"answered","citations":[{"source_id":"S1","source_filename":"policy.pdf","document_title":"Policy title","page_number":9,"page_verified":true,"section":"Foreclosure Charges","supporting_excerpt":"Relevant excerpt"}],"clarification_question":null,"limitations":[],"rewritten_question":"What are the personal loan foreclosure charges?","active_category":"Personal Loans","retrieval_mode":"hybrid","response_latency":1.24,"token_usage":{"total_tokens":300}}
```

Citation `page_number` is null and `page_verified` false unless the service supplies page metadata. Statuses: `answered`, `partially_answered`, `needs_clarification`, `insufficient_evidence`, `out_of_scope`, `conflicting_evidence`, `error`.

Other endpoints: `GET /`, `GET /health`, `GET /api/v1/categories`, `GET /api/v1/sessions/{session_id}/history` (authorized), `DELETE /api/v1/sessions/{session_id}` (authorized). History contains sanitized message content and metadata.

Errors use `{"detail":{"error":"stable_code","message":"Safe user-facing message"}}`. Expected HTTP statuses: 400 invalid workflow; 403 authorization; 404 missing/expired session; 413 oversized body question; 422 schema validation; 429 rate limit; 503 capacity/upstream unavailable; 500 generic internal error. Unsupported/insufficient questions return regular structured answer statuses.

## React integration

Use `fetch('http://127.0.0.1:8000/api/v1/sessions', {method:'POST'})`, save the returned ID/token in React memory (avoid persistent browser storage for this prototype), then POST JSON to `/api/v1/chat` with `Content-Type: application/json` and `X-Session-Token`. Include `session_id` for follow-ups. Local CORS defaults to the exact localhost/loopback Vite dev (5173) and preview (4173) origins; additional origins should be explicitly configured in `CORS_ORIGINS`. Do not call the Gemini provider directly from React.
