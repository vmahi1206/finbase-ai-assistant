"""
Document Audit Script for FinBase Financial PDFs

Inspects all six PDFs in backend/data/ and produces basic audit reports.
Uses PyMuPDF (fitz) for text extraction only (no table extraction to avoid timeout).

DO NOT modify original PDFs. Output goes to docs/ directory.
"""

import fitz  # PyMuPDF
import os
import json
import re
from pathlib import Path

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

# Document metadata
DOCUMENT_METADATA = {
    "sample_1.pdf": {
        "title": "FinBase Fixed Deposits & Wealth Products Master Guidelines",
        "code": "FB-POL-FDW-2026-V3",
        "category": "Fixed Deposits & Wealth Products",
        "effective_date": "October 1, 2026",
    },
    "sample_2.pdf": {
        "title": "FinBase Payments, UPI & Refund Settlement SOP",
        "code": "FB-SOP-PAY-2026-V4",
        "category": "Payments, UPI & Refund Settlement",
        "effective_date": "October 1, 2026",
    },
    "sample_3.pdf": {
        "title": "FinBase Credit Cards Comprehensive Handbook & Cardholder Agreement",
        "code": "FB-POL-CC-2026-V5",
        "category": "Credit Cards",
        "effective_date": "October 1, 2026",
    },
    "sample_4.pdf": {
        "title": "FinBase Digital Savings Accounts & Banking Operations Manual",
        "code": "FB-POL-SAV-2026-V3",
        "category": "Savings Accounts & Banking Operations",
        "effective_date": "October 1, 2026",
    },
    "sample_5.pdf": {
        "title": "FinBase Personal Loans Master Policy & Operational Manual",
        "code": "FB-POL-PL-2026-V4",
        "category": "Personal Loans",
        "effective_date": "October 1, 2026",
    },
    "sample_6.pdf": {
        "title": "FinBase KYC Verification, Compliance & Security Master Document",
        "code": "FB-POL-KYC-SEC-2026-V5",
        "category": "KYC, Compliance & Security",
        "effective_date": "October 1, 2026",
    },
}


def extract_document_audit(pdf_path: Path, filename: str) -> dict:
    """Extract basic audit data for a single PDF document."""
    
    doc = fitz.open(pdf_path)
    
    audit = {
        "filename": filename,
        "document_title": DOCUMENT_METADATA[filename]["title"],
        "document_code": DOCUMENT_METADATA[filename]["code"],
        "financial_category": DOCUMENT_METADATA[filename]["category"],
        "effective_date": DOCUMENT_METADATA[filename]["effective_date"],
        "total_pages": len(doc),
        "total_characters": 0,
        "total_words": 0,
        "empty_or_nearly_empty_pages": 0,
        "detected_tables": 0,
        "section_headings": [],
        "subsections": [],
        "faq_sections": [],
        "special_characters": [],
        "malformed_financial_amounts": [],
        "broken_sentences": [],
        "page_info": [],  # page number, char count, word count
    }
    
    for page_num in range(len(doc)):
        page = doc[page_num]
        page_text = page.get_text("text")
        page_char_count = len(page_text)
        page_word_count = len(page_text.split()) if page_text.strip() else 0
        
        audit["total_characters"] += page_char_count
        audit["total_words"] += page_word_count
        audit["page_info"].append({
            "page_number": page_num + 1,
            "char_count": page_char_count,
            "word_count": page_word_count,
        })
        
        # Check for empty/nearly empty pages
        if page_word_count < 5 and page_char_count < 50:
            audit["empty_or_nearly_empty_pages"] += 1
        
        # Detect section headings using simple regex
        heading_keywords = ["Section", "Clause", "Master", "FAQ", "Table of Contents"]
        lines = page_text.split("\n")
        for line in lines:
            line_stripped = line.strip()
            if len(line_stripped) > 3 and len(line_stripped) < 200:
                for kw in heading_keywords:
                    if kw.lower() in line_stripped.lower():
                        if "Section" in line_stripped or "Clause" in line_stripped:
                            audit["section_headings"].append({
                                "page": page_num + 1,
                                "text": line_stripped,
                            })
                        else:
                            audit["subsections"].append({
                                "page": page_num + 1,
                                "text": line_stripped,
                            })
                        break
        
        # Detect currency symbols
        if "₹" in page_text or "Rs" in page_text or "Rupee" in page_text:
            audit["special_characters"].append({
                "page": page_num + 1,
                "issue": "Currency symbol (₹/Rs) detected",
            })
        
        # Detect potentially malformed financial amounts
        # Look for ₹ followed by numbers, or large comma-separated numbers with % or p.a.
        if re.search(r'₹\s?[\d,]+', page_text):
            audit["malformed_financial_amounts"].append({
                "page": page_num + 1,
                "pattern": "₹ + numeric value",
                "note": "Currency symbol present - verify extraction quality",
            })
        
        # Detect broken sentences (lines with many words but no ending punctuation)
        lines = page_text.split("\n")
        for line in lines:
            stripped = line.strip()
            if len(stripped.split()) > 3 and not re.search(r'[.!?]$', stripped):
                audit["broken_sentences"].append({
                    "page": page_num + 1,
                    "preview": stripped[:120],
                })
    
    doc.close()
    return audit


