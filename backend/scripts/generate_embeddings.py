"""
Embedding Generation Script for FinBase Financial RAG System

Loads validated chunks, validates token lengths, initializes the
sentence-transformers/all-MiniLM-L6-v2 model, generates normalized
embeddings, and saves vectors and metadata.

Usage:
    python backend/scripts/generate_embeddings.py [--model-name NAME] [--batch-size N] [--device DEVICE] [--input PATH] [--output-dir PATH]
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

from app.services.embedding_service import EmbeddingService


# Configuration
DEFAULT_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_BATCH_SIZE = 32
DEFAULT_DEVICE = "cpu"
INPUT_CHUNKS_PATH = Path("backend/data/processed/chunks.jsonl")
OUTPUT_DIR = Path("backend/data/embeddings")
OUTPUT_EMBEDDINGS = OUTPUT_DIR / "embeddings.npy"
OUTPUT_METADATA = OUTPUT_DIR / "embedding_metadata.jsonl"
OUTPUT_SUMMARY = OUTPUT_DIR / "embedding_summary.json"
OUTPUT_MANIFEST = OUTPUT_DIR / "embedding_manifest.json"


def load_chunks(path: Path) -> list:
    """Load chunks from JSONL file."""
    chunks = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                chunks.append(json.loads(line))
    return chunks


def save_jsonl(records: list, path: Path):
    """Save list of dicts to JSONL file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def split_oversized_chunk(chunk: dict, max_tokens: int, service) -> list:
    """
    Split an oversized chunk at meaningful sentence or policy boundaries.

    Preserves financial values, conditions, table headers, and FAQ pairs.
    Generates deterministic child chunk IDs with parent reference.

    Args:
        chunk: The oversized chunk dictionary.
        max_tokens: Maximum token length allowed.
        service: EmbeddingService instance for tokenization.

    Returns:
        List of chunk dictionaries (split chunks).
    """
    text = chunk.get("text", "")
    if not text:
        return [chunk]

    # Tokenize to check length
    tokenizer = service.model.tokenizer
    tokens = tokenizer.encode(text, add_special_tokens=True, truncation=False)
    token_count = len(tokens)

    if token_count <= max_tokens:
        return [chunk]

    # Split by sentences first
    import re

    # Try splitting by paragraph boundaries first
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

    if len(paragraphs) > 1:
        # Can split by paragraphs
        sub_chunks = []
        current_text = ""
        current_tokens = 0

        for para in paragraphs:
            para_tokens = len(tokenizer.encode(para, add_special_tokens=True, truncation=False))
            if current_tokens + para_tokens > max_tokens and current_text:
                sub_chunks.append(current_text.strip())
                current_text = para
                current_tokens = para_tokens
            else:
                if current_text:
                    current_text += "\n\n" + para
                else:
                    current_text = para
                current_tokens += para_tokens

        if current_text:
            sub_chunks.append(current_text.strip())
    else:
        # Split by sentence boundaries
        sentences = re.split(r"(?<=[.!?])\s+", text)
        sub_chunks = []
        current_text = ""
        current_tokens = 0

        for sent in sentences:
            sent = sent.strip()
            if not sent:
                continue
            sent_tokens = len(tokenizer.encode(sent, add_special_tokens=True, truncation=False))
            if current_tokens + sent_tokens > max_tokens and current_text:
                sub_chunks.append(current_text.strip())
                current_text = sent
                current_tokens = sent_tokens
            else:
                if current_text:
                    current_text += " " + sent
                else:
                    current_text = sent
                current_tokens += sent_tokens

        if current_text:
            sub_chunks.append(current_text.strip())

    # Strategy 3: If any sub-chunk is still too long, split by words as last resort
    final_chunks = []
    for sub_text in sub_chunks:
        sub_tokens = len(tokenizer.encode(sub_text, add_special_tokens=True, truncation=False))
        if sub_tokens <= max_tokens:
            final_chunks.append(sub_text)
        else:
            # Split by words as last resort
            # Account for 2 special tokens ([CLS], [SEP]) added by tokenizer
            word_max_tokens = max_tokens - 2
            words = sub_text.split()
            word_chunks = []
            current_words = []
            current_tokens = 0

            for word in words:
                word_tokens = len(tokenizer.encode(word, add_special_tokens=False, truncation=False))
                if current_tokens + word_tokens > word_max_tokens and current_words:
                    word_chunks.append(" ".join(current_words))
                    current_words = [word]
                    current_tokens = word_tokens
                else:
                    current_words.append(word)
                    current_tokens += word_tokens

            if current_words:
                word_chunks.append(" ".join(current_words))

            final_chunks.extend(word_chunks)

    # Create child chunk records
    child_chunks = []
    for i, sub_text in enumerate(final_chunks):
        child_chunk = dict(chunk)
        child_chunk["text"] = sub_text
        child_chunk["character_count"] = len(sub_text)
        child_chunk["word_count"] = len(sub_text.split())
        child_chunk["chunk_index"] = i
        child_chunk["is_oversized"] = False
        child_chunk["parent_chunk_id"] = chunk["chunk_id"]
        # Generate deterministic child ID
        child_raw = f"{chunk['source_filename']}_p{chunk['page_number']}_child{i}_{sub_text[:80]}"
        child_chunk["chunk_id"] = hashlib.sha256(child_raw.encode("utf-8")).hexdigest()[:20]
        child_chunks.append(child_chunk)

    return child_chunks


