"""
Vector Store Build Script for FinBase Financial RAG System

Loads existing embedding matrix and metadata, validates alignment,
initializes ChromaDB, inserts/upserts vectors in batches, and generates
manifest and summary files.

Usage:
    python backend/scripts/build_vector_store.py [--embeddings-dir PATH] [--persistence-dir PATH] [--collection-name NAME] [--batch-size N] [--rebuild]

Default execution is idempotent: re-running does not duplicate records.
"""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from collections import Counter

import numpy as np

# Add project root to path
project_root = Path.cwd()
sys.path.insert(0, str(project_root / "backend"))

from app.services.vector_store import VectorStoreService


# Default paths
DEFAULT_EMBEDDINGS_DIR = Path("backend/data/embeddings")
DEFAULT_PERSISTENCE_DIR = Path("backend/vector_store")
DEFAULT_COLLECTION_NAME = "finbase_financial_kb"
DEFAULT_BATCH_SIZE = 100


def load_embeddings(embeddings_dir: Path) -> tuple:
    """
    Load embedding matrix and metadata from the embeddings directory.

    Returns:
        Tuple of (embeddings_array, metadata_list, manifest_dict, summary_dict).
    """
    embeddings_path = embeddings_dir / "embeddings.npy"
    metadata_path = embeddings_dir / "embedding_metadata.jsonl"
    manifest_path = embeddings_dir / "embedding_manifest.json"
    summary_path = embeddings_dir / "embedding_summary.json"

    embeddings = np.load(embeddings_path)

    metadata = []
    with open(metadata_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                metadata.append(json.loads(line))

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    with open(summary_path, "r", encoding="utf-8") as f:
        summary = json.load(f)

    return embeddings, metadata, manifest, summary


def prepare_metadata_for_chromadb(metadata: list) -> list:
    """
    Prepare metadata records for ChromaDB compatibility.

    ChromaDB has limitations on metadata value types:
    - None values are not supported; omit or serialize as empty string
    - Lists are not supported directly; serialize as JSON strings
    - Numeric values (int, float) are supported
    - Strings are supported
    - Booleans are supported

    Args:
        metadata: List of metadata dictionaries from embedding_metadata.jsonl.

    Returns:
        List of ChromaDB-compatible metadata dictionaries.
    """
    prepared = []

    for record in metadata:
        prepared_record = {}

        # String fields - preserve as-is, omit if None
        for field in [
            "chunk_id", "parent_chunk_id", "source_filename", "document_title",
            "document_code", "category", "effective_date", "section_number",
            "section_title", "content_type", "embedding_model",
        ]:
            value = record.get(field)
            if value is not None:
                prepared_record[field] = str(value)

        # Numeric fields - preserve as-is, omit if None
        for field in [
            "embedding_index", "page_start", "page_end", "token_count",
            "embedding_dimension",
        ]:
            value = record.get(field)
            if value is not None:
                prepared_record[field] = value

        # source_pages: list -> JSON string
        source_pages = record.get("source_pages")
        if source_pages is not None:
            prepared_record["source_pages"] = json.dumps(source_pages, ensure_ascii=False)

        # quality_flags: list -> JSON string, also create boolean flag for unreliable content
        quality_flags = record.get("quality_flags", [])
        if quality_flags and isinstance(quality_flags, list):
            prepared_record["quality_flags"] = json.dumps(quality_flags, ensure_ascii=False)
            # Create boolean flags for genuinely unreliable financial content
            # Valid Indian number formatting is NOT classified as unreliable
            unreliable_flags = [
                f for f in quality_flags
                if f not in ("comma_separated_large_number", "isolated_percentage")
            ]
            prepared_record["has_unreliable_content"] = len(unreliable_flags) > 0
        else:
            prepared_record["quality_flags"] = json.dumps([], ensure_ascii=False)
            prepared_record["has_unreliable_content"] = False

        # square_rupee_flags: create boolean
        srf = record.get("square_rupee_flags", 0)
        prepared_record["has_square_rupee_issue"] = srf > 0 if isinstance(srf, (int, float)) else False

        # embedding_text: preserve separately when it differs from original text
        embedding_text = record.get("embedding_text", "")
        original_text = record.get("original_text", "")
        prepared_record["embedding_text"] = embedding_text if embedding_text else original_text

        prepared.append(prepared_record)

    return prepared


def compute_collection_hash(ids: list, embeddings: np.ndarray) -> str:
    """
    Compute a deterministic hash for the collection contents.
    """
    sha = hashlib.sha256()
    for cid, emb in zip(ids, embeddings):
        sha.update(cid.encode("utf-8"))
        sha.update(str(len(emb)).encode("utf-8"))
        sha.update(np.array(emb, dtype=np.float32).tobytes())
    return sha.hexdigest()


def build_vector_store(
    embeddings_dir: Path = DEFAULT_EMBEDDINGS_DIR,
    persistence_dir: Path = DEFAULT_PERSISTENCE_DIR,
    collection_name: str = DEFAULT_COLLECTION_NAME,
    batch_size: int = DEFAULT_BATCH_SIZE,
    rebuild: bool = False,
) -> dict:
    """
    Build the persistent ChromaDB vector store from existing embeddings.

    Steps:
    1. Load embedding matrix and metadata
    2. Validate matrix-to-metadata alignment
    3. Verify the embedding manifest
    4. Initialize ChromaDB PersistentClient
    5. Insert or upsert vectors in batches
    6. Verify collection count
    7. Generate manifest and summary

    Args:
        embeddings_dir: Directory containing embedding files.
        persistence_dir: Directory for persistent ChromaDB storage.
        collection_name: Name of the ChromaDB collection.
        batch_size: Number of records to insert per batch.
        rebuild: If True, delete and recreate the collection.

    Returns:
        Dictionary with build results and statistics.
    """
    print("=" * 70)
    print("FINBASE VECTOR STORE BUILD")
    print("=" * 70)
    print(f"Embeddings dir: {embeddings_dir}")
    print(f"Persistence dir: {persistence_dir}")
    print(f"Collection name: {collection_name}")
    print(f"Batch size: {batch_size}")
    print(f"Rebuild: {rebuild}")
    print()

    # Step 1: Load embeddings and metadata
    print("Step 1: Loading embeddings and metadata...")
    embeddings, metadata, manifest, summary = load_embeddings(embeddings_dir)
    print(f"  Embeddings shape: {embeddings.shape}")
    print(f"  Metadata records: {len(metadata)}")
    print(f"  Manifest vector count: {manifest['output']['vector_count']}")

    # Step 2: Validate alignment
    print("\nStep 2: Validating matrix-to-metadata alignment...")
    if embeddings.shape[0] != len(metadata):
        raise ValueError(
            f"Embedding matrix has {embeddings.shape[0]} rows but "
            f"metadata has {len(metadata)} records"
        )
    print(f"  PASS: {embeddings.shape[0]} embeddings match {len(metadata)} metadata records")

    # Verify manifest
    manifest_vector_count = manifest["output"]["vector_count"]
    if manifest_vector_count != len(metadata):
        raise ValueError(
            f"Manifest vector count ({manifest_vector_count}) != metadata records ({len(metadata)})"
        )
    print(f"  PASS: Manifest vector count ({manifest_vector_count}) matches metadata")

    # Step 3: Initialize ChromaDB
    print("\nStep 3: Initializing ChromaDB PersistentClient...")
    store = VectorStoreService(
        persistence_directory=persistence_dir,
        collection_name=collection_name,
        distance_metric="cosine",
        expected_dimension=embeddings.shape[1],
    )

    if rebuild:
        store.reset_collection()
    else:
        store.initialize()

    existing_count = store.collection.count()
    print(f"  Existing collection count: {existing_count}")

    if existing_count > 0 and not rebuild:
        print(f"  Collection already has {existing_count} records. Skipping insertion (idempotent).")
        print("  Use --rebuild to force recreation.")
        indexing_time = 0.0
    else:
        # Step 4: Prepare metadata for ChromaDB
        print("\nStep 4: Preparing metadata for ChromaDB...")
        prepared_metadata = prepare_metadata_for_chromadb(metadata)

        # Step 5: Insert vectors in batches
        print(f"\nStep 5: Inserting vectors in batches of {batch_size}...")
        start_time = time.time()

        ids = [m["chunk_id"] for m in metadata]
        embeddings_list = embeddings.tolist()
        documents = [m.get("embedding_text", "") or m.get("original_text", "") for m in metadata]

        store.add_embeddings(
            ids=ids,
            embeddings=embeddings_list,
            documents=documents,
            metadatas=prepared_metadata,
            batch_size=batch_size,
        )

        indexing_time = time.time() - start_time
        print(f"  Indexing completed in {indexing_time:.2f} seconds")

    # Step 6: Verify collection count
    print("\nStep 6: Verifying collection count...")
    info = store.get_collection_info()
    print(f"  Collection count: {info['count']}")
    print(f"  Expected: {len(metadata)}")

    if info["count"] != len(metadata):
        raise ValueError(
            f"Collection count ({info['count']}) != expected ({len(metadata)})"
        )
    print("  PASS: Collection count matches expected")

    # Step 7: Validate integrity
    print("\nStep 7: Validating collection integrity...")
    validation = store.validate_integrity()
    print(f"  ID unique: {validation['id_unique']}")
    print(f"  Dimensions consistent: {validation['dimensions_consistent']}")
    print(f"  Metadata complete: {validation['metadata_complete']}")

    if not validation["id_unique"]:
        raise ValueError("Duplicate IDs found in collection")
    if not validation["dimensions_consistent"]:
        raise ValueError("Embedding dimensions inconsistent")

    # Step 8: Generate manifest and summary
    print("\nStep 8: Generating manifest and summary...")

    # Compute collection hash
    collection_hash = compute_collection_hash(
        [m["chunk_id"] for m in metadata],
        embeddings,
    )

    # Compute persistence directory size
    persistence_size = 0
    if persistence_dir.exists():
        for f in persistence_dir.rglob("*"):
            if f.is_file():
                persistence_size += f.stat().st_size

    vector_store_summary = {
        "build_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "collection_name": collection_name,
        "persistence_directory": str(persistence_dir),
        "distance_metric": "cosine",
        "embedding_dimension": embeddings.shape[1],
        "total_vectors": len(metadata),
        "indexing_time_seconds": indexing_time if existing_count == 0 or rebuild else 0.0,
        "embeddings_per_second": len(metadata) / (indexing_time if indexing_time > 0 else 1),
        "persistence_size_bytes": persistence_size,
        "collection_hash": collection_hash,
        "source_embedding_model": manifest["model"]["name"],
        "source_embedding_dimension": manifest["model"]["dimension"],
        "categories": dict(Counter(m.get("category", "") for m in metadata)),
        "content_types": dict(Counter(m.get("content_type", "") for m in metadata)),
        "validation": validation,
    }

    summary_path = embeddings_dir / "vector_store_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(vector_store_summary, f, indent=2, ensure_ascii=False)
    print(f"  Saved summary to {summary_path}")

    vector_store_manifest = {
        "build_timestamp": vector_store_summary["build_timestamp"],
        "collection_name": collection_name,
        "persistence_directory": str(persistence_dir),
        "distance_metric": "cosine",
        "embedding_dimension": embeddings.shape[1],
        "total_vectors": len(metadata),
        "collection_hash": collection_hash,
        "source_embedding_manifest": {
            "model_name": manifest["model"]["name"],
            "model_revision": manifest["model"].get("model_revision"),
            "input_dataset_hash": manifest["input_dataset"]["sha256"],
        },
        "output_files": {
            "chroma_db_directory": str(persistence_dir),
            "vector_store_summary.json": str(summary_path),
        },
    }

    manifest_path_out = embeddings_dir / "vector_store_manifest.json"
    with open(manifest_path_out, "w", encoding="utf-8") as f:
        json.dump(vector_store_manifest, f, indent=2, ensure_ascii=False)
    print(f"  Saved manifest to {manifest_path_out}")

    # Final summary
    print("\n" + "=" * 70)
    print("VECTOR STORE BUILD COMPLETE")
    print("=" * 70)
    print(f"  Total vectors: {len(metadata)}")
    print(f"  Collection name: {collection_name}")
    print(f"  Persistence directory: {persistence_dir}")
    print(f"  Indexing time: {indexing_time if existing_count == 0 or rebuild else 0.0:.2f} seconds")
    print(f"  Persistence size: {persistence_size:,} bytes")
    print(f"  Categories: {dict(Counter(m.get('category', '') for m in metadata))}")
    print(f"  Content types: {dict(Counter(m.get('content_type', '') for m in metadata))}")

    return vector_store_summary


def main():
    parser = argparse.ArgumentParser(description="FinBase Vector Store Build")
    parser.add_argument(
        "--embeddings-dir", type=str, default=str(DEFAULT_EMBEDDINGS_DIR),
        help="Directory containing embedding files",
    )
    parser.add_argument(
        "--persistence-dir", type=str, default=str(DEFAULT_PERSISTENCE_DIR),
        help="Directory for persistent ChromaDB storage",
    )
    parser.add_argument(
        "--collection-name", type=str, default=DEFAULT_COLLECTION_NAME,
        help="Name of the ChromaDB collection",
    )
    parser.add_argument(
        "--batch-size", type=int, default=DEFAULT_BATCH_SIZE,
        help="Number of records to insert per batch",
    )
    parser.add_argument(
        "--rebuild", action="store_true",
        help="Delete and recreate the collection (not idempotent)",
    )
    args = parser.parse_args()

    build_vector_store(
        embeddings_dir=Path(args.embeddings_dir),
        persistence_dir=Path(args.persistence_dir),
        collection_name=args.collection_name,
        batch_size=args.batch_size,
        rebuild=args.rebuild,
    )


if __name__ == "__main__":
    main()
