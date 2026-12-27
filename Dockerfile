FROM node:22-bookworm-slim AS frontend-build
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    NUMEXPR_NUM_THREADS=1 \
    HF_HOME=/home/user/.cache/huggingface \
    VECTOR_STORE_DIR=/home/user/app/backend/vector_store \
    EMBEDDINGS_DIR=/home/user/app/backend/data/embeddings \
    FRONTEND_DIST_DIR=/home/user/app/frontend/dist

COPY backend/requirements.txt /tmp/backend-requirements.txt
# CPU-only torch avoids CUDA/GPU wheels on a CPU host.
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch \
    && pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -r /tmp/backend-requirements.txt \
    && useradd --create-home --uid 1000 user

WORKDIR /home/user/app
COPY --chown=user:user backend/ ./backend/
COPY --chown=user:user scripts/container_entrypoint.sh ./scripts/container_entrypoint.sh
COPY --from=frontend-build --chown=user:user /build/frontend/dist ./frontend/dist
RUN chmod +x ./scripts/container_entrypoint.sh \
    && mkdir -p /home/user/.cache/huggingface \
    && chown user:user /home/user/.cache/huggingface
USER user

EXPOSE 7860
CMD ["/home/user/app/scripts/container_entrypoint.sh"]
