# Deployment Guide

## Hugging Face Docker Space — recommended lower-cost option

This app fits Hugging Face's **CPU Basic** hardware listed in official docs: 2 vCPU, 16 GB RAM, 50 GB ephemeral disk, $0 hardware hourly. However, official Spaces docs say creating/running a Docker Space on a personal account requires **Hugging Face PRO ($9/month)**. Thus it is lower-cost, but **not fully free**. Free accounts can use free Static Spaces, which cannot run this FastAPI/RAG backend. For a personal take-home app, use PRO + CPU Basic only if the owner approves the subscription.

Use one container: Node 22 builds the existing Vite frontend; Python/FastAPI serves its static assets and all existing API routes from the same origin on port 7860. The production API client uses relative URLs (local Vite development retains its localhost backend default). CPU-only PyTorch, one Uvicorn worker, and numerical thread limits are configured. No GPU is needed. HF container runtime runs as UID 1000; Docker copies app files with appropriate ownership.

CPU/RAM/disk are sufficient by a wide margin for the measured local package footprint (~1.69 GB site-packages), 1,254-vector Chroma store and two small MiniLM-family models. The Space's disk is **ephemeral**: Chroma is rebuilt on start from saved embeddings, and Hugging Face models may be downloaded again after container restarts/sleep. The existing Space sleeps after roughly 48 hours of inactivity and wakes on a visitor. Official docs constrain outbound requests to ports 80/443/8080; model downloads and Gemini HTTPS use 443. The container must bind the port declared in Space metadata (`app_port: 7860`). No fixed startup timeout was identified in the reviewed docs; initial package build/model downloads remain unverified and can take several minutes.

### Runtime artifacts

The minimal checked-in/authorized inputs to rebuild Chroma without embedding generation are:

- `backend/data/embeddings/embeddings.npy` (~1.93 MB)
- `backend/data/embeddings/embedding_metadata.jsonl` (~1.40 MB; also used to build BM25)
- `backend/data/embeddings/embedding_manifest.json`
- `backend/data/embeddings/embedding_summary.json`

The six PDFs and processed-document copies are not required at runtime. The existing Chroma DB is optional because `build_vector_store.py` reconstructs it from those aligned precomputed files on each fresh Space start. The embedding metadata contains policy-derived content; these files remain ignored locally until written permission confirms they may be hosted. Prefer a **Protected** Space (PRO; source private, app URL public) rather than a Public Space. Protected hosting does not replace dataset-owner permission.

### Exact manual steps (only after authorization)

1. Sign into Hugging Face; activate/confirm PRO only if approved. Choose **Create new Space**; set the chosen Space owner/name, select **Protected** visibility, and select **Docker** SDK. Choose **CPU Basic**, not a paid upgraded CPU/GPU. Example proposed public URL shape: `https://<owner>-<space-name>.hf.space` (confirm actual `HF_SPACE_HOST` in runtime/settings).
2. In the Space repository, use the prepared root `README.md` Space metadata (`sdk: docker`, `app_port: 7860`) and Dockerfile. Add only code approved for publication/hosting. Do not upload `.env`, `.venv`, `node_modules`, local caches or the API key.
3. After explicit written authorization for policy-derived data, upload the four listed embedding artifacts under `backend/data/embeddings/`. They are small files; Hugging Face's repository web UI or authenticated Git push can be used. Do not upload the original PDFs unless separately authorized.
4. In Space **Settings → Variables and secrets**, add a **Secret** named `GEMINI_API_KEY` with the user's credential. Keep it runtime-only. Add `GEMINI_MODEL=gemini-3.5-flash-lite` as a non-secret variable if desired; never set a Vite variable to the Gemini key.
5. Commit/push authorized files to the Space repository. Wait for the Docker build and app to reach Running. Open the generated `https://<owner>-<space-name>.hf.space` URL. Check `/health` (1,254 vectors), UI load, one chat, citation and follow-up. New visitor wakes a sleeping free CPU Space.

One authorized Git upload path after Space creation (PowerShell; fill placeholders and review every staged path):

```powershell
$source = 'C:\Users\<you>\OneDrive\Documents\finbase-customer-support-assistant\finbase-customer-support-assistant'
git clone 'https://huggingface.co/spaces/<owner>/<space-name>' .\finbase-space
Copy-Item "$source\Dockerfile", "$source\.dockerignore", "$source\.gitignore", "$source\README.md" .\finbase-space\
New-Item -ItemType Directory -Force .\finbase-space\backend | Out-Null
Copy-Item "$source\backend\requirements.txt" .\finbase-space\backend\
Copy-Item "$source\backend\app" .\finbase-space\backend\ -Recurse -Force
New-Item -ItemType Directory -Force .\finbase-space\backend\scripts, .\finbase-space\backend\data\embeddings, .\finbase-space\scripts | Out-Null
Copy-Item "$source\backend\scripts\build_vector_store.py" .\finbase-space\backend\scripts\
Copy-Item "$source\backend\data\embeddings\embeddings.npy", "$source\backend\data\embeddings\embedding_metadata.jsonl", "$source\backend\data\embeddings\embedding_manifest.json", "$source\backend\data\embeddings\embedding_summary.json" .\finbase-space\backend\data\embeddings\
Copy-Item "$source\frontend" .\finbase-space\ -Recurse -Force
Copy-Item "$source\scripts\container_entrypoint.sh" .\finbase-space\scripts\
Set-Location .\finbase-space
git add Dockerfile .dockerignore .gitignore README.md backend/requirements.txt backend/app backend/scripts/build_vector_store.py frontend scripts/container_entrypoint.sh
git add -f backend/data/embeddings/embeddings.npy backend/data/embeddings/embedding_metadata.jsonl backend/data/embeddings/embedding_manifest.json backend/data/embeddings/embedding_summary.json
git diff --cached --check
git diff --cached --stat
git status --short
# Only after checking the staged files and authorization:
git commit -m "Deploy FinBase on Hugging Face Spaces"
git push
```

