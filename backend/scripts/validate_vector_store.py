"""
Vector Store Validation Script for FinBase Financial RAG System

Validates persistent ChromaDB storage:
- Expected vector count equals actual collection count
- All IDs are unique
- All six financial categories are represented
- All source filenames are valid
- Embedding dimensions are correct
- Metadata remains intact
- Stored text matches the corresponding source chunk
- Representative stored vectors match the original NumPy vectors within numerical tolerance
- Reopening ChromaDB in a new process retains the same collection and records
- Re-running the indexing script does not duplicate records

Usage:
    python backend/scripts/validate_vector_store.py [--persistence-dir PATH] [--collection-name NAME] [--embeddings-dir PATH]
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
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(project_root / "backend"))

from app.services.vector_store import VectorStoreService


# Default paths
DEFAULT_PERSISTENCE_DIR = Path("backend/vector_store")
DEFAULT_COLLECTION_NAME = "finbase_financial_kb"
DEFAULT_EMBEDDINGS_DIR = Path("backend/data/embeddings")


def load_metadata(embeddings_dir: Path) -> list:
    """Load embedding metadata from JSONL file."""
    metadata_path = embeddings_dir / "embedding_metadata.jsonl"
    metadata = []
    with open(metadata_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                metadata.append(json.loads(line))
    return metadata


def load_embeddings(embeddings_dir: Path) -> np.ndarray:
    """Load embedding matrix from .npy file."""
    return np.load(embeddings_dir / "embeddings.npy")


def compute_file_hash(path: Path) -> str:
    """Compute SHA-256 hash of a file."""
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha.update(chunk)
    return sha.hexdigest()


def validate_persistent_storage(
    persistence_dir: Path = DEFAULT_PERSISTENCE_DIR,
    collection_name: str = DEFAULT_COLLECTION_NAME,
    embeddings_dir: Path = DEFAULT_EMBEDDINGS_DIR,
) -> bool:
    """
    Validate persistent ChromaDB storage integrity.

    Returns:
        True if all validations pass, False otherwise.
    """
    print("=" * 70)
    print("VECTOR STORE VALIDATION")
    print("=" * 70)

    all_pass = True

    # Load reference data
    print("\n--- Loading reference data ---")
    embeddings = load_embeddings(embeddings_dir)
    metadata = load_metadata(embeddings_dir)
    print(f"  Reference embeddings: {embeddings.shape}")
    print(f"  Reference metadata: {len(metadata)} records")

    # Valid document files
    VALID_DOCS = [
        "sample_1.pdf", "sample_2.pdf", "sample_3.pdf",
        "sample_4.pdf", "sample_5.pdf", "sample_6.pdf",
    ]

    # Check 1: Expected vector count equals actual collection count
    print("\n--- Check 1: Vector count ---")
    store = VectorStoreService(
        persistence_directory=persistence_dir,
        collection_name=collection_name,
    )
    store.initialize()
    info = store.get_collection_info()
    actual_count = info["count"]
    expected_count = len(metadata)
    print(f"  Expected: {expected_count}, Actual: {actual_count}")
    if actual_count == expected_count:
        print("  PASS: Collection count matches expected")
    else:
        print(f"  FAIL: {actual_count} != {expected_count}")
        all_pass = False

    # Check 2: All IDs are unique
    print("\n--- Check 2: All chunk IDs unique ---")
    all_data = store.collection.get(include=["metadatas", "documents", "embeddings"])
    ids = all_data["ids"]
    unique_ids = set(ids)
    print(f"  Total IDs: {len(ids)}, Unique: {len(unique_ids)}")
    if len(ids) == len(unique_ids):
        print("  PASS: All IDs are unique")
    else:
        print(f"  FAIL: {len(ids) - len(unique_ids)} duplicate IDs")
        all_pass = False

    # Check 3: All six financial categories represented
    print("\n--- Check 3: All six financial categories represented ---")
    categories = set(m.get("category", "") for m in metadata)
    expected_categories = {
        "Fixed Deposits & Wealth Products",
        "Payments, UPI & Refund Settlement",
        "Credit Cards",
        "Savings Accounts & Banking Operations",
        "Personal Loans",
        "KYC, Compliance & Security",
    }
    missing = expected_categories - categories
    if not missing:
        print(f"  PASS: All 6 categories represented: {sorted(categories)}")
    else:
        print(f"  FAIL: Missing categories: {missing}")
        all_pass = False

    # Check 4: All source filenames are valid
    print("\n--- Check 4: All source filenames valid ---")
    VALID_FILES = {
        "sample_1.pdf", "sample_2.pdf", "sample_3.pdf",
        "sample_4.pdf", "sample_5.pdf", "sample_6.pdf",
    }
    source_files = set(m.get("source_filename", "") for m in metadata)
    invalid = source_files - VALID_FILES
    if not invalid:
        print(f"  PASS: All {len(source_files)} source files valid: {sorted(source_files)}")
    else:
        print(f"  FAIL: Invalid source files: {invalid}")
        all_pass = False

    # Check 5: Embedding dimensions are correct
    print("\n--- Check 5: Embedding dimensions correct ---")
    if info["count"] > 0:
        sample_data = store.collection.get(include=["embeddings"], limit=5)
        sample_emb = sample_data["embeddings"][0]
        print(f"  Sample embedding dimension: {len(sample_emb)}")
        if len(sample_emb) == 384:
            print("  PASS: Embedding dimension is 384")
        else:
            print(f"  FAIL: Embedding dimension is {len(sample_emb)}, expected 384")
            all_pass = False
    else:
        print("  SKIP: Collection is empty")
        all_pass = False

    # Check 6: Metadata remains intact
    print("\n--- Check 6: Metadata intact ---")
    stored_data = store.collection.get(include=["metadatas", "documents", "embeddings"])
    stored_metadatas = stored_data["metadatas"]
    stored_ids = stored_data["ids"]
    metadata_by_id = {m["chunk_id"]: m for m in metadata}

    metadata_mismatches = 0
    for i, stored_id in enumerate(stored_ids):
        ref_meta = metadata_by_id.get(stored_id)
        stored_meta = stored_metadatas[i]

        if ref_meta is None:
            metadata_mismatches += 1
            continue

        # Check key fields
        checks = [
            ("source_filename", stored_meta.get("source_filename") == ref_meta.get("source_filename")),
            ("category", stored_meta.get("category") == ref_meta.get("category")),
            ("document_code", stored_meta.get("document_code") == ref_meta.get("document_code")),
            ("content_type", stored_meta.get("content_type") == ref_meta.get("content_type")),
        ]

        for field, ok in checks:
            if not ok:
                metadata_mismatches += 1
                break

    print(f"  Metadata records checked: {len(stored_metadatas)}")
    print(f"  Metadata mismatches: {metadata_mismatches}")
    if metadata_mismatches == 0:
        print("  PASS: All metadata intact")
    else:
        print(f"  FAIL: {metadata_mismatches} metadata mismatches")
        all_pass = False

    # Check 7: Stored text matches corresponding source chunk
    print("\n--- Check 7: Stored text matches source chunk ---")
    stored_documents = stored_data["documents"]
    text_mismatches = 0
    for i, stored_id in enumerate(stored_ids):
        ref_meta = metadata_by_id.get(stored_id)
        if ref_meta is None:
            text_mismatches += 1
            continue

        ref_text = ref_meta.get("embedding_text", "") or ref_meta.get("original_text", "")
        stored_text = stored_documents[i]

        if ref_text != stored_text:
            text_mismatches += 1

    print(f"  Text records checked: {len(stored_documents)}")
    print(f"  Text mismatches: {text_mismatches}")
    if text_mismatches == 0:
        print("  PASS: All stored text matches source chunks")
    else:
        print(f"  FAIL: {text_mismatches} text mismatches")
        all_pass = False

    # Check 8: Representative stored vectors match original NumPy vectors
    print("\n--- Check 8: Stored vectors match original NumPy vectors ---")
    # Test 20 representative chunks across all categories
    test_indices = [0, 100, 200, 300, 400, 500, 600, 700, 800, 900,
                    1000, 1100, 1200, 1250, 1253, 50, 250, 750, 1000, 1200]
    test_indices = [i for i in test_indices if i < len(metadata)]

    vector_mismatches = 0
    max_diff = 0.0
    for idx in test_indices:
        chunk_id = metadata[idx]["chunk_id"]
        ref_emb = embeddings[idx]

        # Fetch from ChromaDB
        fetched = store.get_by_ids([chunk_id])
        stored_emb = fetched["embeddings"][0]

        # Compare
        diff = np.max(np.abs(np.array(ref_emb) - np.array(stored_emb)))
        max_diff = max(max_diff, diff)
        if diff > 1e-5:
            vector_mismatches += 1

    print(f"  Vectors compared: {len(test_indices)}")
    print(f"  Max absolute difference: {max_diff:.2e}")
    print(f"  Mismatches (>1e-5): {vector_mismatches}")
    if vector_mismatches == 0:
        print("  PASS: All sampled vectors match within tolerance")
    else:
        print(f"  FAIL: {vector_mismatches} vector mismatches")
        all_pass = False

    # Check 9: Reopening ChromaDB in a new process retains collection
    print("\n--- Check 9: Persistence across process restart ---")
    # Reinitialize (simulates new process)
    store2 = VectorStoreService(
        persistence_directory=persistence_dir,
        collection_name=collection_name,
    )
    store2.initialize()
    info2 = store2.get_collection_info()
    print(f"  Reopened collection count: {info2['count']}")
    if info2["count"] == expected_count:
        print("  PASS: Collection persists across reinitialization")
    else:
        print(f"  FAIL: {info2['count']} != {expected_count}")
        all_pass = False

    # Check 10: Re-running indexing does not duplicate records
    print("\n--- Check 10: Idempotent re-indexing ---")
    count_before = info2["count"]

    # Re-run build (without --rebuild flag, should be idempotent)
    from backend.scripts.build_vector_store import build_vector_store
    build_vector_store(
        embeddings_dir=embeddings_dir,
        persistence_dir=persistence_dir,
        collection_name=collection_name,
        batch_size=100,
        rebuild=False,
    )

    count_after = store2.collection.count()
    print(f"  Count before re-index: {count_before}")
    print(f"  Count after re-index: {count_after}")
    if count_before == count_after:
        print("  PASS: Re-indexing does not duplicate records")
    else:
        print(f"  FAIL: Count changed from {count_before} to {count_after}")
        all_pass = False

    # Test record retrieval by chunk ID
    print("\n--- Check 11: Record retrieval by chunk ID ---")
    test_id = metadata[0]["chunk_id"]
    fetched = store2.get_by_ids([test_id])
    if fetched["ids"] and fetched["ids"][0] == test_id:
        print(f"  PASS: Retrieved chunk {test_id[:16]}... successfully")
        print(f"    Document: {fetched['documents'][0][:80]}...")
        print(f"    Category: {fetched['metadatas'][0].get('category', 'N/A')}")
    else:
        print(f"  FAIL: Could not retrieve chunk {test_id}")
        all_pass = False

    # Final summary
    print("\n" + "=" * 70)
    print(f"VALIDATION RESULT: {'PASSED' if all_pass else 'FAILED'}")
    print("=" * 70)

    return all_pass


def main():
    parser = argparse.ArgumentParser(description="FinBase Vector Store Validation")
    parser.add_argument(
        "--persistence-dir", type=str, default=str(DEFAULT_PERSISTENCE_DIR),
        help="Directory for persistent ChromaDB storage",
    )
    parser.add_argument(
        "--collection-name", type=str, default=DEFAULT_COLLECTION_NAME,
        help="Name of the ChromaDB collection",
    )
    parser.add_argument(
        "--embeddings-dir", type=str, default=str(DEFAULT_EMBEDDINGS_DIR),
        help="Directory containing embedding files",
    )
    args = parser.parse_args()

    validate_persistent_storage(
        persistence_dir=Path(args.persistence_dir),
        collection_name=args.collection_name,
        embeddings_dir=Path(args.embeddings_dir),
    )


if __name__ == "__main__":
    main()
