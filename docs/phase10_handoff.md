# Phase 10 Handoff — FinBase React Frontend

## Current state

React frontend is implemented in the existing `frontend/` directory. Backend remains the Phase 9 FastAPI service. No Phase 11 work has started.

## Run locally

Terminal 1, project root:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1
```
Terminal 2:
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. API is `http://127.0.0.1:8000`. Use `npm run build` for production build and `npm run preview` for local preview. API base is configurable with `VITE_API_BASE_URL` (example in `frontend/.env.example`).

## Frontend structure

- `src/App.jsx`: shell, backend health/category loading, navigation and welcome/chat view.
- `src/hooks/useChat.js`: browser-memory session ID/token, turn requests, follow-up, history read, abort/stale response handling and session deletion.
- `src/services/api.js`: centralized Fetch client, timeout, unique `client_request_id`, session auth header and safe error mapping.
- `src/components/`: sidebar, header, suggested questions, message/status rendering, citations, input/loading/error and technical detail panels.
- `src/styles/global.css`: responsive banking-inspired visual system; sidebar collapses on narrow screens.

## Integration contract

Categories and health are obtained from backend. Create a session with `POST /api/v1/sessions`; keep `session_id` and returned `session_token` only in browser memory. For chat use `POST /api/v1/chat` with `{question, session_id, client_request_id}` and header `X-Session-Token`. The session is reused for follow-ups; each send gets a new request ID. History is read after a successful turn. New conversation aborts pending UI work and attempts authorized deletion of the prior session. Credentials are not persisted, displayed, logged, or placed in a URL.

Citation cards show actual source ID/title/filename/section/excerpt. A page number is rendered only if backend returns `page_verified: true` and a page value; otherwise UI says “Page not verified.” Safe React text rendering avoids arbitrary HTML. Answer statuses, clarifications, limitations, safe error and retry states are represented. No financial answers are hard-coded in the frontend.

## Verified results

- Node 26.15.1/npm 11.21.3; `npm install` completed.
- Vitest/Testing Library: **9 mocked tests passed**.
- `npm run build`: passed.
- Browser smoke: welcome screen, backend health/category loading, session create and authorized delete succeeded. No live financial chat was called in Phase 10; the Phase 9 two-turn Gemini test remains the latest live generation test. Desktop screenshot reviewed; mobile viewport visual verification pending.
- Test file: `backend/evaluation/live_api_test_results.json` contains Phase 9 sanitized live results and the known answer-completeness failure.

## Known limitations and next phase

The backend may omit material policy conditions in a live answer; source-specific conditions are withheld from this public handoff and remain visible to authorized reviewers locally. Existing answer correctness (17/30 Phase 7B development score), heuristic citation support, unverified page metadata, memory-only sessions and prototype auth/rate limits remain unresolved. The frontend is ready for a Phase 11 evaluation pass; do not interpret presentation as policy verification.
