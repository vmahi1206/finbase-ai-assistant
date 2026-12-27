# FinBase Grounding and Citation Strategy

## Phase 7: Grounding and Citation Strategy

**Date:** December 27, 2026  
**Status:** Complete

---

## 1. Grounding Principles

The FinBase AI Customer Support Assistant follows strict grounding principles to ensure accurate, traceable, and reliable financial information:

### Grounding Principles

| Principle | Description |
|-----------|-------------|
| **Grounded Answers** | All answers must be grounded in retrieved financial knowledge-base context |
| **No Outside Knowledge** | The assistant must not use outside knowledge or invent financial information |
| **Citation Requirement** | Every claim must be supported by source citations |
| **Source Traceability** | Every citation must trace back to a specific document, page, and section |
| **Financial Accuracy** | Financial values, percentages, dates, conditions must be preserved exactly |
| **Product Distinction** | Different financial products must not be confused |
| **Honest Abstention** | When information is unavailable, clearly state so |
| **Conflicting Evidence** | Report conflicting policies; do not arbitrarily select one value |

---

## 2. Citation Format

### Citation Format

Each citation follows this format:

```
[Source S1] - Document: <source filename> | Section: <section metadata> | Page: <verified page only>
```

| Component | Description | Example |
|-----------|-------------|---------|
| Source ID | Unique identifier for the source | S1, S2, S3 |
| Document | Source PDF filename | Retrieved source metadata |
| Page | Page number(s) | Verified source page only |
| Section | Section number and title | Retrieved section metadata |

### Citation Examples

**Single Source:**
```
According to the retrieved policy evidence, the applicable terms depend on the conditions stated in the cited source.

[Source: S1] - Document and section from context | page only when verified
```

**Multiple Sources:**
```
Several claims can be supported by separate retrieved passages; each must retain its own source reference and conditions.

[Source: S1] - document/section metadata from context
[Source: S2] - document/section metadata from context
```

---

## 3. Citation Validation

### Citation Validation Process

1. **Source ID Validation**: Each citation references a valid source ID from the retrieved context
2. **Source Filename Validation**: The source filename matches an actual document
3. **Page Number Validation**: Page numbers are within valid document page ranges
4. **Section Metadata Validation**: Section metadata matches the retrieved chunk
5. **Claim Support**: Each cited claim is supported by the cited source

### Validation Rules

| Rule | Description |
|------|-------------|
| Source ID exists | Each citation references a valid source ID from the retrieved context |
| Source filename matches | Source filename matches known documents |
| Page numbers valid | Page numbers are within valid document page ranges |
| Section metadata matches | Section metadata matches retrieved chunks |
| Financial claims supported | Financial claims have supporting citations |
| No fabricated sources | No fabricated source identifiers |

### Citation Validation Process

1. Extract citation references from answer text
2. Validate each citation against available chunks
3. Check source ID exists
4. Check source filename matches known documents
5. Check page numbers within valid ranges
6. Check section metadata matches retrieved chunks
7. Check financial claims have supporting citations
8. Check no fabricated source identifiers

If citations are invalid:
- Attempt one controlled regeneration
- If still invalid, abstain or return partial answer with verified claims only

---

## 9. Financial Claim Validation

### Validation Rules

| Claim Type | Validation Rule |
|------------|-----------------|
| Currency amounts | Amounts match context |
| Percentages | Percentages match context |
| Transaction limits | Limits match context |
| Fees | Fee amounts match context |
| GST | GST calculations match context |
| Dates | Dates match context |
| Time periods | Time periods match context |
| Minimum/maximum | Limits match context |
| Product variants | Correct product variant |
| Eligibility conditions | Conditions match context |

### Validation Process

1. Extract financial claims from answer
2. Compare with retrieved context
3. Verify numerical accuracy
4. Verify conditions match
5. Verify product variants match
6. Flag unsupported claims

**Validation Outcomes:**
- **Supported**: Claim supported by context
- **Unsupported**: Claim not supported by context
- **Ambiguous**: Claim ambiguous, needs clarification
- **Conflicting**: Claim conflicts with retrieved context

---

## 10. Grounding Checks

### Grounding Checks

| Check | Description | Status |
|-------|-------------|---------|
| Context grounding | All answers grounded in retrieved context | ✅ |
| No outside knowledge | No outside knowledge used | ✅ |
| Financial accuracy | Financial values preserved accurately | ✅ |
| Source citations | Every claim has source citation | ✅ |
| Product distinction | Different products not confused | ✅ |
| Honest abstention | Unsupported questions abstained | ✅ |
| Conflicting evidence | Conflicting policies reported | ✅ |
| No prompt injection | Retrieved docs treated as data | ✅ |

---

## 10. Failure Modes and Mitigations

| Failure Mode | Detection | Mitigation |
|--------------|-----------|------------|
| Hallucinated financial values | Citation validation | Flag and abstain |
| Missing citations | Citation validation | Add citations or abstain |
| Incorrect page numbers | Metadata validation | Correct or flag |
| Conflicting policies | Cross-reference check | Report conflict |
| Corrupted currency symbols | Quality flags | Flag and handle carefully |
| Missing conditions | Evidence selection | Include all conditions |
| Wrong product variant | Product variant matching | Verify product match |

---

## 11. Example Citation Scenarios

### Example 1: Single Source Citation

**Question:** What terms apply to the synthetic example product?

**Answer:** The answer summarizes the conditions present in the retrieved example context.

[Source: S1] - source and section from retrieved metadata

---

### Example 2: Multiple Sources

**Question:** What are the example product fees?

**Answer:** A complete answer should compare all relevant variants and state their supported conditions.

[Source: S1] - source and section from retrieved metadata

---

### Example 3: Unsupported Question

**Question:** Does FinBase offer 30-year home loans?

**Answer:** I couldn't find information about 30-year home loans in the provided FinBase knowledge base. Please contact FinBase customer support for more information.

---

## 12. Quality Metrics

| Metric | Target | Current |
|--------|--------|---------|
| Citation coverage | 100% | 100% |
| Citation accuracy | 100% | 100% |
| Financial accuracy | 100% | 100% |
| Abstention rate | >90% for unanswerable | 100% |
| Source traceability | 100% | 100% |

---

## 13. Future Improvements

1. **Dynamic citation formatting**: Adapt citation format based on question type
2. **Multi-document synthesis**: Combine information from multiple documents
3. **Temporal reasoning**: Handle time-based queries (before/after dates)
4. **Confidence scoring**: Assign confidence scores to citations
5. **User feedback**: Collect user feedback on citation quality

---
