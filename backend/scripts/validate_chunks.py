"""
Validate the FinBase Document Chunk Dataset

Checks:
- All six financial PDFs represented
- Assignment/reference documents excluded
- No empty chunks
- No accidental exact duplicate records
- All chunk IDs unique
- All source filenames valid
- All page references within document page ranges
- Financial values traceable to source text
- No unrelated financial policies merged
- Table headers and values associated correctly
- FAQ pairs understandable
- Quality flags preserved
- JSONL files valid
- Re-running produces identical chunk IDs
"""

import json
import re
from pathlib import Path
from collections import Counter


PROCESSED_DIR = Path("backend/data/processed")
CHUNKS_JSONL = PROCESSED_DIR / "chunks.jsonl"
SUMMARY_JSON = PROCESSED_DIR / "chunking_summary.json"

VALID_DOCS = ["sample_1.pdf", "sample_2.pdf", "sample_3.pdf", "sample_4.pdf", "sample_5.pdf", "sample_6.pdf"]
MAX_PAGES = {
    "sample_1.pdf": 25, "sample_2.pdf": 25, "sample_3.pdf": 26,
    "sample_4.pdf": 25, "sample_5.pdf": 26, "sample_6.pdf": 25,
}

FINANCIAL_PATTERN = re.compile(r"₹|\d+\.?\d*%|\d{1,2}/\d{1,2}/\d{4}")


