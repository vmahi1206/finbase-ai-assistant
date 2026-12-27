# FinBase Customer Support Assistant

**A policy-grounded financial customer-support prototype using retrieval-augmented generation (RAG).** It searches the supplied FinBase policy corpus before asking Gemini to draft an answer, and renders citations so customers can review the source.

## Live Application

**Live Demo:** https://finbase-ai-assistant.streamlit.app

The application is deployed on Streamlit Community Cloud and provides AI-powered financial customer support using Retrieval-Augmented Generation (RAG), hybrid retrieval, Gemini, and ChromaDB.

The public repository contains the application source code, architecture, setup instructions, and evaluation methodology. Supplied policy documents and derived runtime artifacts are excluded from public distribution.


## Problem and features

Financial support answers must preserve product-specific values, restrictions, and exceptions rather than rely on a general-purpose model’s memory. FinBase provides a React chat UI and FastAPI service with hybrid retrieval, cross-encoder reranking, conversation context, policy citations, validation, safe error/loading states, and an explicit source-review reminder. It is an informational prototype, not financial advice or a production bank support channel.

## Architecture

```mermaid
flowchart LR
  PDFs[Six policy PDFs] --> Extract[Extract, clean, audit]
  Extract --> Chunk[Financial-aware chunking]
  Chunk --> Embed[all-MiniLM-L6-v2 embeddings]
  Embed --> Chroma[(Persistent ChromaDB)]
  Browser[React + Vite] <-->|JSON API / session token| API[FastAPI]
  Streamlit[Streamlit Community Cloud UI] -->|In-process RAG call| Rewrite
  Streamlit[Streamlit Community Cloud UI] -->|Direct RAG calls| API
  API --> Rewrite[Query analysis / optional rewrite]
  Rewrite --> Hybrid[Vector + BM25 hybrid retrieval]
  Chroma --> Hybrid
  Hybrid --> Rerank[Cross-encoder reranking + E1 selection]
  Rerank --> Context[Bounded evidence context]
  Context --> Gemini[gemini-3.5-flash-lite]
  Gemini --> Validate[Answer / citation validation]
  Validate --> API
```

## RAG pipeline

1. **Preprocessing:** the six supplied PDFs are extracted, normalized, audited, and represented with source, section, page, and quality metadata. See `backend/app/services/document_loader.py`, `text_preprocessor.py`, `document_chunker.py` and `docs/document_audit.md`.
2. **Chunking and embeddings:** financial-aware chunking retains policy/table context. Existing embeddings use `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions); the local Chroma collection `finbase_financial_kb` contains 1,254 vectors. Supplied PDFs and generated policy-derived embeddings/index are deliberately excluded from public distribution.
3. **Retrieval:** dense Chroma results and BM25 keyword results are fused, deduplicated and reranked by `cross-encoder/ms-marco-MiniLM-L6-v2`. E1 defaults are a 30-candidate pool, reranking, 0.15 policy-section bonus, five final chunks and 1,500 estimated context tokens. The experimental condition-companion selector is off by default.
4. **Generation and memory:** React/FastAPI and the standalone Streamlit entry point both call the same RAG service; Streamlit invokes it in-process. Retrieved evidence and session context go to `gemini-3.5-flash-lite`. Streamlit keeps UI history in isolated `st.session_state` and a unique backend RAG session ID; the cached service is shared but turns are serialized. Credentials stay server-side.
5. **Safeguards/citations:** response checks cover numeric claims and material conditions. The UI displays source identifiers, titles, sections and excerpts. Page numbers render only when verified by the page resolver. Claim support is heuristic; a valid citation ID alone does not prove a claim is correct.

## Stack and repository map

- Python 3.11, FastAPI, Pydantic, ChromaDB, sentence-transformers, BM25, Gemini API
- React 19, Vite, Vitest, Testing Library; Streamlit 1.69 for the standalone deployment UI

```text
backend/app/          API, schemas, configuration, prompts and RAG services
streamlit_app.py      standalone Streamlit UI with per-browser-session history
backend/data/         authorized local PDFs and generated data (excluded from public snapshot)
backend/evaluation/   saved datasets, runs, audits and evaluation results
backend/scripts/      preprocessing, indexing, evaluation and validation tools
frontend/src/         React UI, API client, chat state and tests
docs/                 architecture, evaluation reports and phase handoffs
scripts/              local and container startup helpers
tests/                backend regression tests
```

## Local installation and configuration

Use Python 3.11. For the standalone Streamlit app, from the repository root in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .streamlit\secrets.toml.example .streamlit\secrets.toml
# Edit .streamlit/secrets.toml locally to set GEMINI_API_KEY; never commit it.
streamlit run streamlit_app.py
```

Open `http://localhost:8501`. The original React/FastAPI development flow remains available through `backend/requirements.txt` and the Phase 12 handoff. Never expose the Gemini key to the browser.

