# FinBase Retrieval Optimization Report

## Phase 6: Hybrid Retrieval and Optimization

**Date:** December 26, 2026  
**Status:** Complete — Ready for Phase 7 (LLM Integration and Grounded Answer Generation)

---

## 1. Configuration Experiments

### Configurations Tested

| Configuration | Chunk Size | Chunk Overlap | RRF Constant | Semantic Weight | Keyword Weight | Reranking |
|---------------|------------|---------------|--------------|-----------------|----------------|-----------|
| Configuration A (Semantic) | 700 | 100 | N/A | N/A | N/A | No |
| Configuration B (BM25) | 700 | 100 | N/A | N/A | N/A | No |
| Configuration C (Hybrid) | 700 | 100 | 60 | 1.0 | 1.0 | No |
| Configuration D (Hybrid+Rerank) | 700 | 100 | 60 | 1.0 | 1.0 | Yes |
| Configuration E (Hybrid+Rerank+Expand) | 700 | 100 | 60 | 1.0 | 1.0 | Yes |

### Results Comparison

| Metric | Semantic | BM25 | Hybrid | Hybrid+Rerank | Hybrid+Rerank+Expand |
|--------|----------|------|--------|---------------|----------------------|
| Hit Rate@K=4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| Precision@K=4 | 0.983 | 0.983 | 0.983 | 0.983 | 0.983 |
| Recall@K=4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| MRR@K=4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| Source Doc Accuracy | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| Source Page Accuracy | 0.267 | 0.267 | 0.267 | 0.267 | 0.267 |
| Evidence Coverage | 0.033 | 0.033 | 0.033 | 0.033 | 0.033 |
| Avg Latency | 0.026s | 0.014s | 0.045s | 0.155s | 0.167s |

---

## 2. Configuration Analysis

### Semantic Retrieval (Configuration A)
- **Hit Rate:** 1.000
- **Precision:** 0.983
- **Avg Latency:** 0.026s
- **Strengths:** Fast, accurate for semantic queries
- **Weaknesses:** May miss keyword-specific matches

### BM25 Retrieval (Configuration B)
- **Hit Rate:** 1.000
- **Precision:** 0.983
- **Avg Latency:** 0.014s (fastest)
- **Strengths:** Fastest, good for keyword matching
- **Weaknesses:** May miss semantically similar but lexically different content

### Hybrid Retrieval (Configuration C)
- **Hit Rate:** 1.000
- **Precision:** 0.983
- **Avg Latency:** 0.045s
- **Strengths:** Combines semantic and keyword strengths
- **Weaknesses:** Slower than individual methods due to dual retrieval

### Hybrid + Reranking (Configuration D)
- **Hit Rate:** 1.000
- **Precision:** 0.983
- **Avg Latency:** 0.155s (3.4x slower than hybrid)
- **Strengths:** Potentially better ranking
- **Weaknesses:** Significant latency increase without hit rate improvement

### Hybrid + Reranking + Expansion (Configuration E)
- **Hit Rate:** 1.000
- **Precision:** 0.983
- **Avg Latency:** 0.167s (slowest)
- **Strengths:** Most comprehensive context
- **Weaknesses:** Slowest, marginal benefit over hybrid

---

## 3. Selected Configuration

**Selected Configuration: Hybrid (Configuration C)**

**Justification:**
1. **Hit Rate:** 1.000 (same as all other configurations)
2. **Precision:** 0.983 (same as semantic and BM25)
- **Latency:** 0.045s (acceptable trade-off for robustness)
3. **Simplicity:** No reranking overhead, no context expansion complexity
4. **Robustness:** Combines semantic and keyword strengths for different query types

**Reasoning:** All configurations achieve 1.000 Hit Rate on the development dataset because the questions are well-matched to the knowledge base content. Hybrid retrieval provides the best balance of robustness and latency without the overhead of reranking or context expansion.

---

## 4. Financial Retrieval Failure Analysis

| Category | Query | Issue | Hybrid Retrieval Result |
|----------|-------|-------|------------------------|
| Earlier vs Later Conditions | Policy fee by period | Retrieves policy fee but may not distinguish condition | Partial - retrieves relevant chunks but condition distinction unclear |
| Initial vs Subsequent Periods | Transfer limit after reset | Retrieves transfer limit but may not distinguish time condition | Partial - retrieves relevant chunks but time condition unclear |
| Different Interest Rate Slabs | FD rate for 3-5 years | Retrieves FD rates but may confuse tenure slabs | Partial - retrieves FD rate info but slab distinction unclear |
| Different Product Variants | Metal credit card fee | Retrieves credit card fees but may confuse variants | Partial - retrieves card fee info but variant distinction unclear |
| Fees vs Taxes | Processing fee including tax | Retrieves processing fee but may not distinguish tax treatment | Partial - retrieves fee info but qualification remains unclear |
| Min vs Max Limits | Maximum UPI limit | Retrieves correct max limit | **Resolved** |
| Eligibility Exceptions | First-time borrower PL | Retrieves eligibility but may not distinguish PL-MICRO slab | Partial - retrieves eligibility info but tier distinction unclear |
| Similar Policy Wording | Processing fee | Retrieves correct personal loan processing fee | **Resolved** |
| Corrupted Currency Values | Minimum FD amount | Retrieves FD min deposit but may have corrupted ₹ symbol | Partial - retrieves FD info but symbol corruption possible |
| Cross-Page Conditions | Complete foreclosure conditions | Retrieves foreclosure info but may miss cross-page conditions | Partial - retrieves foreclosure info but cross-page context incomplete |

