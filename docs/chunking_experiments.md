# FinBase Document Chunking Experiments

## Configuration Comparison

**Date:** December 26, 2026  
**Status:** Experimental — No configuration declared superior before retrieval evaluation

---

## 1. Experiment Configurations

| Configuration | Chunk Size | Chunk Overlap | Status |
|---------------|------------|---------------|--------|
| Configuration A | 500 characters | 75 characters | Experimental |
| Configuration B | 700 characters | 100 characters | Provisional default |
| Configuration C | 1000 characters | 150 characters | Experimental |

---

## 2. Results Comparison

| Metric | Config A (500/75) | Config B (700/100) | Config C (1000/150) |
|--------|-------------------|--------------------|---------------------|
| Total chunks | 1,860 | 1,252 | 1,170 |
| Text chunks | 456 | 355 | 274 |
| Table chunks | 316 | 316 | 316 |
| FAQ chunks | 1,111 | 602 | 601 |
| Empty chunks | 0 | 0 | 0 |
| Duplicate chunk IDs | 0 | 0 | 0 |
| Invalid page references | 0 | 0 | 0 |
| Oversized chunks | 5 | 2 | 2 |
| Very small chunks | 1 | 1 | 1 |
| Cross-page chunks | 0 | 0 | 0 |
| Chunks with financial figures | 358 | 355 | 353 |
| Chunks with quality flags | 1,076 | 643 | 602 |
| Documents represented | 6 | 6 | 6 |
| Metadata complete | 100% | 100% | 100% |

### Chunk Length Statistics

| Statistic | Config A | Config B | Config C |
|-----------|----------|----------|----------|
| Minimum | 45 | 45 | 45 |
| Maximum | 987 | 1,304 | 1,962 |
| Mean | 341.6 | 476.2 | 511.1 |
| Median | 333.0 | 548.0 | 544.0 |

---

## 3. Analysis

### Configuration A (500/75) — Smaller chunks

**Characteristics:**
- Most chunks (1,860) — highest granularity
- Shortest mean chunk length (341.6 chars)
- Most FAQ chunks (1,111) — FAQ pairs split more frequently
- Most chunks with quality flags (1,076) — more chunks carry flags
- 5 oversized chunks — some content still can't be split

**Trade-offs:**
- ✅ Better retrieval precision (smaller, more targeted chunks)
- ✅ More chunks per document for better coverage
- ❌ Higher storage and embedding costs
- ❌ More chunks to process during retrieval
- ❌ Risk of splitting related context across chunks

### Configuration B (700/100) — Balanced (Provisional Default)

**Characteristics:**
- Moderate chunk count (1,252)
- Balanced mean length (476.2 chars)
- Balanced FAQ chunk count (602)
- Fewer oversized chunks (2)
- Good balance between precision and context

**Trade-offs:**
- ✅ Good balance between chunk count and context preservation
- ✅ Moderate storage and processing requirements
- ✅ Fewer chunks to process than Config A
- ⚠️ Some context may still be split at boundaries

### Configuration C (1000/150) — Larger chunks

**Characteristics:**
- Fewest chunks (1,170) — lowest granularity
- Longest maximum chunk (1,962 chars)
- Fewest FAQ chunks (601) — fewer splits
- Fewest chunks with quality flags (602)
- Same oversized count as Config B (2)

**Trade-offs:**
- ✅ Best context preservation within chunks
- ✅ Fewest chunks to process during retrieval
- ✅ Lowest storage and embedding costs
- ❌ Lower retrieval precision (larger chunks may contain irrelevant content)
- ❌ Larger maximum chunk size may exceed tokenizer limits

---

## 4. Configuration Selection

**Provisional Default: Configuration B (700/100)**

Configuration B is retained as the provisional default because:

1. **Balanced granularity**: 1,252 chunks provides good coverage without excessive fragmentation
2. **Reasonable chunk sizes**: Mean of 476 chars is appropriate for all-MiniLM-L6-v2 (typically ~512 token limit)
3. **Low oversized count**: Only 2 chunks exceed 1.5x target size
4. **Good FAQ preservation**: 602 FAQ chunks maintain question-answer pairing
5. **Complete metadata**: 100% metadata completeness

**Important**: No configuration is declared superior before retrieval evaluation is implemented. The actual retrieval performance (precision, recall, groundedness) must be evaluated during Phase 5+ before making a final configuration decision.

---

## 5. Storage Requirements Estimate

| Configuration | Chunks | Est. Storage (JSONL) | Est. Storage (with embeddings, 384-dim float32) |
|---------------|--------|---------------------|--------------------------------------------------|
| Config A (500/75) | 1,860 | ~1.2 MB | ~4.0 MB |
| Config B (700/100) | 1,252 | ~0.8 MB | ~2.7 MB |
| Config C (1000/150) | 1,170 | ~0.7 MB | ~2.5 MB |

**Assumptions:**
- JSONL storage: ~650 bytes per chunk (text + metadata)
- Embedding storage: 384 dimensions × 4 bytes (float32) = 1,536 bytes per chunk
- Total per chunk with embedding: ~2,200 bytes
- Actual sizes may vary based on text content and metadata complexity

---

## 6. Recommendations for Phase 4

1. **Verify token lengths**: Use all-MiniLM-L6-v2 tokenizer to measure actual token counts per chunk
2. **Evaluate retrieval**: Test Precision@K, Recall@K with each configuration
3. **Consider hybrid approach**: Different chunk sizes for different content types (e.g., smaller for FAQs, larger for tables)
4. **Monitor oversized chunks**: The 2 oversized chunks in Config B need token-length validation

---