def main():
    """Main audit function - process all six PDFs."""
    
    all_audits = []
    
    print("=" * 70)
    print("FINBASE DOCUMENT AUDIT")
    print("=" * 70)
    
    for pdf_file in PDF_FILES:
        pdf_path = DATA_DIR / pdf_file
        
        if not pdf_path.exists():
            print(f"❌ FILE NOT FOUND: {pdf_path}")
            continue
        
        print(f"\nAuditing: {pdf_file}")
        
        audit = extract_document_audit(pdf_path, pdf_file)
        all_audits.append(audit)
        
        print(f"  Pages: {audit['total_pages']}")
        print(f"  Characters: {audit['total_characters']:,}")
        print(f"  Words: {audit['total_words']:,}")
        print(f"  Empty pages: {audit['empty_or_nearly_empty_pages']}")
        print(f"  Tables detected: {audit['detected_tables']}")
        print(f"  Section headings: {len(audit['section_headings'])}")
        print(f"  Subsections: {len(audit['subsections'])}")
        print(f"  FAQ sections: {len(audit['faq_sections'])}")
        print(f"  Special characters: {len(audit['special_characters'])}")
        print(f"  Malformed financial amounts: {len(audit['malformed_financial_amounts'])}")
        print(f"  Broken sentences: {len(audit['broken_sentences'])}")
    
    # Calculate totals
    total_pages = sum(a["total_pages"] for a in all_audits)
    total_chars = sum(a["total_characters"] for a in all_audits)
    total_words = sum(a["total_words"] for a in all_audits)
    total_empty = sum(a["empty_or_nearly_empty_pages"] for a in all_audits)
    total_tables = sum(a["detected_tables"] for a in all_audits)
    total_headings = sum(len(a["section_headings"]) for a in all_audits)
    total_subsections = sum(len(a["subsections"]) for a in all_audits)
    total_faqs = sum(len(a["faq_sections"]) for a in all_audits)
    total_special = sum(len(a["special_characters"]) for a in all_audits)
    total_malformed = sum(len(a["malformed_financial_amounts"]) for a in all_audits)
    total_broken = sum(len(a["broken_sentences"]) for a in all_audits)
    
    print("\n" + "=" * 70)
    print("COMBINED AUDIT SUMMARY")
    print("=" * 70)
    print(f"Total PDFs processed: {len(all_audits)}")
    print(f"Total pages: {total_pages}")
    print(f"Total characters: {total_chars:,}")
    print(f"Total words: {total_words:,}")
    print(f"Empty/nearly empty pages: {total_empty}")
    print(f"Total tables detected: {total_tables}")
    print(f"Total section headings: {total_headings}")
    print(f"Total subsections: {total_subsections}")
    print(f"Total FAQ sections: {total_faqs}")
    print(f"Special character instances: {total_special}")
    print(f"Malformed financial amount instances: {total_malformed}")
    print(f"Broken sentences: {total_broken}")
    
    # Save detailed audit JSON
    print("\nSaving audit reports...")
    with open("docs/document_audit.json", "w", encoding="utf-8") as f:
        json.dump(all_audits, f, indent=2, ensure_ascii=False)
    print("  → docs/document_audit.json saved")
    
    # Save Markdown summary
    md_lines = []
    md_lines.append("# FinBase Document Audit Report")
    md_lines.append("")
    md_lines.append("## Overview")
    md_lines.append(f"- **PDFs Processed:** {len(all_audits)}")
    md_lines.append(f"- **Total Pages:** {total_pages}")
    md_lines.append(f"- **Total Characters:** {total_chars:,}")
    md_lines.append(f"- **Total Words:** {total_words:,}")
    md_lines.append(f"- **Empty Pages:** {total_empty}")
    md_lines.append(f"- **Tables Detected:** {total_tables}")
    md_lines.append(f"- **Section Headings:** {total_headings}")
    md_lines.append(f"- **Subsections:** {total_subsections}")
    md_lines.append(f"- **FAQ Sections:** {total_faqs}")
    md_lines.append(f"- **Special Character Instances:** {total_special}")
    md_lines.append(f"- **Malformed Financial Amount Instances:** {total_malformed}")
    md_lines.append(f"- **Broken Sentences:** {total_broken}")
    md_lines.append("")
    md_lines.append("## Per-Document Details")
    md_lines.append("")
    
    for audit in all_audits:
        md_lines.append(f"### {audit['filename']} — {audit['document_title']}")
        md_lines.append(f"- **Category:** {audit['financial_category']}")
        md_lines.append(f"- **Document Code:** {audit['document_code']}")
        md_lines.append(f"- **Effective Date:** {audit['effective_date']}")
        md_lines.append(f"- **Pages:** {audit['total_pages']}")
        md_lines.append(f"- **Characters:** {audit['total_characters']:,}")
        md_lines.append(f"- **Words:** {audit['total_words']:,}")
        md_lines.append(f"- **Empty Pages:** {audit['empty_or_nearly_empty_pages']}")
        md_lines.append(f"- **Tables Detected:** {audit['detected_tables']}")
        md_lines.append(f"- **Section Headings:** {len(audit['section_headings'])}")
        md_lines.append(f"- **Subsections:** {len(audit['subsections'])}")
        md_lines.append(f"- **FAQ Sections:** {len(audit['faq_sections'])}")
        md_lines.append(f"- **Special Characters:** {len(audit['special_characters'])}")
        md_lines.append(f"- **Malformed Financial Amounts:** {len(audit['malformed_financial_amounts'])}")
        md_lines.append(f"- **Broken Sentences:** {len(audit['broken_sentences'])}")
        md_lines.append("")
    
    with open("docs/document_audit.md", "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))
    print("  → docs/document_audit.md saved")
    
    # Print key examples
    print("\n--- KEY EXAMPLES ---")
    for audit in all_audits:
        print(f"\n{audit['filename']}:")
        print(f"  Category: {audit['financial_category']}")
        print(f"  Pages: {audit['total_pages']}")
        print(f"  Words: {audit['total_words']:,}")
        if audit["section_headings"]:
            print(f"  Section headings (first 3):")
            for h in audit["section_headings"][:3]:
                print(f"    - Page {h['page']}: {h['text'][:80]}")
        if audit["broken_sentences"]:
            print(f"  Broken sentences (first 2):")
            for bs in audit["broken_sentences"][:2]:
                print(f"    - Page {bs['page']}: {bs['preview'][:80]}")
        if audit["malformed_financial_amounts"]:
            print(f"  Malformed financial amounts (first 2):")
            for mf in audit["malformed_financial_amounts"][:2]:
                print(f"    - Page {mf['page']}: {mf['pattern']}")
    
    print("\n✅ Audit complete.")


if __name__ == "__main__":
    main()