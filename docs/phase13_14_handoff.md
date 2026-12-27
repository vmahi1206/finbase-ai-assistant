# Phase 13 & 14 Handoff — Deployment Preparation and Documentation

## Completed locally

- Added `README.md`, `docs/deployment_guide.md`, this handoff, `Dockerfile`, `.dockerignore`, `render.yaml`, `frontend/vercel.json`, and `scripts/container_entrypoint.sh`.
- Updated `backend/app/core/config.py` for provider `PORT`, configurable vector/embedding paths, and exact production CORS behavior. Updated `backend/app/main.py` to use configured data paths.
- Adjusted `.gitignore`: removed broad JSON/JSONL ignores so evaluation evidence can be versioned; retained local secrets, caches, venvs, dependencies and vector-store exclusion; ignored only identified root scratch outputs.
- Deployment index reconstruction uses existing `embeddings.npy` and metadata through `build_vector_store.py`. It does not regenerate embeddings. `gemini-3.5-flash-lite`, E1 and Phase 11 citation/validation behavior remain unchanged.

## Verification / resource notes

- Reused Phase 12 evidence (11 backend tests, 9 frontend tests, production build pass); no RAG evaluation or new chat calls were run for these phases.
- Existing local Chroma persistence is 6 files / **12,463,992 bytes**, collection has 1,254 vectors. Precomputed embedding matrix is **1,926,272 bytes**; aligned metadata is about 1.4 MB. Six source PDFs remain untouched.
- The existing virtualenv `site-packages` is about **1.69 GB**. This reflects the CPU ML/PyTorch dependency footprint; first hosted model download/cache time was not measured. Clean Docker image build is unverified because Docker is unavailable, and `backend/requirements.txt` is not fully version-locked.
- Runtime requires the two CPU transformer models (`all-MiniLM-L6-v2`, `cross-encoder/ms-marco-MiniLM-L6-v2`), CPU PyTorch, Chroma and the Gemini service. Recommend at least 4 GB RAM, preferably 8 GB headroom; 5 GB persistent disk for models and Chroma. Model cache cold startup can take several minutes; no clean-host measurement was made.
- Recommended topology: Vercel static frontend + Render Docker backend with persistent disk. Render `2c-4g` (4 GB RAM) and 5 GB disk are configured. Provider pricing checked 2026-12-27 lists these at $85/month + $1.25/month; Vercel Hobby lists $0/month for personal projects. Gemini API usage/taxes are extra. No login, service, payment or deployment was performed.
- Docker build/runtime and hosted health check were not executed. Local tests/build are reused, not repeated.

## GitHub and publication blockers

- Git status shows the project as untracked (no initial commit or remote was observed). Do not blindly add everything.
- `.env`, `.venv`, `node_modules`, caches, vector-store data, supplied policy PDFs, assignment materials and precomputed embedding artifacts are ignored. The existing 1,254-vector Chroma files can be reconstructed from precomputed embeddings and metadata if authorized; after written permission, force-add only the required precomputed embedding files (no Chroma DB upload is needed).
- Assignment instructions and six provided PDFs do not establish public redistribution rights. Embedding metadata contains policy-derived content. Obtain written permission before making the repository public or publishing these artifacts. Also choose public/private repository visibility and review all staged files for secrets.
- No remote or public application URL exists. GitHub authorization and deployment account configuration require the owner.

## Exact preparation commands (after permission)

First inspect and stage intentionally; `git add -A` is not recommended until reviewing all files:

```powershell
git status --short
git check-ignore -v .env .venv frontend/node_modules backend/vector_store
git add README.md .dockerignore .env.example .gitignore Dockerfile render.yaml backend/app backend/scripts frontend tests scripts docs
# Only after written data permission:
git add -f backend/data/embeddings/embeddings.npy backend/data/embeddings/embedding_metadata.jsonl backend/data/embeddings/embedding_manifest.json backend/data/embeddings/embedding_summary.json
git diff --cached --check
git diff --cached --stat
git status --short
```

