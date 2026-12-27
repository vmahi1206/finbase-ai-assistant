#!/bin/sh
set -eu

mkdir -p "$VECTOR_STORE_DIR" "$HF_HOME"
if [ ! -f "$VECTOR_STORE_DIR/chroma.sqlite3" ]; then
  echo "Initializing ChromaDB from checked-in precomputed embeddings (no embedding model run)."
  python backend/scripts/build_vector_store.py \
    --embeddings-dir "$EMBEDDINGS_DIR" \
    --persistence-dir "$VECTOR_STORE_DIR" \
    --collection-name finbase_financial_kb
fi

exec python -m uvicorn backend.app.main:app --host 0.0.0.0 --port "${PORT:-7860}" --workers 1
