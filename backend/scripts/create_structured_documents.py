"""
Create Structured Document Output for FinBase Knowledge Base

Combines:
1. Page-level records from documents.jsonl (for traceability)
2. Table records from tables.jsonl
3. Section headings from headings.jsonl

Produces structured_documents.jsonl with content records representing
meaningful sections, paragraphs, FAQ pairs, and validated tables.

This is document structuring (not final RAG chunking).
"""

import json
from pathlib import Path
from collections import defaultdict
import hashlib


# Configuration
DATA_DIR = Path("backend/data")
PROCESSED_DIR = Path("backend/data/processed")
DOCUMENTS_JSONL = PROCESSED_DIR / "documents.jsonl"
TABLES_JSONL = PROCESSED_DIR / "tables.jsonl"
HEADINGS_JSONL = PROCESSED_DIR / "headings.jsonl"
STRUCTURED_JSONL = PROCESSED_DIR / "structured_documents.jsonl"

# Category mapping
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

DOCUMENT_TITLE_MAP = {
    "sample_1.pdf": "FinBase Fixed Deposits & Wealth Products Master Guidelines",
    "sample_2.pdf": "FinBase Payments, UPI & Refund Settlement SOP",
    "sample_3.pdf": "FinBase Credit Cards Comprehensive Handbook & Cardholder Agreement",
    "sample_4.pdf": "FinBase Digital Savings Accounts & Banking Operations Manual",
    "sample_5.pdf": "FinBase Personal Loans Master Policy & Operational Manual",
    "sample_6.pdf": "FinBase KYC Verification, Compliance & Security Master Document",
}

EFFECTIVE_DATE_MAP = {
    "sample_1.pdf": "October 1, 2026",
    "sample_2.pdf": "October 1, 2026",
    "sample_3.pdf": "October 1, 2026",
    "sample_4.pdf": "October 1, 2026",
    "sample_5.pdf": "October 1, 2026",
    "sample_6.pdf": "October 1, 2026",
}


def block_id(text: str) -> str:
    """Generate a stable block ID from content hash."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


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


def create_structured_documents():
    """Create structured document output from processed page, table, and heading records."""
    
    # Load all source records
    page_records = load_jsonl(DOCUMENTS_JSONL)
    table_records = load_jsonl(TABLES_JSONL)
    heading_records = load_jsonl(HEADINGS_JSONL)
    
    print(f"Loaded {len(page_records)} page records")
    print(f"Loaded {len(table_records)} table records")
    print(f"Loaded {len(heading_records)} heading records")
    
    structured_records = []
    
    # Group page records by document
    pages_by_doc = defaultdict(list)
    for rec in page_records:
        pages_by_doc[rec["source_filename"]].append(rec)
    
    # Group tables by document
    tables_by_doc = defaultdict(list)
    for rec in table_records:
        tables_by_doc[rec["source_filename"]].append(rec)
    
    # Group headings by document
    headings_by_doc = defaultdict(list)
    for rec in heading_records:
        headings_by_doc[rec["source_filename"]].append(rec)
    
    # Process each document
    for pdf_file in CATEGORY_MAP:
        category = CATEGORY_MAP[pdf_file]
        doc_code = DOCUMENT_CODE_MAP[pdf_file]
        doc_title = DOCUMENT_TITLE_MAP[pdf_file]
        effective_date = EFFECTIVE_DATE_MAP[pdf_file]
        
        doc_pages = pages_by_doc.get(pdf_file, [])
        doc_tables = tables_by_doc.get(pdf_file, [])
        doc_headings = headings_by_doc.get(pdf_file, [])
        
        print(f"\nProcessing {pdf_file} ({category}):")
        print(f"  Pages: {len(doc_pages)}, Tables: {len(doc_tables)}, Headings: {len(doc_headings)}")
        
        # Create page-level source records (for traceability)
        for page_rec in doc_pages:
            page_num = page_rec["page_number"]
            
            # Find headings on this page
            page_headings = [h for h in doc_headings if h["page"] == page_num]
            
            # Find tables on this page
            page_tables = [t for t in doc_tables if t["page_number"] == page_num]
            
            # Determine section from headings
            main_headings = [h for h in page_headings if h["heading_type"] == "MAIN"]
            sub_headings = [h for h in page_headings if h["heading_type"] == "SUB"]
            
            section_number = None
            section_title = None
            subsection = None
            
            if main_headings:
                section_title = main_headings[0]["text"]
                # Extract section number if present
                import re
                match = re.search(r"Section\s+(\d+)", main_headings[0]["text"])
                if match:
                    section_number = match.group(1)
            
            if sub_headings:
                subsection = sub_headings[0]["text"]
            
            # Create page-level structured record
            content_text = page_rec.get("cleaned_text", page_rec.get("original_text", ""))
            
            record = {
                "block_id": f"{pdf_file}_p{page_num}_structured",
                "source_filename": pdf_file,
                "document_title": doc_title,
                "document_code": doc_code,
                "category": category,
                "effective_date": effective_date,
                "page_start": page_num,
                "page_end": page_num,
                "section_number": section_number,
                "section_title": section_title,
                "subsection": subsection,
                "content_type": "page_section",
                "original_text": page_rec.get("original_text", ""),
                "cleaned_text": content_text,
                "quality_flags": page_rec.get("preprocessing", {}).get("flags", []),
                "square_rupee_flags": page_rec.get("square_rupee_flags", 0),
                "has_table": len(page_tables) > 0,
                "table_count": len(page_tables),
            }
            structured_records.append(record)
            
            # Create table-level structured records
            for table_rec in page_tables:
                table_record = {
                    "block_id": table_rec["table_id"],
                    "source_filename": pdf_file,
                    "document_title": doc_title,
                    "document_code": doc_code,
                    "category": category,
                    "effective_date": effective_date,
                    "page_start": table_rec["page_number"],
                    "page_end": table_rec["page_number"],
                    "section_number": section_number,
                    "section_title": section_title,
                    "subsection": f"Table: {table_rec['table_identifier']}",
                    "content_type": "table",
                    "original_text": table_rec.get("readable_text", ""),
                    "cleaned_text": table_rec.get("readable_text", ""),
                    "quality_flags": [],
                    "square_rupee_flags": 0,
                    "has_table": True,
                    "table_count": 1,
                    "table_metadata": {
                        "table_id": table_rec["table_id"],
                        "table_index": table_rec["table_index"],
                        "row_count": table_rec["row_count"],
                        "column_count": table_rec["column_count"],
                        "headers": table_rec.get("headers", []),
                        "table_data": table_rec.get("table_data", []),
                        "extraction_method": table_rec.get("extraction_method", "pdfplumber"),
                    },
                }
                structured_records.append(table_record)
        
        print(f"  Created {len([r for r in structured_records if r['source_filename'] == pdf_file])} structured records")
    
    # Write structured JSONL
    STRUCTURED_JSONL.parent.mkdir(parents=True, exist_ok=True)
    with open(STRUCTURED_JSONL, "w", encoding="utf-8") as f:
        for record in structured_records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    
    print(f"\n{'='*60}")
    print(f"TOTAL STRUCTURED RECORDS: {len(structured_records)}")
    print(f"{'='*60}")
    
    # Summary by content type
    from collections import Counter
    type_counts = Counter(r["content_type"] for r in structured_records)
    print(f"By content type: {dict(type_counts)}")
    
    return structured_records


def main():
    create_structured_documents()


if __name__ == "__main__":
    main()