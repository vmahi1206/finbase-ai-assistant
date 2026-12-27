# Streamlit Community Cloud Handoff

## Result

Implemented a standalone Streamlit app that imports the existing RAG service directly; no FastAPI server is started. The original React/FastAPI implementation is unchanged. Streamlit is **1.69.0** in the existing `.venv`.

## Local verification (actual)

- `streamlit run streamlit_app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true` started locally at `http://localhost:8501`.
- Existing local ChromaDB was opened, not rebuilt; the app checked and accepted **1,254 vectors**. CPU embedding and reranker models loaded. `gemini-3.5-flash-lite` was retained.
- Browser sent one financial question and one contextual follow-up. Both completed with policy citations; source expanders rendered excerpts. Exactly **2** Gemini `generateContent` requests appeared in local logs. No evaluation run or extra generation was made.
- New conversation reset history. A second browser tab opened with a clean chat while the first tab retained its own session history, verifying visible per-browser session isolation. Calls into the shared RAG resource are serialized with a lock.
- Page numbers in generated answer text are suppressed to “see citation details”; citation panels show page numbers only when RAG marks them verified. Loading spinner and generic initialization/request error states are implemented. No fault was deliberately injected to exercise the error UI.
- **Measured app-process RSS:** 777.5 MiB after model/resource initialization; 836.6 MiB after the first query; 841.2 MiB after the follow-up. These are local Windows process readings, not a hosted measurement. They are below the approximate 2.7 GB Cloud limit, but cold-start and hosted memory were not measured. Package/site-packages disk size (~1.69 GB from the earlier handoff) is not used as a RAM estimate.
- Warm local model initialization was about 9 seconds with the existing model cache. A cold Community Cloud download/start time is unknown. Models ran on CPU; numerical-library threads are set to one before ML imports.
- No embeddings were generated or altered. `backend/data/embeddings` remains Git-ignored pending data permission. Without the four authorized precomputed artifacts, a clean hosted app will fail startup rather than answer with a partial index.

## Files prepared

- `streamlit_app.py` — direct RAG integration, categories/suggestions, chat, memory, citations, error handling and resource/session locking.
- Root `requirements.txt` — Streamlit and direct runtime RAG dependencies, including CPU PyTorch index configuration; excludes FastAPI, preprocessing-only and test packages.
- `.streamlit/config.toml` — FinBase theme and server defaults.
- `.streamlit/secrets.toml.example` — names/model only, no credential.
- `.gitignore` — excludes `.streamlit/secrets.toml`.
- `README.md` — local Streamlit startup and Community Cloud path.

Minimum policy-derived runtime files (only upload after written permission):

```text
backend/data/embeddings/embeddings.npy
backend/data/embeddings/embedding_metadata.jsonl
backend/data/embeddings/embedding_manifest.json
backend/data/embeddings/embedding_summary.json
```

The app rebuilds Chroma from these existing embeddings into a temporary local directory if the DB is absent. It does not regenerate embeddings. Source PDFs and `backend/vector_store` are not required for the hosted first start. The metadata includes policy-derived text, so repository visibility and authorization must be decided before upload.

## Local commands

From project root in PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .streamlit\secrets.toml.example .streamlit\secrets.toml
# Edit .streamlit\secrets.toml locally to add your own key; do not commit it.
streamlit run streamlit_app.py
```

Open `http://localhost:8501`. The existing `.env` may also provide the Gemini variables; it was not overwritten. The example is safe to commit; the real `secrets.toml` is ignored.

## Streamlit Community Cloud steps (manual; no deployment performed)

1. First obtain written authorization to host the four policy-derived embedding artifacts. Choose GitHub repository visibility and authorize the repository only after reviewing staged files. Do not add original PDFs unless separately permitted. `.env`, `.venv`, caches, Chroma and `secrets.toml` remain excluded.
2. After authorized source is pushed by the owner, sign in at Streamlit Community Cloud and choose **Create app**. Select the authorized repository, branch, root directory, and `streamlit_app.py` as the main file. Select Python **3.11** in advanced settings.
3. In the deployment **Advanced settings → Secrets** field, enter TOML with `GEMINI_API_KEY` and `GEMINI_MODEL = "gemini-3.5-flash-lite"`. Put the real key only in the hosted secrets field. Use an existing Google AI Studio key on its available free tier; do not attach/enable paid billing. Free quota/rate limits depend on the account and may change.
4. Deploy, wait for dependency/model initialization, and verify the generated app URL, one financial answer, follow-up, citation and `/health`-equivalent vector startup log. Streamlit displays the actual public URL in its app workspace; none exists yet.

Official deployment and secrets docs: [deploy an app](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app), [secrets management](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management).

## Remaining blockers / caveats

- No GitHub push or Cloud app was created. The project currently has no authorized GitHub remote. Deployment is blocked until the owner approves GitHub authorization/repository visibility and confirms permission for policy-derived metadata/embeddings.
- Streamlit Community Cloud's actual cold-start memory, model download duration and dependency resolution were not measured. Local RSS is comfortably under the approximate 2.7 GB target but is not a guarantee for hosted conditions.
- Cloud local disk is ephemeral; each clean process can rebuild the index from precomputed artifacts and redownload model weights. No persistent external storage is configured.
- The app retains prototype session/auth controls. Streamlit `session_state` is per browser session and RAG IDs are unique, but this is not production authentication or durable conversation storage.
- The configured Gemini free quota was not inspected; no billing was enabled or changed. Stop here for authorization.