No Space, secret, upload or public URL has been created by this work.

## Earlier Render/Vercel alternative

The split Vercel + Render Docker option remains available if paid persistent hosting is preferred. Render pricing pages checked 2026-12-27 list 2 CPU/4 GB (`2c-4g`) at $85/month and a 5 GB disk at $1.25/month (~$86.25/month before tax/usage). Vercel Hobby lists $0/month for qualifying personal use. Gemini API charges are additional. See `render.yaml`; nothing was purchased.

## Runtime data and model handling

The six runtime policy files are not needed by the running API after preprocessing. The required artifacts are `backend/data/embeddings/embeddings.npy` plus `embedding_metadata.jsonl`, `embedding_manifest.json`, and `embedding_summary.json`. On first container start, `scripts/container_entrypoint.sh` reconstructs Chroma from those **precomputed embeddings** on the persistent disk if `chroma.sqlite3` does not exist; no model embedding generation is performed. The app then opens the existing collection, loads the MiniLM embedding model and cross-encoder from Hugging Face (CPU), and uses Gemini remotely. Hugging Face files cache under `/var/data/huggingface`.

This path is reproducible only when the precomputed artifacts are included in the authorized deployment source. They contain policy-derived text/metadata and are Git-ignored pending permission. After written permission, add the required files explicitly (for example, `git add -f backend/data/embeddings/embeddings.npy backend/data/embeddings/embedding_metadata.jsonl backend/data/embeddings/embedding_manifest.json backend/data/embeddings/embedding_summary.json`). The six source PDFs and assignment files are also ignored. If permissions prohibit source inclusion, a private artifact store/volume-transfer procedure must be agreed before deploying.

## Files prepared

- Root `Dockerfile`: Node 22 frontend build stage plus Python 3.11 CPU-only backend, UID 1000, one-worker entrypoint.
- Root `.dockerignore`: excludes local tools/caches/secrets and policy PDFs while retaining authorized runtime embeddings.
- `scripts/container_entrypoint.sh`: creates Chroma from saved embeddings when needed, then starts Uvicorn on `PORT` or 7860.
- `render.yaml`: Render Docker service, persistent disk, health endpoint and secret prompts.
- `frontend/vercel.json`: retained for the alternate Vercel deployment.
- `backend/app/core/config.py` / `backend/app/main.py`: port and data paths configurable; explicitly configured CORS origins are authoritative.

Backend requirements are not fully version-locked (several entries in `backend/requirements.txt` are unpinned). The Dockerfile selects CPU-only PyTorch, but the built image has not been validated: Docker CLI/daemon are not installed here. A clean Space build is a manual gate; if dependency resolution fails, create and validate a Linux/Python 3.11 lock without changing model choices.

## Environment variables

Configure these through provider secret/environment settings, not source or Vite client code:

- Required backend secret: `GEMINI_API_KEY`
- Required backend: `GEMINI_MODEL=gemini-3.5-flash-lite`, `VECTOR_STORE_DIR=/home/user/app/backend/vector_store`, `EMBEDDINGS_DIR=/home/user/app/backend/data/embeddings`, `FRONTEND_DIST_DIR=/home/user/app/frontend/dist`, `HF_HOME=/home/user/.cache/huggingface`
- Space metadata declares `app_port: 7860`; entrypoint reads `PORT` if supplied, binds `0.0.0.0`, and starts one worker.
- Same-origin production frontend leaves `VITE_API_BASE_URL` unset. Local Vite uses `http://127.0.0.1:8000`. An explicitly supplied frontend base URL overrides this behavior.
- E1 condition-companion default remains off; do not set `CONDITION_AWARE_CONTEXT_ENABLED=true` without a separately approved evaluation.

No `.env` is copied into the image. Same-origin Space traffic does not require a production CORS allowlist.

## Manual deployment sequence (after approvals)

Follow the Hugging Face sequence above. For GitHub/source staging use the authorization-gated instructions in `docs/phase13_14_handoff.md`; Space upload and GitHub push are separate decisions. If permission is absent, do not upload policy-derived files.

Pricing references checked 2026-12-27: [Render compute and disk](https://render.com/pricing), [Vercel plans](https://vercel.com/pricing). These are indicative provider-listed rates, before tax/usage and subject to change.

Local Docker smoke command (not run; Docker CLI is unavailable):

```powershell
docker build -t finbase-api .
docker run --rm -p 7860:7860 --env-file .env finbase-api
```

The first run downloads models and seeds Chroma in the ephemeral container; the Space rebuilds the index from precomputed artifacts after restart. Backend/frontend tests, Vite build and static-route smoke checks passed locally; the Docker build/container runtime remain unverified because Docker is unavailable.

## Security and operational cautions

The application is a prototype with in-memory sessions and prototype protection/rate limiting. Before public exposure, require production-grade authentication/abuse controls, privacy review, logging redaction, secrets management and retention policy. Do not enable broad CORS, commit `.env`, bake credentials into Docker, or put Gemini credentials in Vercel.
