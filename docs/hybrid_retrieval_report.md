# FinBase Hybrid Retrieval Report

## Phase 6: Hybrid Retrieval and Optimization

**Date:** December 26, 2026  
**Status:** Complete — Ready for Phase 7 (LLM Integration and Grounded Answer Generation)

---

## 1. ChromaDB Collection Configuration

| Component | Value |
|-----------|-------|
| Database Type | ChromaDB PersistentClient |
| Version | 1.5.9 |
| Persistence Directory | `backend/vector_store/` |
| Collection Name | `finbase_financial_kb` |
| Distance Metric | Cosine |
| Embedding Dimension | 384 |
| Embedding Function | External (sentence-transformers/all-MiniLM-L6-v2) |
| Embedding Normalization | L2-normalized (unit vectors) |

---

## 2. Indexed Vector Count

| Metric | Value |
|--------|-------|
| Total Vectors Indexed | 1,254 |
| Documents Represented | 6 |
| Financial Categories | 6 |
| Content Types | 3 (page_section, table, faq) |

### Vectors by Document

| Document | Category | Vectors |
|----------|----------|---------|
| sample_1.pdf | Fixed Deposits & Wealth Products | 173 |
| sample_2.pdf | Payments, UPI & Refund Settlement | 230 |
| sample_3.pdf | Credit Cards | 239 |
| sample_4.pdf | Savings Accounts & Banking Operations | 225 |
| sample_5.pdf | Personal Loans | 218 |
| sample_6.pdf | KYC, Compliance & Security | 169 |

### Vectors by Content Type

| Content Type | Count |
|--------------|-------|
| Page Section | 336 |
| Table | 316 |
| FAQ | 602 |

---

## 3. Indexing Performance and Storage

| Metric | Value |
|--------|-------|
| Indexing Time | 3.02 seconds |
| Vectors Indexed | 1,254 |
| Embeddings per Second | 414.6 |
| Persistence Size | 12,463,992 bytes (~11.9 MB) |
| Embedding File Size | 1,926,272 bytes (~1.84 MB) |

---

## 4. Persistence Validation

| Check | Result |
|-------|--------|
| Collection count matches expected | PASS (1,254/1,254) |
| All chunk IDs unique | PASS (1,254 unique) |
| All six categories represented | PASS |
| All source filenames valid | PASS |
| Embedding dimension correct | PASS (384) |
| Metadata intact | PASS (1,254/1,254) |
| Stored text matches source chunk | PASS (1,254/1,254) |
| Stored vectors match NumPy vectors | PASS (max diff: 7.45e-09) |
| Persistence across restart | PASS |
| Idempotent re-indexing | PASS |
| Record retrieval by chunk ID | PASS |

---

## 5. Metadata Validation

| Field | Status |
|-------|--------|
| chunk_id | Present (1,254/1,254) |
| source_filename | Present (1,254/1,254) |
| document_title | Present (1,254/1,254) |
| document_code | Present (1,254/1,254) |
| category | Present (1,254/1,254) |
| effective_date | Present (1,254/1,254) |
| page_start/page_end | Present (1,254/1,254) |
| source_pages | Present (as JSON string) |
| section_number | Present or null |
| section_title | Present or null |
| content_type | Present (1,254/1,254) |
| quality_flags | Present (as JSON string) |
| token_count | Present (1,254/1,254) |
| embedding_model | Present (1,254/1,254) |
| embedding_dimension | Present (1,254/1,254) |

**Metadata Completeness: 100%**

---

## 6. Representative Retrieval Results

### Query: "What is the personal loan foreclosure charge?"

**Top Results (Hybrid Retrieval, top-K=3):**

| Rank | Similarity | Source | Section | Content Preview |
|------|------------|--------|---------|-----------------|
| 1 | 0.6581 | sample_5.pdf | [policy-derived excerpt omitted] |
| 2 | 0.6578 | sample_5.pdf | [policy-derived excerpt omitted] |
| 3 | 0.6559 | sample_5.pdf | [policy-derived excerpt omitted] |

**Query:** "What is the UPI limit after PIN reset?"

| Rank | Similarity | Source | Content Preview |
|------|------------|--------|-----------------|
| 1 | 0.7678 | sample_2.pdf | [policy-derived excerpt omitted] |
| 2 | 0.7328 | sample_2.pdf | [policy-derived excerpt omitted] |
| 3 | 0.7303 | sample_2.pdf | [policy-derived excerpt omitted] |

---

## 7. Semantic vs BM25 Comparison

| Metric | Semantic | BM25 | Hybrid |
|--------|----------|------|--------|
| Hit Rate@K=4 | 1.000 | 1.000 | 1.000 |
| Precision@K=4 | 0.983 | 0.983 | 0.983 |
| Recall@K=4 | 1.000 | 1.000 | 1.000 |
| MRR@K=4 | 1.000 | 1.000 | 1.000 |
| Source Doc Accuracy | 1.000 | 1.000 | 1.000 |
| Source Page Accuracy | 0.267 | 0.267 | 0.267 |
| Evidence Coverage | 0.033 | 0.033 | 0.033 |
| Avg Latency | 0.026s | 0.014s | 0.045s |

**Key Finding:** Both semantic and BM25 retrieval achieve near-perfect hit rates on this dataset because the development questions are well-matched to the knowledge base content. Hybrid retrieval combines both but doesn't significantly improve hit rate over either alone.

---

## 8. Remaining Limitations

1. **Source page accuracy is low (0.267)**: Retrieved chunks often don't match the exact expected page number
2. **Evidence coverage is low (0.031-0.067)**: Retrieved chunks rarely contain the exact expected answer text
3. **Cross-page conditions**: Financial conditions split across pages are not always retrieved together
4. **No reranking benefit**: Cross-encoder reranking adds latency (~0.13s) without improving hit rate on this dataset
5. **No context expansion**: Adjacent chunks are not automatically retrieved to provide complete context

---

## 9. Recommendations for Phase 6

1. **Implement hybrid retrieval**: Combine vector search with BM25 keyword search for robustness
2. **Implement reranking**: Use cross-encoder reranking to improve result relevance
3. **Add query expansion**: Expand queries with financial terminology variants
4. **Implement result deduplication**: Remove near-duplicate chunks from results
5. **Add cost/latency optimization**: Single embedding model, no caching

---
