# FinBase Document Audit Report

## Overview

- **PDFs Processed:** 6
- **Total Pages:** 152
- **Total Characters:** 505,738
- **Total Words:** 71,279
- **Empty Pages:** 0
- **Tables Detected:** 0 (table extraction to be performed separately)
- **Section Headings:** 1,535
- **Subsections:** 147
- **FAQ Sections:** 0 (FAQ content detected within body text; to be classified during preprocessing)
- **Special Character Instances:** 0 (₹ symbol handling to be verified during preprocessing)
- **Malformed Financial Amount Instances:** 0 (to be flagged during preprocessing)
- **Broken Sentences:** 1,811

## Per-Document Details

### sample_1.pdf — FinBase Fixed Deposits & Wealth Products Master Guidelines

- **Category:** Fixed Deposits & Wealth Products
- **Document Code:** FB-POL-FDW-2026-V3
- **Effective Date:** October 1, 2026
- **Pages:** 25
- **Characters:** 81,721
- **Words:** 11,537
- **Empty Pages:** 0
- **Section Headings:** 306
- **Subsections:** 3
- **Broken Sentences:** 285

### sample_2.pdf — FinBase Payments, UPI & Refund Settlement SOP

- **Category:** Payments, UPI & Refund Settlement
- **Document Code:** FB-SOP-PAY-2026-V4
- **Effective Date:** October 1, 2026
- **Pages:** 25
- **Characters:** 80,660
- **Words:** 11,474
- **Empty Pages:** 0
- **Section Headings:** 215
- **Subsections:** 1
- **Broken Sentences:** 339

### sample_3.pdf — FinBase Credit Cards Comprehensive Handbook & Cardholder Agreement

- **Category:** Credit Cards
- **Document Code:** FB-POL-CC-2026-V5
- **Effective Date:** October 1, 2026
- **Pages:** 26
- **Characters:** 93,962
- **Words:** 13,358
- **Empty Pages:** 0
- **Section Headings:** 235
- **Subsections:** 1
- **Broken Sentences:** 341

### sample_4.pdf — FinBase Digital Savings Accounts & Banking Operations Manual

- **Category:** Savings Accounts & Banking Operations
- **Document Code:** FB-POL-SAV-2026-V3
- **Effective Date:** October 1, 2026
- **Pages:** 25
- **Characters:** 81,248
- **Words:** 10,942
- **Empty Pages:** 0
- **Section Headings:** 215
- **Subsections:** 18
- **Broken Sentences:** 250

### sample_5.pdf — FinBase Personal Loans Master Policy & Operational Manual

- **Category:** Personal Loans
- **Document Code:** FB-POL-PL-2026-V4
- **Effective Date:** October 1, 2026
- **Pages:** 26
- **Characters:** 85,434
- **Words:** 12,489
- **Empty Pages:** 0
- **Section Headings:** 317
- **Subsections:** 17
- **Broken Sentences:** 308

### sample_6.pdf — FinBase KYC Verification, Compliance & Security Master Document

- **Category:** KYC, Compliance & Security
- **Document Code:** FB-POL-KYC-SEC-2026-V5
- **Effective Date:** October 1, 2026
- **Pages:** 25
- **Characters:** 82,713
- **Words:** 11,479
- **Empty Pages:** 0
- **Section Headings:** 247
- **Subsections:** 107
- **Broken Sentences:** 288

## Key Observations

1. **Consistent effective date:** All 6 documents are effective October 1, 2026 — metadata filtering by date is not a differentiator; category filtering must be used instead.

2. **Extensive section structure:** Over 1,500 section headings across all documents, indicating highly granular policy organization. This is beneficial for section-aware chunking.

3. **Significant broken sentences:** 1,811 potential broken sentences identified across all PDFs. Many are likely due to PDF formatting (line breaks within sentences). These must be repaired during preprocessing without merging paragraph boundaries.

4. **No empty pages:** All 152 pages contain extractable text — good data quality in terms of page coverage.

5. **Table extraction:** PyMuPDF's default table detection returned 0 tables. Specialized table extraction (pdfplumber or PyMuPDF's table extraction with different parameters) will be needed to capture the financial tables (interest rate matrices, fee schedules, etc.) contained in these documents.

6. **Section heading density:**
   - sample_1.pdf (Fixed Deposits): 306 headings over 25 pages = ~12.2 headings/page
   - sample_5.pdf (Personal Loans): 317 headings over 26 pages = ~12.2 headings/page
   - sample_6.pdf (KYC): 247 headings over 25 pages with 107 subsections = heavy compliance sectioning
   - sample_4.pdf (Savings): 215 headings + 18 subsections over 25 pages

7. **No FAQ sections detected as distinct blocks:** The assignment states each PDF contains FAQs, but they appear embedded within the body text rather than as labeled FAQ sections. FAQ detection will rely on keyword patterns during preprocessing.

8. **Currency symbol handling:** The simple search for "₹" / "Rs" / "Rupee" returned 0 instances in the raw text extraction, which may mean the ₹ symbol is rendered as a square/box character (a known PyMuPDF extraction issue). This must be handled during preprocessing.

## Recommendations for Preprocessing Phase

1. **Table extraction:** Use `pdfplumber` or PyMuPDF's `find_tables()` with alternative parameters to extract financial tables (interest rate matrices, fee schedules, UPI limits, etc.).

2. **₹ symbol normalization:** After extraction, scan for square-character patterns in financial amount positions and attempt ₹ symbol restoration.

3. **Broken sentence repair:** Implement line-join logic that merges sentences broken by PDF formatting without merging paragraph boundaries or heading boundaries.

4. **FAQ identification:** Use pattern matching (question marks, "Q:", "A:", "Q1:", "Q100:") to identify FAQ question-answer pairs within the text.

5. **Section-aware chunking:** Leverage the 1,500+ section headings for document-aware chunking that preserves heading context.

6. **Duplicate content handling:** With 1,535 section headings, verify that no headings or policy clauses are duplicated across PDFs (unlikely given different categories, but should be checked).