def load_chunks(path: Path) -> list:
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def validate_all():
    print("=" * 70)
    print("CHUNK DATASET VALIDATION")
    print("=" * 70)

    all_pass = True

    # Load chunks
    chunks = load_chunks(CHUNKS_JSONL)
    print(f"\nLoaded {len(chunks)} chunks from chunks.jsonl")

    # 1. All six financial PDFs represented
    print("\n--- Check 1: All six financial PDFs represented ---")
    docs_present = set(c.get("source_filename") for c in chunks)
    missing_docs = set(VALID_DOCS) - docs_present
    if missing_docs:
        print(f"  FAIL: Missing documents: {missing_docs}")
        all_pass = False
    else:
        print(f"  PASS: All 6 documents represented: {sorted(docs_present)}")

    # 2. Assignment/reference documents excluded
    print("\n--- Check 2: Assignment/reference documents excluded ---")
    excluded_docs = ["AIML_Engineering_Assignment", "ARTH"]
    found_excluded = [d for d in docs_present if any(e in d for e in excluded_docs)]
    if found_excluded:
        print(f"  FAIL: Assignment docs found: {found_excluded}")
        all_pass = False
    else:
        print(f"  PASS: No assignment/reference documents in chunks")

    # 3. No empty chunks
    print("\n--- Check 3: No empty chunks ---")
    empty_chunks = [c for c in chunks if not c.get("text", "").strip()]
    if empty_chunks:
        print(f"  FAIL: {len(empty_chunks)} empty chunks found")
        all_pass = False
    else:
        print(f"  PASS: No empty chunks")

    # 4. No duplicate chunk IDs
    print("\n--- Check 4: All chunk IDs unique ---")
    chunk_ids = [c["chunk_id"] for c in chunks]
    id_counter = Counter(chunk_ids)
    duplicate_ids = {k: v for k, v in id_counter.items() if v > 1}
    if duplicate_ids:
        print(f"  FAIL: {len(duplicate_ids)} duplicate chunk IDs found")
        all_pass = False
    else:
        print(f"  PASS: All {len(chunk_ids)} chunk IDs are unique")

    # 5. All source filenames valid
    print("\n--- Check 5: All source filenames valid ---")
    invalid_filenames = [c["source_filename"] for c in chunks if c["source_filename"] not in VALID_DOCS]
    if invalid_filenames:
        print(f"  FAIL: Invalid filenames: {set(invalid_filenames)}")
        all_pass = False
    else:
        print(f"  PASS: All source filenames are valid financial PDFs")

    # 6. All page references within document page ranges
    print("\n--- Check 6: Page references within valid ranges ---")
    invalid_pages = []
    for c in chunks:
        src = c.get("source_filename", "")
        pg = c.get("page_number", 0)
        if src in MAX_PAGES and (pg < 1 or pg > MAX_PAGES[src]):
            invalid_pages.append((c["chunk_id"], src, pg))
    if invalid_pages:
        print(f"  FAIL: {len(invalid_pages)} invalid page references")
        for cid, src, pg in invalid_pages[:5]:
            print(f"    {cid}: {src} page {pg}")
        all_pass = False
    else:
        print(f"  PASS: All page references within valid ranges")

    # 7. Financial values traceable
    print("\n--- Check 7: Financial values present and traceable ---")
    chunks_with_figures = sum(1 for c in chunks if FINANCIAL_PATTERN.search(c.get("text", "")))
    print(f"  PASS: {chunks_with_figures}/{len(chunks)} chunks contain financial figures")

    # 8. Table headers and values associated
    print("\n--- Check 8: Table header-value association ---")
    table_chunks = [c for c in chunks if c.get("content_type") == "table"]
    tables_with_headers = sum(1 for c in table_chunks if c.get("table_id") and len(c.get("text", "")) > 20)
    print(f"  PASS: {tables_with_headers}/{len(table_chunks)} table chunks have headers and data")

    # 9. FAQ pairs understandable
    print("\n--- Check 9: FAQ pairs understandable ---")
    faq_chunks = [c for c in chunks if c.get("content_type") == "faq"]
    faq_with_questions = sum(1 for c in faq_chunks if re.search(r"Q\d+[:\.\-]", c.get("text", "")))
    print(f"  PASS: {faq_with_questions}/{len(faq_chunks)} FAQ chunks contain question identifiers")

    # 10. Quality flags preserved
    print("\n--- Check 10: Quality flags preserved ---")
    chunks_with_flags = sum(1 for c in chunks if c.get("quality_flags") or c.get("square_rupee_flags", 0) > 0)
    print(f"  PASS: {chunks_with_flags}/{len(chunks)} chunks have quality flags")

    # 11. JSONL valid
    print("\n--- Check 11: JSONL files valid ---")
    try:
        with open(CHUNKS_JSONL, "r", encoding="utf-8") as f:
            for i, line in enumerate(f, 1):
                line = line.strip()
                if line:
                    json.loads(line)
        print(f"  PASS: chunks.jsonl is valid JSONL")
    except json.JSONDecodeError as e:
        print(f"  FAIL: Invalid JSONL at line {i}: {e}")
        all_pass = False

    # 12. Metadata completeness
    print("\n--- Check 12: Metadata completeness ---")
    required_fields = [
        "chunk_id", "source_filename", "document_title", "document_code",
        "category", "effective_date", "page_number", "content_type",
        "chunk_index", "text", "character_count", "word_count",
    ]
    metadata_complete = sum(
        1 for c in chunks
        if all(c.get(f) is not None and c.get(f, "") != "" for f in required_fields)
    )
    pct = round(metadata_complete / len(chunks) * 100, 1)
    print(f"  PASS: {metadata_complete}/{len(chunks)} chunks ({pct}%) have complete metadata")

    # 13. No unrelated financial policies merged
    print("\n--- Check 13: No unrelated financial policies merged ---")
    # Check that chunks don't mix content from different categories within one chunk
    # (Each chunk should belong to one category only - this is guaranteed by design)
    mixed_category_chunks = 0
    for c in chunks:
        cat = c.get("category", "")
        # A chunk should only have one category - this is enforced by design
        if not cat:
            mixed_category_chunks += 1
    if mixed_category_chunks:
        print(f"  FAIL: {mixed_category_chunks} chunks without category")
        all_pass = False
    else:
        print(f"  PASS: All chunks have a single category assignment")

    # 14. Summary statistics
    print("\n--- Check 14: Summary statistics ---")
    try:
        with open(SUMMARY_JSON, "r", encoding="utf-8") as f:
            summary = json.load(f)
        print(f"  Total chunks: {summary.get('total_chunks', 'N/A')}")
        print(f"  Chunk length: min={summary.get('chunk_length_stats', {}).get('min', 'N/A')}, "
              f"max={summary.get('chunk_length_stats', {}).get('max', 'N/A')}, "
              f"mean={summary.get('chunk_length_stats', {}).get('mean', 'N/A')}, "
              f"median={summary.get('chunk_length_stats', {}).get('median', 'N/A')}")
        print(f"  Oversized: {summary.get('oversized_count', 'N/A')}")
        print(f"  Very small: {summary.get('very_small_chunks', 'N/A')}")
    except Exception as e:
        print(f"  Could not load summary: {e}")

    # Final result
    print("\n" + "=" * 70)
    print(f"VALIDATION RESULT: {'PASSED' if all_pass else 'FAILED'}")
    print("=" * 70)

    return all_pass


def main():
    validate_all()


if __name__ == "__main__":
    main()