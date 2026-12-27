"""
Financial Table Extractor for FinBase Knowledge Base

Uses pdfplumber to extract tables from the six financial PDFs.
Handles type conversion issues (float/int/str mixed cells) gracefully.
Extracts tables with full metadata for traceable retrieval.

Outputs tables to backend/data/processed/tables.jsonl
"""

import pdfplumber
import json
from pathlib import Path
from typing import List, Dict, Any, Optional
import hashlib


# Configuration
DATA_DIR = Path("backend/data")
PDF_FILES = [
    "sample_1.pdf",  # Fixed Deposits & Wealth Products
    "sample_2.pdf",  # Payments, UPI & Refund Settlement
    "sample_3.pdf",  # Credit Cards
    "sample_4.pdf",  # Savings Accounts & Banking Operations
    "sample_5.pdf",  # Personal Loans
    "sample_6.pdf",  # KYC, Compliance & Security
]

OUTPUT_DIR = Path("backend/data/processed")
TABLES_JSONL = OUTPUT_DIR / "tables.jsonl"

# Document category mapping
CATEGORY_MAP = {
    "sample_1.pdf": "Fixed Deposits & Wealth Products",
    "sample_2.pdf": "Payments, UPI & Refund Settlement",
    "sample_3.pdf": "Credit Cards",
    "sample_4.pdf": "Savings Accounts & Banking Operations",
    "sample_5.pdf": "Personal Loans",
    "sample_6.pdf": "KYC, Compliance & Security",
}

DOCUMENT_CODE_MAP = {
    "sample_1.pdf": "FB-POL-FDW-2026-V3",
    "sample_2.pdf": "FB-SOP-PAY-2026-V4",
    "sample_3.pdf": "FB-POL-CC-2026-V5",
    "sample_4.pdf": "FB-POL-SAV-2026-V3",
    "sample_5.pdf": "FB-POL-PL-2026-V4",
    "sample_6.pdf": "FB-POL-KYC-SEC-2026-V5",
}


def normalize_cell(cell) -> str:
    """Normalize a table cell to a clean string, handling None, float, int types."""
    if cell is None:
        return ""
    if isinstance(cell, float):
        if cell == int(cell):
            return str(int(cell))
        return f"{cell:.2f}"
    if isinstance(cell, int):
        return str(cell)
    return str(cell).strip()


def cell_hash(cell_value: str) -> str:
    """Create a short hash of cell content for deduplication."""
    return hashlib.md5(cell_value.encode("utf-8")).hexdigest()[:8]


def table_has_meaningful_content(table: List[List[str]]) -> bool:
    """Check if extracted table has meaningful content (not just headers or empty cells)."""
    if not table or len(table) < 2:
        return False

    total_cells = len(table) * len(table[0]) if table[0] else 0
    if total_cells == 0:
        return False

    non_empty = sum(
        1 for row in table for cell in row if cell and str(cell).strip()
    )

    # Need at least 30% of cells to be non-empty
    return non_empty >= total_cells * 0.3


def is_duplicate_table(
    new_table: List[List[str]], existing_tables: List[List[List[str]]]
) -> bool:
    """Check if this table duplicates an already extracted table content."""
    new_content = "\t".join(cell for row in new_table for cell in row)
    new_hash = cell_hash(new_content)

    for existing in existing_tables:
        existing_content = "\t".join(cell for row in existing for cell in row)
        existing_hash = cell_hash(existing_content)
        if new_hash == existing_hash:
            return True
    return False


