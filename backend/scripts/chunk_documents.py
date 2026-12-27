"""
Document Chunking Execution Script for FinBase Financial Knowledge Base

Loads validated structured documents, applies section-aware, table-aware,
and FAQ-aware chunking, generates deterministic chunk IDs, preserves metadata,
validates chunks, and saves the final chunk dataset.

Usage:
    python backend/scripts/chunk_documents.py [--chunk-size N] [--chunk-overlap N]

Default: chunk-size=700, chunk-overlap=100
"""

import argparse
import json
import sys
import re
from pathlib import Path
from collections import Counter, defaultdict
import statistics

# Add project root to path
project_root = Path.cwd()
sys.path.insert(0, str(project_root / "backend"))

from app.services.document_chunker import DocumentChunker, split_text_with_financial_awareness


# Configuration
PROCESSED_DIR = Path("backend/data/processed")
STRUCTURED_JSONL = PROCESSED_DIR / "structured_documents.jsonl"
TABLES_JSONL = PROCESSED_DIR / "tables.jsonl"
HEADINGS_JSONL = PROCESSED_DIR / "headings.jsonl"

OUTPUT_CHUNKS_JSONL = PROCESSED_DIR / "chunks.jsonl"
OUTPUT_SUMMARY_JSON = PROCESSED_DIR / "chunking_summary.json"


