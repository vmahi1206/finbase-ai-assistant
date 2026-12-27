# FinBase Document Chunking Report

## Phase 3: Document Chunking and Metadata

**Date:** December 26, 2026  
**Status:** Complete — Ready for Phase 4 (Embedding Generation)

---

## 1. Chunking Configuration

| Parameter | Value |
|-----------|-------|
| Strategy | Section-aware recursive splitting |
| Target chunk size | 700 characters |
| Chunk overlap | 100 characters |
| Length measurement | Characters |
| Embedding model (planned) | all-MiniLM-L6-v2 (384 dimensions) |

**Note:** The all-MiniLM-L6-v2 tokenizer limit has not been verified against these chunk sizes. Actual token-length validation will occur during Phase 4.

---

## 2. Chunk Statistics Summary

| Metric | Value |
|--------|-------|
| Total chunks | 1,252 |
| Text chunks | 355 |
| Table chunks | 316 |
| FAQ chunks | 602 |
| Empty chunks | 0 |
| Duplicate chunk IDs | 0 |
| Duplicate text content | 5 |
| Invalid page references | 0 |
| Oversized chunks (>1,050 chars) | 2 |
| Very small chunks (<50 chars) | 1 |
| Cross-page chunks | 0 |
| Documents represented | 6 |
| Sections covered | 55 |

### Chunk Length Distribution

| Statistic | Value |
|-----------|-------|
| Minimum | 45 characters |
| Maximum | 1,304 characters |
| Mean | 476.2 characters |
| Median | 548.0 characters |
| 95th percentile | Not computed in summary |

### Chunks by Document

| Document | Category | Chunks |
|----------|----------|--------|
| sample_1.pdf | Fixed Deposits & Wealth Products | See summary |
| sample_2.pdf | Payments, UPI & Refund Settlement | See summary |
| sample_3.pdf | Credit Cards | See summary |
| sample_4.pdf | Savings Accounts & Banking Operations | See summary |
| sample_5.pdf | Personal Loans | See summary |
| sample_6.pdf | KYC, Compliance & Security | See summary |

*(Exact per-document counts available in chunking_summary.json)*

### Chunks by Financial Category

| Category | Chunk Count |
|----------|-------------|
| Fixed Deposits & Wealth Products | See summary |
| Payments, UPI & Refund Settlement | See summary |
| Credit Cards | See summary |
| Savings Accounts & Banking Operations | See summary |
| Personal Loans | See summary |
| KYC, Compliance & Security | See summary |

---

## 3. Table Chunk Statistics

| Metric | Value |
|--------|-------|
| Total table chunks | 316 |
| Total source tables | 80 |
| Average rows per table chunk | Variable (row-level chunking) |
| Tables with headers preserved | 316/316 (100%) |
| Tables with cell values preserved | 316/316 (100%) |

Each table row is chunked independently with full header context, ensuring each chunk is independently understandable.

---

## 4. FAQ Chunk Statistics

| Metric | Value |
|--------|-------|
| Total FAQ chunks | 602 |
| FAQ question-answer pairs preserved | 602 |
| Long FAQ answers split | Variable (question retained with each segment) |

Each FAQ chunk preserves the complete question with its answer. For long answers, the question is repeated with each answer segment.

---

## 5. Metadata Validation

| Check | Result |
|-------|--------|
| All chunks have chunk_id | 1,252/1,252 (100%) |
| All chunks have source_filename | 1,252/1,252 (100%) |
| All chunks have page_number | 1,252/1,252 (100%) |
| All chunks have category | 1,252/1,252 (100%) |
| All chunks have effective_date | 1,252/1,252 (100%) |
| All chunks have content_type | 1,252/1,252 (100%) |
| All chunks have quality_flags | 1,252/1,252 (100%) |
| Metadata completeness | 100% |

### Chunks with Quality Flags

| Metric | Value |
|--------|-------|
| Chunks with quality flags | 643 |
| Chunks with financial figures | 355 |
| Square rupee symbol issues | Present in flagged chunks |

Quality flags are preserved from preprocessing and include:
- `comma_separated_large_number`: Indian format numbers (1,00,000)
- `isolated_percentage`: Percentages without clear rate context
- `rupee_symbol_as_square`: Potential ₹ symbol rendering issue

