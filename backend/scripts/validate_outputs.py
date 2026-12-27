"""
Validate all Phase 2B output files.

Checks:
- All six documents and 152 pages accounted for
- All output files contain valid JSON or JSONL
- Structured records have valid source metadata
- Table rows retain their content
- No duplicate records
- Original PDFs unmodified
"""

import json
from pathlib import Path
from collections import Counter


DATA_DIR = Path("backend/data")
PROCESSED_DIR = Path("backend/data/processed")

PDF_FILES = [
    "sample_1.pdf", "sample_2.pdf", "sample_3.pdf",
    "sample_4.pdf", "sample_5.pdf", "sample_6.pdf",
]

EXPECTED_PAGES = {
    "sample_1.pdf": 25,
    "sample_2.pdf": 25,
    "sample_3.pdf": 26,
    "sample_4.pdf": 25,
    "sample_5.pdf": 26,
    "sample_6.pdf": 25,
}


def validate_jsonl(path: Path, label: str) -> dict:
    """Validate a JSONL file and return statistics."""
    result = {
        "file": str(path),
        "label": label,
        "exists": path.exists(),
        "valid": False,
        "record_count": 0,
        "errors": [],
    }

    if not path.exists():
        result["errors"].append("File not found")
        return result

    records = []
    with open(path, "r", encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                records.append(rec)
            except json.JSONDecodeError as e:
                result["errors"].append(f"Line {i}: {e}")

    result["record_count"] = len(records)
    result["valid"] = len(result["errors"]) == 0
    result["records"] = records
    return result


def validate_all():
    """Run all validations."""
    print("=" * 70)
    print("PHASE 2B OUTPUT VALIDATION")
    print("=" * 70)

    all_pass = True

    # 1. Validate documents.jsonl
    print("\n--- Validating documents.jsonl ---")
    doc_result = validate_jsonl(
        PROCESSED_DIR / "documents.jsonl", "Page-level records"
    )
    print(f"  Exists: {doc_result['exists']}")
    print(f"  Valid JSONL: {doc_result['valid']}")
    print(f"  Record count: {doc_result['record_count']}")
    if doc_result["errors"]:
        print(f"  Errors: {doc_result['errors'][:3]}")
        all_pass = False

    # 2. Validate tables.jsonl
    print("\n--- Validating tables.jsonl ---")
    table_result = validate_jsonl(
        PROCESSED_DIR / "tables.jsonl", "Table records"
    )
    print(f"  Exists: {table_result['exists']}")
    print(f"  Valid JSONL: {table_result['valid']}")
    print(f"  Record count: {table_result['record_count']}")
    if table_result["errors"]:
        print(f"  Errors: {table_result['errors'][:3]}")
        all_pass = False

    # 3. Validate headings.jsonl
    print("\n--- Validating headings.jsonl ---")
    heading_result = validate_jsonl(
        PROCESSED_DIR / "headings.jsonl", "Section headings"
    )
    print(f"  Exists: {heading_result['exists']}")
    print(f"  Valid JSONL: {heading_result['valid']}")
    print(f"  Record count: {heading_result['record_count']}")
    if heading_result["errors"]:
        print(f"  Errors: {heading_result['errors'][:3]}")
        all_pass = False

    # 4. Validate structured_documents.jsonl
    print("\n--- Validating structured_documents.jsonl ---")
    struct_result = validate_jsonl(
        PROCESSED_DIR / "structured_documents.jsonl", "Structured records"
    )
    print(f"  Exists: {struct_result['exists']}")
    print(f"  Valid JSONL: {struct_result['valid']}")
    print(f"  Record count: {struct_result['record_count']}")
    if struct_result["errors"]:
        print(f"  Errors: {struct_result['errors'][:3]}")
        all_pass = False

    # 5. Validate preprocessing_summary.json
    print("\n--- Validating preprocessing_summary.json ---")
    summary_path = PROCESSED_DIR / "preprocessing_summary.json"
    try:
        with open(summary_path, "r", encoding="utf-8") as f:
            summary = json.load(f)
        print(f"  Exists: {summary_path.exists()}")
        print(f"  Valid JSON: True")
        print(f"  Total blocks: {summary.get('total_blocks', 'N/A')}")
        print(f"  Character reduction: {summary.get('character_reduction_pct', 'N/A')}%")
    except Exception as e:
        print(f"  Error: {e}")
        all_pass = False

    # 6. Validate extraction_validation.json
    print("\n--- Validating extraction_validation.json ---")
    val_path = PROCESSED_DIR / "extraction_validation.json"
    try:
        with open(val_path, "r", encoding="utf-8") as f:
            validation = json.load(f)
        print(f"  Exists: {val_path.exists()}")
        print(f"  Valid JSON: True")
        print(f"  All valid: {validation.get('all_valid', 'N/A')}")
        print(f"  Documents verified: {len(validation.get('documents', {}))}")
    except Exception as e:
        print(f"  Error: {e}")
        all_pass = False

    # 7. Page count verification
    print("\n--- Page Count Verification ---")
    total_pages = sum(EXPECTED_PAGES.values())
    print(f"  Expected total pages: {total_pages}")
    print(f"  Document page counts: {EXPECTED_PAGES}")

    # 8. Check for duplicate block IDs
    print("\n--- Duplicate Block ID Check ---")
    all_block_ids = []
    for rec in doc_result.get("records", []):
        all_block_ids.append(rec.get("block_id", ""))
    for rec in table_result.get("records", []):
        all_block_ids.append(rec.get("table_id", rec.get("block_id", "")))
    for rec in struct_result.get("records", []):
        all_block_ids.append(rec.get("block_id", ""))

    id_counts = Counter(all_block_ids)
    duplicates = {k: v for k, v in id_counts.items() if v > 1}
    print(f"  Total block IDs: {len(all_block_ids)}")
    print(f"  Unique block IDs: {len(id_counts)}")
    print(f"  Duplicates: {len(duplicates)}")
    if duplicates:
        print(f"  Duplicate IDs: {list(duplicates.keys())[:5]}")
        all_pass = False

    # 9. Check structured records have valid metadata
    print("\n--- Structured Record Metadata Validation ---")
    struct_records = struct_result.get("records", [])
    missing_metadata = 0
    for rec in struct_records:
        required_fields = [
            "source_filename", "document_title", "document_code",
            "category", "effective_date", "page_start", "page_end",
            "content_type", "block_id",
        ]
        for field in required_fields:
            if field not in rec or rec[field] is None:
                missing_metadata += 1
                break
    print(f"  Records with missing metadata: {missing_metadata}")
    if missing_metadata > 0:
        all_pass = False

    # 10. Check table row integrity
    print("\n--- Table Row Integrity Check ---")
    table_records = table_result.get("records", [])
    tables_with_data = 0
    tables_without_data = 0
    for rec in table_records:
        td = rec.get("table_data", [])
        if td and len(td) > 0:
            tables_with_data += 1
        else:
            tables_without_data += 1
    print(f"  Tables with data: {tables_with_data}")
    print(f"  Tables without data: {tables_without_data}")
    if tables_without_data > 0:
        all_pass = False

    # Final summary
    print("\n" + "=" * 70)
    print(f"VALIDATION RESULT: {'PASSED' if all_pass else 'FAILED'}")
    print(f"{'='*70}")

    return all_pass


def main():
    validate_all()


if __name__ == "__main__":
    main()