def load_jsonl(path: Path) -> list:
    """Load JSONL file into list of dicts."""
    records = []
    if not path.exists():
        return records
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def save_jsonl(records: list, path: Path):
    """Save list of dicts to JSONL file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def has_faq_pairs(text: str) -> bool:
    """Check if text contains FAQ question-answer pairs."""
    faq_pattern = re.compile(r"Q\d+[:\.\-]\s*[^?]*\?")
    return bool(faq_pattern.search(text))


def run_chunking(chunk_size: int = 700, chunk_overlap: int = 100):
    """Main chunking execution function."""
    
    print("=" * 70)
    print("FINBASE DOCUMENT CHUNKING")
    print("=" * 70)
    print(f"Configuration: chunk_size={chunk_size}, chunk_overlap={chunk_overlap}")
    print()

    # Load validated structured documents
    print("Step 1: Loading validated structured documents...")
    structured_records = load_jsonl(STRUCTURED_JSONL)
    print(f"  Loaded {len(structured_records)} structured records")

    # Initialize chunker
    chunker = DocumentChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    all_chunks = []
    chunks_by_doc = Counter()
    chunks_by_category = Counter()
    chunks_by_type = Counter()
    faq_chunks = 0
    table_chunks = 0
    text_chunks = 0
    cross_page_chunks = 0
    chunks_with_flags = 0
    chunks_with_figures = 0
    empty_chunks = 0

    # Process each structured record
    print("\nStep 2: Applying chunking strategies...")
    for i, record in enumerate(structured_records):
        content_type = record.get("content_type", "page_section")
        text = record.get("cleaned_text", "") or record.get("original_text", "")

        if not text or not text.strip():
            empty_chunks += 1
            continue

        source_filename = record.get("source_filename", "")
        category = record.get("category", "")

        # Track document coverage
        chunks_by_doc[source_filename] += 1
        chunks_by_category[category] += 1

        # Determine chunking strategy based on content type
        if content_type == "table":
            # Table-aware chunking
            table_metadata = record.get("table_metadata", {})
            table_record = dict(record)
            table_record.update(table_metadata)
            table_chunks_result = chunker.chunk_table(table_record)
            all_chunks.extend(table_chunks_result)
            table_chunks += len(table_chunks_result)
            chunks_by_type["table"] += len(table_chunks_result)
            continue

        elif content_type == "page_section":
            # Check if this page contains FAQ pairs
            if has_faq_pairs(text):
                # FAQ-aware chunking for FAQ pairs
                faq_result = chunker.chunk_faq_pairs(text, record)
                all_chunks.extend(faq_result)
                faq_chunks += len(faq_result)
                chunks_by_type["faq"] += len(faq_result)

                # Also chunk remaining non-FAQ text section-aware
                # Extract non-FAQ portions by removing FAQ text
                faq_pattern = re.compile(r"Q\d+[:\.\-].+?(?=Q\d+[:\.\-]|$)", re.DOTALL)
                non_faq_text = faq_pattern.sub("", text).strip()
                if non_faq_text and len(non_faq_text) > 20:
                    # Create a temporary record for the non-FAQ portion
                    non_faq_record = dict(record)
                    non_faq_record["cleaned_text"] = non_faq_text
                    text_result = chunker.chunk_page_section(non_faq_record)
                    all_chunks.extend(text_result)
                    text_chunks += len(text_result)
                    chunks_by_type["text"] += len(text_result)
            else:
                # Section-aware text chunking
                text_result = chunker.chunk_page_section(record)
                all_chunks.extend(text_result)
                text_chunks += len(text_result)
                chunks_by_type["text"] += len(text_result)

    # Validate chunks
    print("\nStep 3: Validating chunks...")

    # Deduplicate chunks by chunk_id (keep first occurrence)
    seen_ids = set()
    unique_chunks = []
    duplicates_removed = 0
    for c in all_chunks:
        cid = c["chunk_id"]
        if cid in seen_ids:
            duplicates_removed += 1
            continue
        seen_ids.add(cid)
        unique_chunks.append(c)
    all_chunks = unique_chunks

    # Check for duplicate chunk IDs (should be 0 after dedup)
    chunk_ids = [c["chunk_id"] for c in all_chunks]
    id_counter = Counter(chunk_ids)
    duplicate_ids = {k: v for k, v in id_counter.items() if v > 1}
    exact_duplicates = duplicates_removed

    # Check for duplicate text content
    text_counter = Counter(c["text"] for c in all_chunks)
    duplicate_texts = {k: v for k, v in text_counter.items() if v > 1}

    # Check page references
    max_pages = {
        "sample_1.pdf": 25, "sample_2.pdf": 25, "sample_3.pdf": 26,
        "sample_4.pdf": 25, "sample_5.pdf": 26, "sample_6.pdf": 25,
    }
    invalid_pages = 0
    for c in all_chunks:
        src = c.get("source_filename", "")
        pg = c.get("page_number", 0)
        if src in max_pages and (pg < 1 or pg > max_pages[src]):
            invalid_pages += 1

    # Check for empty chunks
    empty_chunk_count = sum(1 for c in all_chunks if not c.get("text", "").strip())

    # Check for chunks with financial figures
    financial_pattern = re.compile(r"₹|\d+\.?\d*%|\d{1,2}/\d{1,2}/\d{4}")
    for c in all_chunks:
        if financial_pattern.search(c.get("text", "")):
            chunks_with_figures += 1

    # Check for chunks with quality flags
    for c in all_chunks:
        if c.get("quality_flags") or c.get("square_rupee_flags", 0) > 0:
            chunks_with_flags += 1

    # Count oversized chunks
    oversized = [c for c in all_chunks if c.get("is_oversized", False)]

    # Count very small chunks (< 50 chars)
    very_small = [c for c in all_chunks if len(c.get("text", "")) < 50]

    # Chunk length statistics
    char_counts = [c.get("character_count", 0) for c in all_chunks if c.get("text")]
    if char_counts:
        min_len = min(char_counts)
        max_len = max(char_counts)
        avg_len = statistics.mean(char_counts)
        median_len = statistics.median(char_counts)
        sorted_counts = sorted(char_counts)
        p95_idx = int(len(sorted_counts) * 0.95)
        p95_len = sorted_counts[min(p95_idx, len(sorted_counts) - 1)]
    else:
        min_len = max_len = avg_len = median_len = p95_len = 0

    # Cross-page chunks
    cross_page_chunks = sum(1 for c in all_chunks if len(c.get("source_pages", [])) > 1)

    # Metadata completeness
    required_fields = [
        "chunk_id", "source_filename", "document_title", "document_code",
        "category", "effective_date", "page_number", "content_type",
        "chunk_index", "text", "character_count", "word_count",
    ]
    metadata_complete = sum(
        1 for c in all_chunks
        if all(c.get(f) is not None and c.get(f, "") != "" for f in required_fields)
    )

    # Source coverage
    docs_represented = set(c.get("source_filename") for c in all_chunks)

    # Per-category chunk counts
    cat_chunk_counts = Counter(c.get("category", "") for c in all_chunks)

    # Sections covered
    sections_covered = set()
    for c in all_chunks:
        sn = c.get("section_number")
        st = c.get("section_title")
        if sn or st:
            sections_covered.add((sn, st))

    print(f"  Total chunks: {len(all_chunks)}")
    print(f"  Text chunks: {text_chunks}")
    print(f"  Table chunks: {table_chunks}")
    print(f"  FAQ chunks: {faq_chunks}")
    print(f"  Empty chunks: {empty_chunk_count}")
    print(f"  Duplicate chunk IDs: {len(duplicate_ids)}")
    print(f"  Duplicate text content: {len(duplicate_texts)}")
    print(f"  Invalid page references: {invalid_pages}")
    print(f"  Oversized chunks: {len(oversized)}")
    print(f"  Very small chunks: {len(very_small)}")
    print(f"  Cross-page chunks: {cross_page_chunks}")
    print(f"  Chunks with financial figures: {chunks_with_figures}")
    print(f"  Chunks with quality flags: {chunks_with_flags}")
    print(f"  Documents represented: {len(docs_represented)}")
    print(f"  Metadata complete: {metadata_complete}/{len(all_chunks)}")
    print(f"  Sections covered: {len(sections_covered)}")

    # Save chunks.jsonl
    print("\nStep 4: Saving chunks.jsonl...")
    save_jsonl(all_chunks, OUTPUT_CHUNKS_JSONL)
    print(f"  Saved {len(all_chunks)} chunks to {OUTPUT_CHUNKS_JSONL}")

    # Save chunking_summary.json
    print("\nStep 5: Saving chunking_summary.json...")
    summary = {
        "configuration": {
            "chunk_size": chunk_size,
            "chunk_overlap": chunk_overlap,
            "strategy": "section_aware_recursive",
        },
        "total_chunks": len(all_chunks),
        "chunks_by_document": dict(chunks_by_doc),
        "chunks_by_category": dict(chunks_by_category),
        "chunks_by_content_type": dict(chunks_by_type),
        "text_chunks": text_chunks,
        "table_chunks": table_chunks,
        "faq_chunks": faq_chunks,
        "empty_chunks": empty_chunk_count,
        "duplicate_chunk_ids": len(duplicate_ids),
        "duplicate_text_content": len(duplicate_texts),
        "invalid_page_references": invalid_pages,
        "oversized_chunks": len(oversized),
        "very_small_chunks": len(very_small),
        "cross_page_chunks": cross_page_chunks,
        "chunks_with_financial_figures": chunks_with_figures,
        "chunks_with_quality_flags": chunks_with_flags,
        "documents_represented": len(docs_represented),
        "document_list": sorted(list(docs_represented)),
        "metadata_complete": metadata_complete,
        "metadata_completeness_pct": round(metadata_complete / len(all_chunks) * 100, 1) if all_chunks else 0,
        "chunk_length_stats": {
            "min": min_len,
            "max": max_len,
            "mean": round(avg_len, 1),
            "median": round(median_len, 1),
            "p95": p95_len,
        },
        "oversized_chunk_details": [
            {
                "chunk_id": c["chunk_id"],
                "source_filename": c["source_filename"],
                "character_count": c["character_count"],
                "content_type": c["content_type"],
            }
            for c in oversized[:10]
        ],
        "oversized_count": len(oversized),
        "sections_covered": len(sections_covered),
    }

    with open(OUTPUT_SUMMARY_JSON, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"  Saved summary to {OUTPUT_SUMMARY_JSON}")

    # Print final summary
    print("\n" + "=" * 70)
    print("CHUNKING COMPLETE")
    print("=" * 70)
    print(f"  Total chunks: {len(all_chunks)}")
    print(f"  Documents: {len(docs_represented)}")
    print(f"  Categories: {len(chunks_by_category)}")
    print(f"  Chunk length: min={min_len}, max={max_len}, mean={avg_len:.1f}, median={median_len}")
    print(f"  Oversized: {len(oversized)}, Very small: {len(very_small)}")
    print(f"  Empty: {empty_chunk_count}, Duplicates: {exact_duplicates}")
    print(f"  Invalid pages: {invalid_pages}")
    print(f"  Output: {OUTPUT_CHUNKS_JSONL}")

    return all_chunks, summary


def main():
    parser = argparse.ArgumentParser(description="FinBase Document Chunking")
    parser.add_argument("--chunk-size", type=int, default=700, help="Target chunk size in characters")
    parser.add_argument("--chunk-overlap", type=int, default=100, help="Chunk overlap in characters")
    args = parser.parse_args()

    run_chunking(chunk_size=args.chunk_size, chunk_overlap=args.chunk_overlap)


if __name__ == "__main__":
    main()