After approved evaluation/source assets are selected, add them explicitly and inspect staged diffs. Then (only after the user chooses repository, visibility and confirms authorization):

```powershell
git add <approved-source-and-evaluation-paths>
git diff --cached --check
git diff --cached --stat
git commit -m "Prepare FinBase deployment and submission documentation"
git remote add origin <authorized-github-repository-url>
git push -u origin <approved-branch>
```

No GitHub repository/remote has been created or pushed by this phase.

## Exact deployment commands (after account/data approvals)

```powershell
docker build -t finbase-api .
docker run --rm -p 8000:8000 --env-file .env -v finbase-data:/var/data finbase-api
```

The local Docker command is unverified because Docker is unavailable. The prior Render/Vercel procedure remains an alternate option in `docs/deployment_guide.md`; Hugging Face Docker Space is now the lower-cost recommendation if PRO and data permissions are approved. No hosting command has been run.

## Phase 15 readiness

**Local preparation ready; public deployment is blocked** pending written publication/hosting permission for policy-derived artifacts, owner authorization for a Hugging Face account/PRO subscription and Protected Space, and addition of the Gemini secret. If spending is not approved, Docker Space deployment cannot proceed on a personal free account. After those decisions, Phase 15 can perform the authorized upload and hosted smoke check. Do not claim a public URL until verified.

## Phase 13 alternative investigation — Hugging Face Spaces

- Current official docs list CPU Basic as **2 vCPU, 16 GB RAM, 50 GB ephemeral disk, $0 compute/hour**. Docker SDK Spaces nevertheless require Hugging Face **PRO ($9/month personal account)**; therefore this is not entirely free. The free Static Space cannot run FastAPI. The app is computationally feasible on CPU Basic. The Space sleeps after roughly 48 hours idle; ephemeral Chroma/cache can be rebuilt/re-downloaded.
- Prepared the existing root Dockerfile for a Node 22 production frontend build and Python 3.11 FastAPI serving both UI and API on same-origin port 7860. README now has Space Docker metadata; API client defaults to relative URLs for production, local dev remains unchanged. Entry point uses one worker and numerical thread caps. Precomputed embeddings remain the only source for rebuilding the 1,254-vector Chroma collection; no embeddings were regenerated.
- Minimum sensitive runtime inputs are four files under `backend/data/embeddings/`: `embeddings.npy`, `embedding_metadata.jsonl`, `embedding_manifest.json`, `embedding_summary.json`. PDFs are not runtime-required. Embedding metadata includes policy text; files stay ignored until permission is confirmed. Recommend Protected Space (private source, public app URL, requires PRO).
- Official refs: [Spaces overview](https://huggingface.co/docs/hub/spaces-overview), [Docker Spaces](https://huggingface.co/docs/hub/spaces-sdks-docker), [Storage](https://huggingface.co/docs/hub/spaces-storage), [HF pricing](https://huggingface.co/pricing). Model/Gemini network access uses HTTPS; no fixed startup timeout was found in the docs reviewed.
- Backend regression after changes: **11 passed**. Frontend: **9 passed**; production Vite build passed. TestClient smoke served the built UI at `/`, an asset, an SPA direct link, and `/api/v1/categories`; `/api/not-a-route` stayed 404. Production bundle contains no localhost API base. No RAG evaluation or Gemini request was made.
- **Unverified:** Docker build/container startup not run because Docker is unavailable locally. No Space, secret, upload, or public URL exists.
- Manual sequence after authorization: create Space → Protected visibility → Docker SDK → CPU Basic; upload authorized repo code plus the four runtime artifacts; set `GEMINI_API_KEY` under Settings → Variables and secrets as a Secret and model variable to `gemini-3.5-flash-lite`; wait for build; verify the generated `https://<owner>-<space-name>.hf.space` and `/health` reports 1,254. This costs $9/month for PRO plus Gemini usage, not $0. No action has been taken on the user's account.
