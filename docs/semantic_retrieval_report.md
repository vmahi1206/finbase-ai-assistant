# FinBase Semantic Retrieval Report

## Phase 5: Vector Database and Semantic Retrieval

**Date:** December 26, 2026  
**Status:** Complete — Ready for Phase 6 (Hybrid Retrieval and Optimization)

---

## 1. Retrieval Service Architecture

| Component | Technology | Version |
|-----------|------------|---------|
| Embedding Model | sentence-transformers/all-MiniLM-L6-v2 | 6.3.0 |
| Embedding Dimension | 384 | |
| Vector Store | ChromaDB PersistentClient | 1.5.9 |
| Distance Metric | Cosine | |
| Similarity Conversion | similarity = 1 - distance | |
| Backend Language | Python | 3.11 |

---

## 2. Retrieval Service Design

The retrieval service (`backend/app/services/retrieval_service.py`) provides:

- **Query embedding**: Uses the same all-MiniLM-L6-v2 model for query and document embeddings
- **Cosine similarity**: Computed as `1 - distance` from ChromaDB
- **Top-K retrieval**: Configurable number of results (default: 4)
- **Metadata filtering**: Category, source filename, content type
- **Threshold filtering**: Configurable minimum similarity threshold
- **Result ranking**: Descending similarity score
- **Latency measurement**: Query embedding, vector search, total latency

### Retrieval Result Structure

Each result contains:
- rank, chunk_id, parent_chunk_id, text, similarity_score, distance
- source_filename, document_title, document_code, category, effective_date
- page_start, page_end, source_pages, section_number, section_title
- content_type, quality_flags

### Retrieval Response Structure

Each response contains:
- original_query, normalized_query, requested_top_k
- applied_filters, applied_threshold, num_retrieved
- query_embedding_latency, vector_search_latency, total_latency
- results (list of RetrievalResult objects)

---

## 3. Exact NumPy vs ChromaDB Comparison

**Test:** 12 representative queries across all 6 financial categories, Top-K=5

| Metric | Value |
|--------|-------|
| Average Top-5 Overlap | 100.0% |
| Max Similarity Difference | 0.0000 |
| Max Mean Similarity Difference | 0.0000 |
| Queries with 100% Overlap | 12/12 (100%) |

**Conclusion:** ChromaDB's cosine distance → similarity conversion (`similarity = 1 - distance`) produces **identical results** to exact NumPy cosine similarity computation. No approximation discrepancies detected.

---

## 4. Top-K Evaluation Metrics

**Evaluation Dataset:** 32 questions (30 answerable, 2 unanswerable) across all 6 financial categories

| Metric | K=1 | K=3 | K=4 | K=5 | K=10 |
|--------|-----|-----|-----|-----|------|
| Hit Rate | 0.938 | 0.938 | 0.938 | 0.938 | 0.938 |
| Precision | 0.938 | 0.927 | 0.930 | 0.931 | 0.928 |
| Recall | 0.938 | 0.938 | 0.938 | 0.938 | 0.938 |
| MRR | 0.938 | 0.938 | 0.938 | 0.938 | 0.938 |
| Source Doc Accuracy | 0.938 | 0.938 | 0.938 | 0.938 | 0.938 |
| Source Page Accuracy | 0.250 | 0.250 | 0.250 | 0.250 | 0.250 |
| Evidence Coverage | 0.000 | 0.031 | 0.031 | 0.031 | 0.031 |
| Answerable Hit Rate | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| Avg Latency | 0.028s | 0.026s | 0.026s | 0.025s | 0.028s |

### Metric Definitions

| Metric | Definition |
|--------|------------|
| Hit Rate@K | Fraction of questions where expected source document appears in top-K results |
| Precision@K | Fraction of retrieved chunks from expected source document |
| Recall@K | Fraction of answerable questions where expected source appears in top-K |
| MRR | Mean Reciprocal Rank of first relevant result |
| Source Document Accuracy | Fraction of questions where expected document appears in results |
| Source Page Accuracy | Fraction where expected page number appears in results |
| Evidence Coverage | Fraction where expected answer text appears in retrieved chunks |
| Answerable Hit Rate | Hit rate for answerable questions only |

---

## 5. Similarity Threshold Calibration