Important environment variables (names only):

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY` | Backend Gemini credential (required for generated answers) |
| `GEMINI_MODEL` | Model; keep `gemini-3.5-flash-lite` |
| `CORS_ORIGINS` | Comma-separated exact browser origins; when set, it replaces local defaults |
| `PORT` / `APP_PORT`, `APP_HOST` | Server port/host; Docker binds `0.0.0.0` and uses host-provided `PORT` |
| `VECTOR_STORE_DIR` | Persistent Chroma location |
| `EMBEDDINGS_DIR` | Directory containing `embeddings.npy` and aligned metadata |
| `HF_HOME` | Hugging Face model cache; use persistent storage on a host with ephemeral containers |
| `CONDITION_AWARE_CONTEXT_ENABLED` | Defaults to `false` to retain E1 retrieval behavior |

Start locally from the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1
```

In another terminal:

```powershell
cd .\frontend
npm run dev
```

Open `http://localhost:5173`. Production frontend builds require `VITE_API_BASE_URL` at build time, set to the deployed API origin (no trailing slash). Do not put secrets in any `VITE_*` variable.

## API summary

- `GET /health` — readiness and vector count
- `GET /api/v1/categories` — support categories
- `POST /api/v1/sessions` — create a browser-memory session
- `POST /api/v1/chat` — ask a question (session token in `X-Session-Token`)
- `GET /api/v1/sessions/{session_id}/history` — authorized session history
- `DELETE /api/v1/sessions/{session_id}` — delete a session
- Interactive API docs: `/docs`

## Tests and production build

```powershell
python -m pytest -q
cd frontend
npm run test
npm run build
```

Phase 12 evidence: backend **11 passed**; frontend **9 passed across 4 files**; Vite production build **passed**. Browser smoke verified health/categories, session creation/deletion, two financial answers and source citation rendering. A contextual follow-up was submitted but did not finish within the three-call cap. Mobile viewport was not independently checked in that run.

## Evaluation (reported honestly)

- Historical Phase 7B E1 score: **17/30 (56.7%)** under its saved score. Same-utility rescoring of saved baseline/E1 gave 10/30 and 17/30; these are automatic numeric/concept proxies, not comprehensive correctness judgments.
- Phase 11 targeted live development subset: **8/12 fully correct, 1 partial**; it is not a full development-set score.
- Phase 11 held-out answerable questions: **8/18 fully correct (44.4%), 2 partial** under source review; automated proxy was 5/18. The 80% target was missed.
- Held-out retrieval context-requirement proxy: E1 **81.5%**, condition companions **49.5%**. The condition-companion experiment did not transfer and is disabled by default again. No final-configuration accuracy score was measured after that restore.
- See `docs/evaluation_methodology.md`, `docs/rag_evaluation_report.md`, and `docs/phase11_handoff.md`. The held-out set was inspected during Phase 11 and must not be described as an untouched blind test of final citation serialization.

## Deployment

The selected no-paid-hosting path is Streamlit Community Cloud running `streamlit_app.py`. Connect an authorized GitHub repository, select Python 3.11, and add `GEMINI_API_KEY` and `GEMINI_MODEL` in the app's Secrets panel. Precomputed embedding files remain ignored pending permission to host policy-derived data. See [`docs/streamlit_deployment_handoff.md`](docs/streamlit_deployment_handoff.md) for steps and limits. No app has been deployed and no public URL exists yet.

## Known limitations and next work

Answer/status correctness remains below target; unsupported/ambiguous questions and some table-heavy policy topics need improvement. Source-page metadata can be unverified, and citation entailment is heuristic. Sessions and rate limiting are prototype-level, not production authentication. Streamlit Cloud capacity, ephemeral storage and cold model download behavior remain hosting-specific; no public deployment has been verified. Next: obtain permission for policy-derived runtime artifacts and verify Streamlit Cloud cold start, wake-up and security behavior.

## Data boundary and authorized regeneration

The six supplied policy PDFs, processed/extracted text, `backend/data/embeddings/`, ChromaDB files, and source-derived evaluation datasets are excluded from this public source snapshot. Curated evaluation **metrics** remain documented above; source excerpts and row-level confidential outputs are not included. The files remain local and are not removed by this documentation.

An authorized reviewer who has lawful access to the original PDFs can place them in `backend/data/` and regenerate local runtime assets from the repository root (Python 3.11 and the backend dependencies required):

```powershell
python backend/scripts/preprocess_documents.py
python backend/scripts/create_structured_documents.py
python backend/scripts/chunk_documents.py
python backend/scripts/generate_embeddings.py --device cpu
python backend/scripts/build_vector_store.py --embeddings-dir backend/data/embeddings --persistence-dir backend/vector_store --collection-name finbase_financial_kb
```

For an already authorized `embeddings.npy` plus aligned metadata, only the final `build_vector_store.py` command is needed to reconstruct Chroma **without regenerating embeddings**. Do not upload supplied PDFs, extracted text, embeddings, Chroma files, evaluation datasets, `.env`, or `.streamlit/secrets.toml` without explicit permission. The assignment materials' redistribution terms were not verified; keep them private pending written authorization.