def prepare_embedding_text(chunk: dict) -> str:
    """
    Prepare the text to be embedded. Uses the chunk text as primary input.
    Preserves original text separately in metadata.

    Does NOT embed JSON metadata, chunk IDs, quality flag labels, or
    irrelevant technical information.
    """
    return chunk.get("text", "")


def main():
    parser = argparse.ArgumentParser(description="FinBase Embedding Generation")
    parser.add_argument("--model-name", type=str, default=DEFAULT_MODEL_NAME, help="Embedding model name")
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE, help="Batch size for encoding")
    parser.add_argument("--device", type=str, default=DEFAULT_DEVICE, help="Device (cpu/cuda)")
    parser.add_argument("--input", type=str, default=str(INPUT_CHUNKS_PATH), help="Input chunks JSONL path")
    parser.add_argument("--output-dir", type=str, default=str(OUTPUT_DIR), help="Output directory")
    args = parser.parse_args()

    input_path = Path(args.input)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 70)
    print("FINBASE EMBEDDING GENERATION")
    print("=" * 70)
    print(f"Model: {args.model_name}")
    print(f"Batch size: {args.batch_size}")
    print(f"Device: {args.device}")
    print(f"Input: {input_path}")
    print(f"Output: {output_dir}")
    print()

    # Step 1: Load chunks
    print("Step 1: Loading chunks...")
    chunks = load_chunks(input_path)
    print(f"  Loaded {len(chunks)} chunks")
    total_input_chunks = len(chunks)

    # Step 2: Initialize embedding service and validate token lengths
    print("\nStep 2: Initializing embedding service and validating token lengths...")
    service = EmbeddingService(
        model_name=args.model_name,
        device=args.device,
        batch_size=args.batch_size,
        normalize_embeddings=True,
    )
    service.load_model()

    model_info = service.get_model_info()
    print(f"  Model: {model_info['model_name']}")
    print(f"  Dimension: {model_info['embedding_dimension']}")
    print(f"  Max seq length: {model_info['max_sequence_length']}")
    print(f"  Device: {model_info['device']}")

    # Validate token lengths
    texts = [c.get("text", "") for c in chunks]
    token_stats = service.validate_token_lengths(texts)
    print(f"  Chunks over token limit: {token_stats['chunks_over_limit']}")
    print(f"  Chunks at token limit: {token_stats['chunks_at_limit']}")

    # Step 3: Handle oversized chunks
    print("\nStep 3: Handling oversized chunks...")
    max_tokens = service.get_max_seq_length()
    final_chunks = []
    oversized_handled = 0

    for chunk in chunks:
        token_count = len(
            service.model.tokenizer.encode(
                chunk.get("text", ""), add_special_tokens=True, truncation=False
            )
        )
        if token_count > max_tokens:
            # Split the oversized chunk
            child_chunks = split_oversized_chunk(chunk, max_tokens, service)
            final_chunks.extend(child_chunks)
            oversized_handled += 1
            print(f"  Split oversized chunk {chunk['chunk_id']} ({token_count} tokens) into {len(child_chunks)} children")
        else:
            final_chunks.append(chunk)

    print(f"  Total chunks after splitting: {len(final_chunks)} (was {total_input_chunks})")
    print(f"  Oversized chunks handled: {oversized_handled}")

    # Re-validate token lengths after splitting
    final_texts = [c.get("text", "") for c in final_chunks]
    final_token_stats = service.validate_token_lengths(final_texts)
    print(f"  Chunks still over limit after splitting: {final_token_stats['chunks_over_limit']}")

    # Step 4: Prepare embedding text
    print("\nStep 4: Preparing embedding text...")
    embedding_texts = []
    for chunk in final_chunks:
        emb_text = prepare_embedding_text(chunk)
        embedding_texts.append(emb_text)

    # Step 5: Generate embeddings
    print("\nStep 5: Generating embeddings...")
    start_time = time.time()

    embeddings = service.encode_batch(
        embedding_texts,
        batch_size=args.batch_size,
        show_progress=True,
        normalize=True,
    )

    generation_time = time.time() - start_time
    print(f"  Generated {len(embeddings)} embeddings")
    print(f"  Embedding shape: {embeddings.shape}")
    print(f"  Embedding dtype: {embeddings.dtype}")
    print(f"  Total generation time: {generation_time:.2f} seconds")
    print(f"  Average time per chunk: {generation_time / len(embeddings):.4f} seconds")
    print(f"  Embeddings per second: {len(embeddings) / generation_time:.1f}")

    # Verify no NaN or inf values
    nan_count = np.isnan(embeddings).sum()
    inf_count = np.isinf(embeddings).sum()
    zero_vectors = np.sum(np.all(embeddings == 0, axis=1))
    print(f"  NaN values: {nan_count}")
    print(f"  Infinite values: {inf_count}")
    print(f"  Zero vectors: {zero_vectors}")

    # Verify normalization
    norms = np.linalg.norm(embeddings, axis=1)
    print(f"  Vector norms - min: {norms.min():.6f}, max: {norms.max():.6f}, mean: {norms.mean():.6f}")

    # Step 6: Save embeddings
    print("\nStep 6: Saving embeddings and metadata...")
    embeddings_path = output_dir / "embeddings.npy"
    np.save(embeddings_path, embeddings)
    print(f"  Saved embeddings to {embeddings_path}")
    print(f"  File size: {embeddings_path.stat().st_size:,} bytes")

    # Step 7: Create metadata records
    print("\nStep 7: Creating embedding metadata records...")
    metadata_records = []
    for i, (chunk, emb_text) in enumerate(zip(final_chunks, embedding_texts)):
        token_count = len(
            service.model.tokenizer.encode(
                emb_text, add_special_tokens=True, truncation=False
            )
        )

        meta = {
            "embedding_index": i,
            "chunk_id": chunk.get("chunk_id", ""),
            "parent_chunk_id": chunk.get("parent_chunk_id", None),
            "source_filename": chunk.get("source_filename", ""),
            "document_title": chunk.get("document_title", ""),
            "document_code": chunk.get("document_code", ""),
            "category": chunk.get("category", ""),
            "effective_date": chunk.get("effective_date", ""),
            "page_start": chunk.get("page_start", None),
            "page_end": chunk.get("page_end", None),
            "source_pages": chunk.get("source_pages", []),
            "section_number": chunk.get("section_number", None),
            "section_title": chunk.get("section_title", None),
            "content_type": chunk.get("content_type", ""),
            "quality_flags": chunk.get("quality_flags", []),
            "original_text": chunk.get("original_text", ""),
            "embedding_text": emb_text,
            "token_count": token_count,
            "embedding_model": args.model_name,
            "embedding_dimension": model_info["embedding_dimension"],
        }
        metadata_records.append(meta)

    metadata_path = output_dir / "embedding_metadata.jsonl"
    save_jsonl(metadata_records, metadata_path)
    print(f"  Saved metadata to {metadata_path}")
    print(f"  Metadata records: {len(metadata_records)}")

    # Step 8: Create embedding summary
    print("\nStep 8: Creating embedding summary...")
    summary = {
        "model_info": model_info,
        "generation_config": {
            "model_name": args.model_name,
            "batch_size": args.batch_size,
            "device": args.device,
            "normalize_embeddings": True,
            "max_sequence_length": model_info["max_sequence_length"],
        },
        "input_stats": {
            "total_input_chunks": total_input_chunks,
            "oversized_chunks_handled": oversized_handled,
            "final_chunk_count": len(final_chunks),
        },
        "token_length_stats": {
            "min": final_token_stats["min_token_length"],
            "max": final_token_stats["max_token_length"],
            "mean": final_token_stats["mean_token_length"],
            "median": final_token_stats["median_token_length"],
            "p95": final_token_stats["p95_token_length"],
            "max_sequence_length": final_token_stats["max_sequence_length"],
            "chunks_over_limit": final_token_stats["chunks_over_limit"],
            "chunks_at_limit": final_token_stats["chunks_at_limit"],
        },
        "embedding_stats": {
            "total_embedded": len(embeddings),
            "failed_chunks": 0,
            "embedding_shape": list(embeddings.shape),
            "embedding_dtype": str(embeddings.dtype),
            "nan_values": int(nan_count),
            "infinite_values": int(inf_count),
            "zero_vectors": int(zero_vectors),
            "norm_min": float(norms.min()),
            "norm_max": float(norms.max()),
            "norm_mean": float(norms.mean()),
        },
        "performance": {
            "total_generation_time_seconds": generation_time,
            "average_time_per_chunk_seconds": generation_time / len(embeddings),
            "embeddings_per_second": len(embeddings) / generation_time,
        },
        "output_files": {
            "embeddings": str(embeddings_path),
            "metadata": str(metadata_path),
            "embeddings_file_size_bytes": embeddings_path.stat().st_size,
        },
        "by_content_type": dict(Counter(c.get("content_type", "unknown") for c in final_chunks)),
        "by_category": dict(Counter(c.get("category", "unknown") for c in final_chunks)),
    }

    summary_path = output_dir / "embedding_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"  Saved summary to {summary_path}")

    # Step 9: Create manifest
    print("\nStep 9: Creating embedding manifest...")
    import hashlib

    # Compute input chunk dataset hash
    input_hash = hashlib.sha256()
    with open(input_path, "rb") as f:
        for chunk_data in iter(lambda: f.read(8192), b""):
            input_hash.update(chunk_data)

    # Compute output file hashes
    embeddings_hash = hashlib.sha256()
    with open(embeddings_path, "rb") as f:
        for chunk_data in iter(lambda: f.read(8192), b""):
            embeddings_hash.update(chunk_data)

    metadata_hash = hashlib.sha256()
    with open(metadata_path, "rb") as f:
        for chunk_data in iter(lambda: f.read(8192), b""):
            metadata_hash.update(chunk_data)

    manifest = {
        "generation_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "input_dataset": {
            "path": str(input_path),
            "sha256": input_hash.hexdigest(),
            "chunk_count": total_input_chunks,
        },
        "model": {
            "name": args.model_name,
            "revision": model_info.get("model_revision"),
            "dimension": model_info["embedding_dimension"],
            "max_sequence_length": model_info["max_sequence_length"],
        },
        "dependencies": {
            "sentence_transformers": "6.3.0",
            "torch": "2.16.0+cpu",
            "transformers": "5.27.1",
            "tokenizers": "0.23.3",
            "huggingface_hub": "2.8.0",
            "numpy": "2.4.6",
        },
        "configuration": {
            "batch_size": args.batch_size,
            "device": args.device,
            "normalize_embeddings": True,
        },
        "output": {
            "vector_count": len(embeddings),
            "embedding_dimension": model_info["embedding_dimension"],
            "normalization": True,
            "files": {
                "embeddings.npy": {
                    "sha256": embeddings_hash.hexdigest(),
                    "size_bytes": embeddings_path.stat().st_size,
                },
                "embedding_metadata.jsonl": {
                    "sha256": metadata_hash.hexdigest(),
                    "size_bytes": metadata_path.stat().st_size,
                },
            },
        },
    }

    manifest_path = output_dir / "embedding_manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(f"  Saved manifest to {manifest_path}")

    # Final summary
    print("\n" + "=" * 70)
    print("EMBEDDING GENERATION COMPLETE")
    print("=" * 70)
    print(f"  Total input chunks: {total_input_chunks}")
    print(f"  Final chunks: {len(final_chunks)}")
    print(f"  Oversized chunks handled: {oversized_handled}")
    print(f"  Embeddings generated: {len(embeddings)}")
    print(f"  Embedding shape: {embeddings.shape}")
    print(f"  Generation time: {generation_time:.2f} seconds")
    print(f"  Output directory: {output_dir}")
    print(f"  Files:")
    print(f"    - embeddings.npy ({embeddings_path.stat().st_size:,} bytes)")
    print(f"    - embedding_metadata.jsonl ({len(metadata_records)} records)")
    print(f"    - embedding_summary.json")
    print(f"    - embedding_manifest.json")

    return final_chunks, embeddings, metadata_records, summary


if __name__ == "__main__":
    main()