def extract_tables_from_pdf(pdf_path: Path, pdf_filename: str) -> List[Dict[str, Any]]:
    """Extract all valid tables from a single PDF document using pdfplumber.

    Returns:
        List of table records with full metadata.
    """
    tables_found = []

    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page_num, page in enumerate(pdf.pages):
                page_number = page_num + 1  # 1-based for citations

                try:
                    raw_tables = page.extract_tables()
                except Exception as e:
                    print(f"  Page {page_number}: pdfplumber error - {e}")
                    continue

                if not raw_tables:
                    continue

                for table_idx, raw_table in enumerate(raw_tables):
                    # Normalize all cells to strings
                    normalized_table = []
                    for row in raw_table:
                        normalized_row = [normalize_cell(cell) for cell in row]
                        normalized_table.append(normalized_row)

                    # Validate table
                    if not table_has_meaningful_content(normalized_table):
                        continue

                    # Check for duplicates across all tables found so far
                    if is_duplicate_table(
                        normalized_table, [t["table_data"] for t in tables_found]
                    ):
                        continue

                    # Build table metadata
                    header_row = normalized_table[0] if normalized_table else []

                    # Extract table identifier from first few headers
                    table_identifier = "_".join(
                        [h[:20] for h in header_row[:3]] if header_row else ["table"]
                    ).replace(" ", "_").replace("/", "_")

                    # Generate table ID
                    table_id = f"{pdf_filename}_p{page_number}_t{table_idx + 1}"

                    # Create readable text representation
                    readable_lines = []
                    for row in normalized_table:
                        readable_lines.append("\t".join(row))
                    readable_text = "\n".join(readable_lines)

                    table_record = {
                        "table_id": table_id,
                        "source_filename": pdf_filename,
                        "category": CATEGORY_MAP.get(pdf_filename, "Unknown"),
                        "document_code": DOCUMENT_CODE_MAP.get(pdf_filename, "UNKNOWN"),
                        "page_number": page_number,
                        "table_index": table_idx + 1,
                        "table_identifier": table_identifier,
                        "row_count": len(normalized_table),
                        "column_count": len(normalized_table[0]) if normalized_table else 0,
                        "headers": header_row,
                        "table_data": normalized_table,
                        "readable_text": readable_text,
                        "extraction_method": "pdfplumber",
                    }

                    tables_found.append(table_record)
                    print(
                        f"  Page {page_number}: Table {table_idx + 1} "
                        f"({len(normalized_table)} rows x "
                        f"{len(normalized_table[0]) if normalized_table else 0} cols)"
                    )

    except Exception as e:
        print(f"  Error opening {pdf_filename}: {e}")

    return tables_found


def extract_all_tables() -> List[Dict[str, Any]]:
    """Extract tables from all six financial PDFs.

    Returns:
        List of all table records across all PDFs.
    """
    all_tables = []

    print("=" * 60)
    print("FINANCIAL TABLE EXTRACTION")
    print("=" * 60)

    for pdf_file in PDF_FILES:
        pdf_path = DATA_DIR / pdf_file
        print(f"\nExtracting tables from: {pdf_file}")

        if not pdf_path.exists():
            print(f"  WARNING: File not found: {pdf_path}")
            continue

        tables = extract_tables_from_pdf(pdf_path, pdf_file)
        all_tables.extend(tables)
        print(f"  Total tables from {pdf_file}: {len(tables)}")

    print(f"\n{'='*60}")
    print(f"TOTAL TABLES EXTRACTED: {len(all_tables)}")
    print(f"{'='*60}")

    return all_tables


def save_tables_jsonl(tables: List[Dict[str, Any]], output_path: Path = TABLES_JSONL):
    """Save tables to JSONL format."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        for table in tables:
            f.write(json.dumps(table, ensure_ascii=False) + "\n")

    print(f"\nSaved {len(tables)} tables to {output_path}")


def main():
    """Main entry point for table extraction."""
    tables = extract_all_tables()
    save_tables_jsonl(tables)

    # Print summary
    print("\n--- TABLE EXTRACTION SUMMARY ---")
    from collections import Counter

    cats = Counter(t["category"] for t in tables)
    pages = [t["page_number"] for t in tables]

    print(f"Tables by category: {dict(cats)}")
    if pages:
        print(f"Pages with tables: {min(pages)}-{max(pages)}")
    else:
        print("Pages with tables: N/A")

    # Show first 3 tables as examples
    print("\n--- EXAMPLE TABLES ---")
    for table in tables[:3]:
        print(f"\nTable: {table['table_id']}")
        print(f"  File: {table['source_filename']}, Page: {table['page_number']}")
        print(f"  Size: {table['row_count']} rows x {table['column_count']} cols")
        print(f"  Headers: {table['headers']}")
        if table["table_data"] and len(table["table_data"]) > 1:
            print(f"  First data row: {table['table_data'][1]}")


if __name__ == "__main__":
    main()