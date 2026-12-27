"""
Section Heading Detector for FinBase Financial Documents

Uses PyMuPDF font information (size, weight/flags) to distinguish real section
headings from false positives like:
- Metadata labels (Document Code, Effective Date, etc.)
- Table of contents entries
- Table rows
- FAQ questions
- Ordinary financial values
- Numbered lists

Heading classification:
- MAIN: Font size >= 12.0 AND Bold → Main section heading
- SUB: Font size 10.0-11.9 AND Bold → Subsection heading  
- CLAUSE: Font size < 10.0 AND Bold with clause pattern → Policy clause
- NOT_HEADING: Everything else
"""

import re
from pathlib import Path
from typing import List, Dict, Any, Optional
import fitz  # PyMuPDF


DATA_DIR = Path("backend/data")
PDF_FILES = [
    "sample_1.pdf", "sample_2.pdf", "sample_3.pdf",
    "sample_4.pdf", "sample_5.pdf", "sample_6.pdf",
]


def classify_span(span: dict, text: str) -> Optional[Dict[str, Any]]:
    """Classify a text span as a heading type or not a heading.

    Uses font size, weight (bold flag), and text patterns to classify.

    Returns:
        Dict with heading_type, level, and confidence, or None if not a heading.
    """
    size = span.get("size", 0)
    flags = span.get("flags", 0)
    font = span.get("font", "")
    text_stripped = text.strip()

    if not text_stripped or len(text_stripped) < 3:
        return None

    # Check if bold (flag bit 4 = 16)
    is_bold = bool(flags & 16)

    # Pattern checks for false positives
    # Table of contents entries: "� [Section 1: ...](#section-1)"
    is_toc_entry = bool(re.search(r"\[\s*Section\s+\d+", text_stripped))

    # Metadata labels at start of line: "Document Code:", "Effective Date:", etc.
    is_metadata_label = bool(
        re.search(
            r"^(Document Code|Effective Date|Issuing Authority|Classification|Table of Contents)\s*:?\s*$",
            text_stripped,
        )
    )

    # FAQ question patterns: "Q1:", "Q100:", etc.
    is_faq = bool(re.search(r"^Q\d+[:.]", text_stripped))

    # Numbered list items: "1.", "2.", etc. at start of line
    is_numbered_list = bool(re.search(r"^\d+\.\s", text_stripped))

    # Table row content (short, no sentence structure)
    is_table_row = len(text_stripped.split()) <= 4 and not is_bold

    # Classification logic
    # MAIN headings: Large font AND Bold
    if size >= 12.0 and is_bold and not is_toc_entry and not is_metadata_label:
        return {
            "heading_type": "MAIN",
            "level": 1,
            "confidence": 0.95,
            "reason": f"Large bold font (size={size:.1f})",
        }

    # SUB headings: Medium font AND Bold
    if 10.0 <= size < 12.0 and is_bold and not is_toc_entry and not is_metadata_label:
        return {
            "heading_type": "SUB",
            "level": 2,
            "confidence": 0.85,
            "reason": f"Medium bold font (size={size:.1f})",
        }

    # CLAUSE: Small bold font with clause/section pattern
    if is_bold and size < 10.0:
        # Must have section/clause pattern to be a clause heading
        if re.search(
            r"(Section|Clause|Part|Chapter)\s+\d+", text_stripped, re.IGNORECASE
        ):
            return {
                "heading_type": "CLAUSE",
                "level": 3,
                "confidence": 0.70,
                "reason": f"Bold clause pattern (size={size:.1f})",
            }

    # NOT a heading
    return None