**Thresholds Evaluated:** 0.20, 0.30, 0.40, 0.50, 0.60, 0.70

| Threshold | Answerable Retention | False Accept Rate | Avg Chunks/Query |
|-----------|---------------------|-------------------|------------------|
| 0.20 | 1.000 | 1.000 | 10.00 |
| 0.30 | 1.000 | 1.000 | 10.00 |
| 0.40 | 1.000 | 1.000 | 10.00 |
| 0.50 | 0.967 | 1.000 | 9.59 |
| 0.60 | 0.733 | 1.000 | 6.06 |
| 0.70 | 0.367 | 0.000 | 2.12 |

**Key Finding:** Similarity distributions for answerable and unanswerable questions overlap substantially:
- Answerable questions: similarity scores range from ~0.45 to ~0.81
- Unanswerable questions: max similarity ~0.61

**Conclusion:** Thresholding alone is insufficient. At threshold 0.7, 0% false accept but only 36.7% answerable retention. At threshold 0.2-0.4, 100% retention but 100% false accept. **No single threshold provides both high recall and low false acceptance.**

**Recommended Threshold:** 0.7 (best balance: 36.7% retention, 0% false accept) — but this sacrifices too much recall for production use without additional filtering.

---

## 6. Representative Retrieval Results

### Query: "What is the personal loan foreclosure charge?"

**Top Results:**

| Rank | Similarity | Source | Content Preview |
|------|------------|--------|-----------------|
| 1 | 0.6581 | sample_5.pdf | [policy-derived excerpt omitted] |
| 2 | 0.6578 | sample_5.pdf | [policy-derived excerpt omitted] |
| 3 | 0.6559 | sample_5.pdf | [policy-derived excerpt omitted] |

**Observation:** Top results matched a different policy condition than the query requested. Exact policy values and periods are withheld. This demonstrates the need for condition-aware retrieval.

---

## 7. Financial Retrieval Failure Cases

| Category | Query | Issue |
|----------|-------|-------|
| Earlier vs Later Conditions | Policy fee by period | Retrieves relevant fee without required time condition |
| Initial vs Subsequent Periods | Transfer limit after reset | Retrieves limit without required time condition |
| Different Interest Rate Slabs | Deposit rate by tenure | Retrieves a different rate tier |
| Different Product Variants | Card fee by variant | Retrieves the wrong product variant |
| Fees vs Taxes | Processing fee including tax | Retrieves fee without tax qualification |
| Min vs Max Limits | Maximum transfer limit | Retrieves a different limit type |
| Eligibility Exceptions | First-time borrower PL | Retrieves general salaried eligibility instead of PL-MICRO slab |
| Similar Policy Wording | Processing fee | Retrieves a topically relevant fee |
| Corrupted Currency Values | Minimum FD amount | Retrieves maximum deposit question instead of minimum |
| Cross-Page Conditions | Complete foreclosure conditions | Retrieves partial foreclosure section |

**Key Finding:** Semantic retrieval retrieves topically relevant chunks but often misses specific conditions, time periods, product variants, or numerical values. This confirms that **semantic similarity alone is insufficient for financial RAG** — additional mechanisms (hybrid retrieval, reranking, exact value matching) are needed.

---

## 8. Remaining Limitations

1. **No hybrid retrieval**: Vector-only search misses exact keyword matches
2. **No reranking**: Results returned in ChromaDB ranking order
3. **Page-level chunking**: Cross-page context split across chunks
4. **No query expansion**: Financial terminology variants not expanded
5. **Threshold limitations**: No single threshold provides both high recall and low false acceptance
6. **No result deduplication**: Near-duplicate chunks (e.g., same FAQ with different operational case numbers) appear in results

---

## 9. Recommendations for Phase 6

1. **Implement hybrid retrieval**: Combine vector search with BM25 keyword search
2. **Implement reranking**: Cross-encoder reranking for improved relevance
3. **Add query expansion**: Financial terminology and synonym expansion
4. **Add result deduplication**: Remove near-duplicate chunks
5. **Implement exact value matching**: For financial figures, interest rates, dates
6. **Add condition-aware retrieval**: Preserve conditions (24 months, ₹5,000, etc.) with retrieved chunks

---
