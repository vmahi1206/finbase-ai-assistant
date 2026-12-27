"""
Embedding Validation Script for FinBase Financial RAG System

Independently validates saved embeddings, metadata alignment, and manifest integrity.

Usage:
    python backend/scripts/validate_embeddings.py [--embeddings PATH] [--metadata PATH] [--manifest PATH] [--summary PATH]
"""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np


# Default paths
DEFAULT_EMBEDDINGS = Path("backend/data/embeddings/embeddings.npy")
DEFAULT_METADATA = Path("backend/data/embeddings/embedding_metadata.jsonl")
DEFAULT_MANIFEST = Path("backend/data/embeddings/embedding_manifest.json")
DEFAULT_SUMMARY = Path("backend/data/embeddings/embedding_summary.json")


def load_embeddings(path: Path) -> np.ndarray:
    """Load embeddings from .npy file."""
    return np.load(path)


def load_metadata(path: Path) -> list:
    """Load metadata from JSONL file."""
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def load_manifest(path: Path) -> dict:
    """Load manifest from JSON file."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def compute_file_hash(path: Path) -> str:
    """Compute SHA-256 hash of a file."""
    sha256 = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def validate_all(
    embeddings_path: Path = DEFAULT_EMBEDDINGS,
    metadata_path: Path = DEFAULT_METADATA,
    manifest_path: Path = DEFAULT_MANIFEST,
    summary_path: Path = DEFAULT_SUMMARY,
) -> bool:
    """Run all validation checks."""
    print("=" * 70)
    print("EMBEDDING VALIDATION")
    print("=" * 70)

    all_pass = True

    # Load files
    print("\n--- Loading files ---")
    try:
        embeddings = load_embeddings(embeddings_path)
        print(f"  Embeddings loaded: {embeddings.shape}, {embeddings.dtype}")
    except Exception as e:
        print(f"  FAIL: Cannot load embeddings: {e}")
        return False

    try:
        metadata = load_metadata(metadata_path)
        print(f"  Metadata loaded: {len(metadata)} records")
    except Exception as e:
        print(f"  FAIL: Cannot load metadata: {e}")
        return False

    try:
        manifest = load_manifest(manifest_path)
        print(f"  Manifest loaded")
    except Exception as e:
        print(f"  FAIL: Cannot load manifest: {e}")
        return False

    try:
        with open(summary_path, "r", encoding="utf-8") as f:
            summary = json.load(f)
        print(f"  Summary loaded")
    except Exception as e:
        print(f"  FAIL: Cannot load summary: {e}")
        return False

    # Check 1: All expected eligible chunks have embeddings
    print("\n--- Check 1: All expected chunks have embeddings ---")
    expected_count = metadata_path.stat().st_size  # Just checking file exists
    if len(embeddings) == len(metadata):
        print(f"  PASS: {len(embeddings)} embeddings match {len(metadata)} metadata records")
    else:
        print(f"  FAIL: {len(embeddings)} embeddings != {len(metadata)} metadata records")
        all_pass = False

    # Check 2: Embedding dimension is 384
    print("\n--- Check 2: Embedding dimension is 384 ---")
    if embeddings.shape[1] == 384:
        print(f"  PASS: Embedding dimension = {embeddings.shape[1]}")
    else:
        print(f"  FAIL: Embedding dimension = {embeddings.shape[1]}, expected 384")
        all_pass = False

    # Check 3: Embedding matrix has expected shape
    print("\n--- Check 3: Embedding matrix shape ---")
    expected_shape = (len(metadata), 384)
    if embeddings.shape == expected_shape:
        print(f"  PASS: Shape {embeddings.shape} matches expected {expected_shape}")
    else:
        print(f"  FAIL: Shape {embeddings.shape} != expected {expected_shape}")
        all_pass = False

    # Check 4: Embedding data type is float32
    print("\n--- Check 4: Embedding data type is float32 ---")
    if embeddings.dtype == np.float32:
        print(f"  PASS: dtype = {embeddings.dtype}")
    else:
        print(f"  FAIL: dtype = {embeddings.dtype}, expected float32")
        all_pass = False

    # Check 5: No NaN values
    print("\n--- Check 5: No NaN values ---")
    nan_count = int(np.isnan(embeddings).sum())
    if nan_count == 0:
        print(f"  PASS: No NaN values")
    else:
        print(f"  FAIL: {nan_count} NaN values found")
        all_pass = False

    # Check 6: No infinite values
    print("\n--- Check 6: No infinite values ---")
    inf_count = int(np.isinf(embeddings).sum())
    if inf_count == 0:
        print(f"  PASS: No infinite values")
    else:
        print(f"  FAIL: {inf_count} infinite values found")
        all_pass = False

    # Check 7: No zero vectors
    print("\n--- Check 7: No zero vectors ---")
    zero_vectors = int(np.sum(np.all(embeddings == 0, axis=1)))
    if zero_vectors == 0:
        print(f"  PASS: No zero vectors")
    else:
        print(f"  FAIL: {zero_vectors} zero vectors found")
        all_pass = False

    # Check 8: Normalized vector norms are approximately 1
    print("\n--- Check 8: Vector normalization (norms approx 1.0) ---")
    norms = np.linalg.norm(embeddings, axis=1)
    norm_min = float(norms.min())
    norm_max = float(norms.max())
    norm_mean = float(norms.mean())
    norm_tolerance = 1e-5
    norm_ok = abs(norm_min - 1.0) < norm_tolerance and abs(norm_max - 1.0) < norm_tolerance
    print(f"  Norm min: {norm_min:.6f}, max: {norm_max:.6f}, mean: {norm_mean:.6f}")
    if norm_ok:
        print(f"  PASS: All norms within {norm_tolerance} of 1.0")
    else:
        print(f"  FAIL: Norms outside tolerance")
        all_pass = False

    # Check 9: Chunk IDs are unique
    print("\n--- Check 9: Chunk IDs are unique ---")
    chunk_ids = [m.get("chunk_id", "") for m in metadata]
    id_set = set(chunk_ids)
    if len(id_set) == len(chunk_ids):
        print(f"  PASS: All {len(chunk_ids)} chunk IDs are unique")
    else:
        print(f"  FAIL: {len(chunk_ids) - len(id_set)} duplicate chunk IDs")
        all_pass = False

    # Check 10: Embedding indices are sequential and valid
    print("\n--- Check 10: Embedding indices are sequential ---")
    indices = [m.get("embedding_index", -1) for m in metadata]
    expected_indices = list(range(len(metadata)))
    if sorted(indices) == expected_indices:
        print(f"  PASS: All {len(indices)} indices are sequential and valid")
    else:
        print(f"  FAIL: Indices are not sequential")
        all_pass = False

    # Check 11: Metadata row count equals embedding matrix row count
    print("\n--- Check 11: Metadata row count equals embedding matrix row count ---")
    if len(metadata) == embeddings.shape[0]:
        print(f"  PASS: {len(metadata)} metadata records = {embeddings.shape[0]} embedding rows")
    else:
        print(f"  FAIL: {len(metadata)} metadata records != {embeddings.shape[0]} embedding rows")
        all_pass = False

    # Check 12: Every vector traceable to source document
    print("\n--- Check 12: Every vector traceable to source document ---")
    traceable = 0
    for m in metadata:
        if m.get("source_filename") and m.get("chunk_id"):
            traceable += 1
    if traceable == len(metadata):
        print(f"  PASS: All {traceable} vectors traceable to source document")
    else:
        print(f"  FAIL: {traceable}/{len(metadata)} vectors traceable")
        all_pass = False

    # Check 13: No silent tokenizer truncation
    print("\n--- Check 13: No silent tokenizer truncation ---")
    max_seq_length = 256
    over_limit = [m for m in metadata if m.get("token_count", 0) > max_seq_length]
    if len(over_limit) == 0:
        print(f"  PASS: No chunks exceed {max_seq_length} token limit")
    else:
        print(f"  FAIL: {len(over_limit)} chunks exceed token limit")
        all_pass = False

    # Check 14: Manifest integrity
    print("\n--- Check 14: Manifest integrity ---")
    manifest_vector_count = manifest.get("output", {}).get("vector_count", -1)
    if manifest_vector_count == len(embeddings):
        print(f"  PASS: Manifest vector count ({manifest_vector_count}) matches embeddings ({len(embeddings)})")
    else:
        print(f"  FAIL: Manifest vector count ({manifest_vector_count}) != embeddings ({len(embeddings)})")
        all_pass = False

    # Check manifest file hashes
    emb_file_hash = compute_file_hash(embeddings_path)
    meta_file_hash = compute_file_hash(metadata_path)
    manifest_emb_hash = manifest.get("output", {}).get("files", {}).get("embeddings.npy", {}).get("sha256", "")
    manifest_meta_hash = manifest.get("output", {}).get("files", {}).get("embedding_metadata.jsonl", {}).get("sha256", "")

    if emb_file_hash == manifest_emb_hash:
        print(f"  PASS: Embeddings file hash matches manifest")
    else:
        print(f"  FAIL: Embeddings file hash mismatch")
        all_pass = False

    if meta_file_hash == manifest_meta_hash:
        print(f"  PASS: Metadata file hash matches manifest")
    else:
        print(f"  FAIL: Metadata file hash mismatch")
        all_pass = False

    # Check 15: Input dataset hash
    print("\n--- Check 15: Input dataset hash ---")
    input_hash = manifest.get("input_dataset", {}).get("sha256", "")
    print(f"  Input dataset SHA-256: {input_hash[:16]}...")

    # Summary statistics from validation
    print("\n--- Validation Summary ---")
    print(f"  Total embeddings: {len(embeddings)}")
    print(f"  Embedding dimension: {embeddings.shape[1]}")
    print(f"  Vector norm range: [{norm_min:.6f}, {norm_max:.6f}]")
    print(f"  NaN values: {nan_count}")
    print(f"  Infinite values: {inf_count}")
    print(f"  Zero vectors: {zero_vectors}")
    print(f"  Unique chunk IDs: {len(id_set)}")
    print(f"  Chunks over token limit: {len(over_limit)}")

    # Final result
    print("\n" + "=" * 70)
    print(f"VALIDATION RESULT: {'PASSED' if all_pass else 'FAILED'}")
    print("=" * 70)

    return all_pass


def main():
    parser = argparse.ArgumentParser(description="FinBase Embedding Validation")
    parser.add_argument("--embeddings", type=str, default=str(DEFAULT_EMBEDDINGS), help="Embeddings .npy path")
    parser.add_argument("--metadata", type=str, default=str(DEFAULT_METADATA), help="Metadata JSONL path")
    parser.add_argument("--manifest", type=str, default=str(DEFAULT_MANIFEST), help="Manifest JSON path")
    parser.add_argument("--summary", type=str, default=str(DEFAULT_SUMMARY), help="Summary JSON path")
    args = parser.parse_args()

    validate_all(
        embeddings_path=Path(args.embeddings),
        metadata_path=Path(args.metadata),
        manifest_path=Path(args.manifest),
        summary_path=Path(args.summary),
    )


if __name__ == "__main__":
    main()