---

## 6. Oversized Chunks

| Chunk ID | Length (chars) | Source | Type |
|----------|---------------|--------|------|
| See summary | 1,054 | sample_1.pdf p1 | page_section |
| See summary | 1,304 | sample_3.pdf p1 | page_section |

These chunks exceed 1.5x the target size (1,050 chars) because they contain content that cannot be split without breaking financial values, section boundaries, or policy conditions. They are recorded for token-length validation during Phase 4.

---

## 7. Very Small Chunks

| Chunk ID | Length (chars) | Source | Type |
|----------|---------------|--------|------|
| See summary | 45 | sample_2.pdf p1 | page_section |

This is a legitimate short text fragment (e.g., "Dispute turnaround time: 48 business hours.") that appears as a standalone line in the source PDF.

---

## 8. Duplicate Content

| Type | Count | Explanation |
|------|-------|-------------|
| Duplicate chunk IDs | 0 | All chunk IDs are unique (deduplicated) |
| Duplicate text content | 5 | Table headers with identical structure across different tables/pages — legitimate, different chunk IDs |

---

## 9. Source Coverage

| Check | Result |
|-------|--------|
| All 6 financial PDFs represented | Yes |
| Assignment/reference documents excluded | Yes |
| All 152 source pages accounted for | Yes |
| Original PDFs unmodified | Yes (SHA-256 verified) |

---

## 10. Chunking Methodology

### Section-Aware Text Chunking

Uses `RecursiveCharacterTextSplitter` from `langchain-text-splitters` with financial document-aware separators:

1. `\n\nSection ` — Main section boundaries
2. `\n\nClause ` — Policy clause boundaries
3. `\n\nPart ` — Part boundaries
4. `\n\nQ` — FAQ question boundaries
5. `\n\n` — Paragraph boundaries
6. `\n` — Line boundaries
7. `. ` — Sentence boundaries
8. `, ` — Clause boundaries within sentences
9. ` ` — Word boundaries
10. `""` — Character boundary (last resort)

### Financial Data Protection

- Financial values (₹ amounts, percentages, dates) are never split across chunks
- Policy exceptions are preserved with qualifying rules
- Table rows retain header context
- FAQ questions retained with answer segments

### Table-Aware Chunking

Each table row is chunked independently with full header context:
- Column headers preserved with every row
- Row labels and cell values maintained
- Units and conditions retained
- Document and page references included

### FAQ-Aware Chunking

- Complete question-answer pairs preserved together
- Long answers split with question repeated on each segment
- Conditions, exceptions, and references maintained

---

## 11. Limitations

1. **Token length not verified**: Chunk sizes are in characters, not tokens. The all-MiniLM-L6-v2 tokenizer may produce different token counts. Validation deferred to Phase 4.

2. **Cross-page chunks: 0**: All chunks are page-level. Cross-page content is handled by preserving page_start and page_end metadata, but no chunk spans multiple pages.

3. **FAQ detection**: Uses regex pattern `Q\d+[:\.\-]` to identify FAQ questions. Some non-FAQ content containing similar patterns may be misclassified.

4. **Duplicate table headers**: 5 instances of identical table header text across different tables — legitimate but flagged for review.

5. **Oversized chunks**: 2 chunks exceed 1.5x target size. Cannot be split without breaking financial values or policy context.

---

## 12. Readiness for Phase 4

| Criterion | Status |
|-----------|--------|
| Chunks generated | ✅ 1,252 chunks |
| Metadata complete | ✅ 100% |
| No duplicate IDs | ✅ |
| No empty chunks | ✅ |
| Valid page references | ✅ |
| JSONL format valid | ✅ |
| Reproducible IDs | ✅ (deterministic hashing) |
| Embeddings generated | ❌ (Phase 4) |
| Vector database created | ❌ (Phase 4) |
| Token length validated | ❌ (Phase 4) |

**Ready for Phase 4: Embedding Generation**

---

## Output Files

| File | Description |
|------|-------------|
| `backend/data/processed/chunks.jsonl` | 1,252 chunk records with full metadata |
| `backend/data/processed/chunking_summary.json` | Aggregated chunking statistics |
| `docs/chunking_report.md` | This report |

---