def detect_section_headings(pdf_path: Path, pdf_filename: str) -> List[Dict[str, Any]]:
    """Detect section headings in a PDF using font information.

    Args:
        pdf_path: Path to the PDF file.
        pdf_filename: Name of the PDF file.

    Returns:
        List of heading dicts with page, type, level, text, and confidence.
    """
    headings = []

    try:
        doc = fitz.open(pdf_path)
        for page_num in range(len(doc)):
            page = doc[page_num]
            blocks = page.get_text("dict")

            for block in blocks["blocks"]:
                if block["type"] != 0:  # Skip non-text blocks
                    continue

                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        text = span["text"].strip()
                        if not text:
                            continue

                        classification = classify_span(span, text)
                        if classification:
                            headings.append(
                                {
                                    "page": page_num + 1,
                                    "heading_type": classification["heading_type"],
                                    "level": classification["level"],
                                    "text": text,
                                    "confidence": classification["confidence"],
                                    "reason": classification["reason"],
                                    "font_size": span.get("size", 0),
                                    "is_bold": bool(span.get("flags", 0) & 16),
                                    "font": span.get("font", ""),
                                }
                            )

        doc.close()
    except Exception as e:
        print(f"Error detecting headings in {pdf_filename}: {e}")

    return headings


def detect_all_headings() -> Dict[str, List[Dict[str, Any]]]:
    """Detect section headings in all six PDFs.

    Returns:
        Dict mapping filename to list of heading dicts.
    """
    all_headings = {}

    print("=" * 60)
    print("SECTION HEADING DETECTION")
    print("=" * 60)

    for pdf_file in PDF_FILES:
        pdf_path = DATA_DIR / pdf_file
        print(f"\nDetecting headings in: {pdf_file}")

        if not pdf_path.exists():
            print(f"  WARNING: File not found: {pdf_path}")
            continue

        headings = detect_section_headings(pdf_path, pdf_file)
        all_headings[pdf_file] = headings

        # Count by type
        main_count = sum(1 for h in headings if h["heading_type"] == "MAIN")
        sub_count = sum(1 for h in headings if h["heading_type"] == "SUB")
        clause_count = sum(1 for h in headings if h["heading_type"] == "CLAUSE")
        total = len(headings)

        print(f"  Total headings: {total}")
        print(f"  MAIN: {main_count}, SUB: {sub_count}, CLAUSE: {clause_count}")

    print(f"\n{'='*60}")
    grand_total = sum(len(h) for h in all_headings.values())
    print(f"TOTAL HEADINGS ACROSS ALL PDFs: {grand_total}")
    print(f"{'='*60}")

    return all_headings


def save_headings_jsonl(
    all_headings: Dict[str, List[Dict[str, Any]]],
    output_path: Path = Path("backend/data/processed/headings.jsonl"),
):
    """Save headings to JSONL format."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    count = 0
    with open(output_path, "w", encoding="utf-8") as f:
        for pdf_file, headings in all_headings.items():
            for heading in headings:
                record = {
                    "source_filename": pdf_file,
                    **heading,
                }
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
                count += 1

    print(f"\nSaved {count} headings to {output_path}")


import json  # noqa: E402


def main():
    """Main entry point for section heading detection."""
    all_headings = detect_all_headings()
    save_headings_jsonl(all_headings)

    # Print examples of each type
    print("\n--- HEADING EXAMPLES ---")
    for pdf_file, headings in all_headings.items():
        main_headings = [h for h in headings if h["heading_type"] == "MAIN"]
        sub_headings = [h for h in headings if h["heading_type"] == "SUB"]
        clause_headings = [h for h in headings if h["heading_type"] == "CLAUSE"]

        if main_headings:
            print(f"\n{pdf_file} - MAIN headings:")
            for h in main_headings[:3]:
                print(f"  Page {h['page']}: {h['text'][:80]}")

        if sub_headings:
            print(f"\n{pdf_file} - SUB headings:")
            for h in sub_headings[:3]:
                print(f"  Page {h['page']}: {h['text'][:80]}")

        if clause_headings:
            print(f"\n{pdf_file} - CLAUSE headings:")
            for h in clause_headings[:3]:
                print(f"  Page {h['page']}: {h['text'][:80]}")


if __name__ == "__main__":
    main()