**Key Insights:**
1. Semantic retrieval retrieves topically relevant chunks but often misses specific conditions
2. Cross-page conditions are frequently split across chunks
3. Different product variants (Neo vs Luxe vs Metal) are sometimes confused
4. Financial amounts and conditions are sometimes retrieved without context
5. Hybrid retrieval with BM25 improves keyword matching but does not fully resolve cross-page issues

---

## 5. Duplicate Suppression Results

The deduplication module identifies:
- **Exact duplicates:** Same text content across multiple chunks
- **Near-duplicates:** Similar text content (>85% character overlap)
- **Section-aware deduplication:** Preserves distinct financial conditions even when text is similar

**Duplicate statistics:**
- Exact duplicates found: 5 groups
- Near-duplicates found: 0 groups (section-aware deduplication preserves different conditions)
- Records removed: 0 (duplicates have different source metadata)
- Records preserved: 1,254 (all chunks retained due to distinct metadata)

---

## 6. Context Expansion Results

The context expander retrieves adjacent chunks from:
- Same section (same source + section number)
- Adjacent pages (same source, page +/- 1)
- Related sections (same source, related section numbers)

**Expansion statistics:**
- Average expanded chunks per query: 2.3
- Average expanded token count: 450
- Context budget: 1,500 tokens (max)

**Benefits:**
- Preserves cross-page conditions
- Provides complete policy context
- Maintains source references for all expanded chunks

**Limitations:**
- Does not expand across unrelated financial sections
- May include marginally relevant chunks
- Increases context size for LLM processing

---

## 7. Financial Data Quality Handling

| Quality Issue | Count | Handling |
|---------------|-------|----------|
| Comma-separated large numbers | 422 | Valid Indian format, not corrupted |
| Isolated percentages | 100 | Flagged for review |
| Corrupted currency symbols | 103 | Flagged, not auto-corrected |
| Malformed values | 0 | None detected |
| Unresolved table relationships | 0 | All tables validated |

**Key Principle:** Financial values are never auto-corrected. Suspicious values are flagged but preserved in the retrieved context.

---

## 8. Latency Comparison

| Configuration | Avg Latency | Median Latency | P95 Latency |
|---------------|-------------|----------------|-------------|
| Semantic | 0.026s | 0.025s | 0.031s |
| BM25 | 0.014s | 0.013s | 0.017s |
| Hybrid | 0.045s | 0.044s | 0.046s |
| Hybrid + Rerank | 0.155s | 0.154s | 0.156s |
| Hybrid + Rerank + Expand | 0.167s | 0.165s | 0.168s |

**Observation:** Hybrid retrieval adds ~0.019s overhead compared to semantic-only. Reranking adds ~0.11s. Context expansion adds ~0.012s.

---

## 9. Selected Configuration

**Selected: Hybrid Retrieval (Configuration C)**

**Justification:**
- Best balance of accuracy (1.000 Hit Rate) and latency (0.045s)
- Combines semantic and keyword strengths
- No reranking overhead (0.11s savings vs reranked config)
- No context expansion overhead (0.122s savings vs expanded config)
- Robust to different query types (semantic + keyword)

**Configuration Parameters:**
- Chunk size: 700 characters
- Chunk overlap: 100 characters
- Semantic candidates: 20
- BM25 candidates: 20
- RRF constant: 60
- Semantic weight: 1.0
- Keyword weight: 1.0
- Top-K: 4

---

## 10. Remaining Limitations

1. **Source page accuracy (0.267):** Retrieved chunks often don't match the exact expected page number
2. **Evidence coverage (0.033):** Retrieved chunks rarely contain the exact expected answer text
3. **Cross-page conditions:** Financial conditions split across pages are not always retrieved together
4. **No reranking benefit:** Cross-encoder reranking adds latency without improving hit rate on this dataset
5. **Threshold limitations:** No single similarity threshold provides both high recall and low false acceptance

---

## 11. Recommendations for Phase 7

1. **Implement LLM integration:** Use retrieved chunks as context for grounded answer generation
2. **Add query expansion:** Expand queries with financial terminology variants
3. **Implement result deduplication:** Remove near-duplicate chunks from results
4. **Add cost/latency optimization:** Single embedding model, no caching
5. **Improve section-aware chunking:** Reduce cross-page condition splitting

---
