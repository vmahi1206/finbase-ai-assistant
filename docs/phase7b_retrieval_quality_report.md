# Phase 7B — Retrieval Quality and Financial Answer Accuracy

**Scope:** one focused development-set experiment cycle. Phase 8 was not started.  
**Live model used for saved Phase 7B RAG run:** `gemini-3.5-flash-lite` (temporary runtime model; `.env` was not changed).  
**Development questions:** 32 (30 answerable, 2 unanswerable).

## Artifacts inspected

- `backend/evaluation/phase7_baseline_results.json` — preserved 32-question baseline with actual saved answers and token/latency metadata.
- `backend/evaluation/phase7_failure_analysis.json` — 19 baseline failures (18 answerable plus one unanswerable); diagnostic category labels are heuristic and can overlap.
- `backend/evaluation/phase7b_retrieval_experiments.json` — retrieval-only A–E/budget experiments, no LLM calls.
- `backend/evaluation/phase7b_rag_results.json` — 32 saved live Gemini responses for the selected E1 configuration.
- `backend/evaluation/phase7b_failure_comparison.json` — rescored comparison and question-level fixed/regressed/remaining cases.
- `backend/evaluation/phase7_baseline_corrected_scoring.json` — baseline rescored with the same Phase 7B scorer.

The requested report did not exist before this pass; this file records the verified results. No Gemini requests were repeated to produce it.

## Ground-truth and scoring audit

The original `retrieval_dev_questions.jsonl` was preserved. Three ground-truth concerns were documented in the existing failure analysis:

1. `UPI_001` conflates the reversal timeline with a separate dispute-turnaround concept. Exact source wording and values are withheld.
2. `KYC_003` expects a reporting time that is unsupported as written; the source has distinct customer-notification and regulatory-reporting conditions. Exact timing is withheld.
3. Baseline scoring used crude whitespace/keyword overlap. Phase 7B instead normalizes currency formatting and checks normalized numeric values plus non-generic concept recall. It is still an automatic proxy, not human adjudication. It does not require exact wording or count a document match as answer correctness.

Original question wording and expected-answer fields were not changed. With the common scorer, baseline correctness is **13/30 answerable (43.3%)**, **1/2 unanswerable (50%)**. The earlier Phase 7 integration figure (12/30, 40%) used the earlier scorer and is not directly comparable.

## FAQ duplication, page metadata, currency extraction

- `chunks.jsonl`: 1,252 records (current processed file); embedding metadata: 1,254 records; indexed ChromaDB: 1,254 vectors. Chunk record count differs from index/metadata count, so these are not assumed to be identical exports.
- Embedding metadata has **all 1,254 records** marked `page_start=1`, `page_end=1`, `source_pages=[1]`. This is incorrect metadata, not evidence that every passage came from PDF page 1.
- A query-time resolver matched 1,022/1,254 metadata passages to original PDF text; 232 table passages remained unverified. It does not change indexed records or embeddings. Its anchor/phrase approach can still falsely match repeated text, so metadata accuracy is not perfect.
- The FAQ set has 602 records and repeated templated questions (100 FAQ IDs repeated across documents/products). Query-time template suppression reduced the measured duplicate-context ratio in the E1 experiment; indexed chunks were not deleted.
- PyMuPDF and pdfplumber both failed to extract the original rupee glyph directly in sampled PDFs (PyMuPDF rendered it as `I`, pdfplumber as `n`). Normalization is limited to a currency-like prefix directly before a numeric amount in LLM context; raw PDF/extraction/index data is unchanged. This remains a heuristic and is not applied to arbitrary `I`/`n` characters.

## Retrieval experiments

All retrieval-only metrics use 32 questions. `exact_evidence_context_rate` means the supporting-evidence anchor heuristic found evidence among final context chunks; it is not a claim that every answer was completely supported.

| Configuration | Doc hit | Evidence in context | MRR | Page match | Duplicate ratio | Avg retrieval+selection latency |
|---|---:|---:|---:|---:|---:|---:|
| A baseline hybrid top-4 | 96.9% | 56.3% | 0.523 | 28.1% | 21.9% | 0.070 s |
| B pool 10 | 96.9% | 56.3% | 0.532 | 28.1% | 23.1% | 0.068 s |
| B pool 20 | 100.0% | 59.4% | 0.546 | 28.1% | 23.1% | 0.067 s |
| B pool 30 | 100.0% | 53.1% | 0.547 | 28.1% | 24.4% | 0.069 s |
| C pool 20 + rerank | 100.0% | 59.4% | 0.597 | 28.1% | 23.1% | 1.512 s |
| D rerank + FAQ dedup | 100.0% | 68.8% | 0.643 | 28.1% | 3.1% | 1.549 s |
| E1 budget 1,500 | 100.0% | 78.1% | 0.632 | 68.8% | 5.0% | 2.218 s |
| E2 budget 2,500 | 100.0% | 78.1% | 0.632 | 71.9% | 7.3% | 2.232 s |
| E3 budget 3,500 + expansion | 100.0% | 78.1% | 0.632 | 75.0% | 9.0% | 2.253 s |

**Selected configuration: E1 budget 1,500.** It tied E2/E3 for evidence-in-context and MRR, had the lowest duplicate ratio and lowest measured latency among the full configurations. E2/E3 improve measured page matching but increase duplicate context; E3 expansion did not raise evidence-in-context. Selection is a measured trade-off, not a claim E1 is universally optimal.

E1: hybrid semantic+BM25/RRF candidate pool 30; cross-encoder reranking; template-aware deduplication; financial intent matching; configurable policy-section bonus 0.15; verified-page resolution; conservative currency normalization; final context max 5 chunks / 1,500 approximate tokens; no context expansion.

## Baseline versus Phase 7B end-to-end

The saved Gemini run contains 32/32 completed responses. Both baselines below are rescored with the same Phase 7B scoring utility.

| Metric | Baseline | Phase 7B E1 | Change |
|---|---:|---:|---:|
| Execution success | 32/32 (100%) | 32/32 (100%) | unchanged |
| Answerable correctness | 13/30 (43.3%) | 17/30 (56.7%) | +13.3 percentage points (+4 net questions) |
| Unanswerable abstention correctness | 1/2 (50%) | 2/2 (100%) | +50 points |
| Source filename match | 96.9% | 96.9% | unchanged |
| Page match | 28.1% | 50.0% | +21.9 points |
| Citation identifier validity | not reliably captured by baseline format | 100% | Phase 7B validator found no invalid S-IDs |
| Approx. citation claim-support signal | not captured | 71.9% | heuristic, not independently adjudicated |
| Avg total latency | 2.77 s | 4.12 s | +1.35 s |
| Avg LLM latency | 2.69 s | 1.96 s | -0.73 s |
| Actual tokens (input/output) | 29,046 / 2,973 | 24,806 / 2,638 | -14.6% / -11.3% |

Saved comparison has 7 fixed IDs and 2 regressions. Retrieval correctness improved materially but remains below the 80% target. End-to-end `page_match` (50%) differs from E1 retrieval-only page match (68.8%) because the end-to-end citation/source aggregation and scoring path are different; do not conflate them.

### Representative answers (saved live Gemini outputs)

**FD_001 — minimum FD amount**  
Before: “...information regarding the minimum fixed deposit amount is unavailable...”  
After: A policy-grounded answer with a validated source citation was returned. The exact answer and source excerpt are withheld from this public copy.

**CC_001 — credit-card annual fees**  
Before: answer covered Neo only.  
After: answer covered multiple product variants and their conditions. Exact values, source excerpts, and page locations are withheld. Citation-page aggregation remains imperfect and should not be treated as proof every cited page supports each subclaim.

**UPI_005 — unsupported cross-category fee**  
Before: gave a mixed explanation of credit-card and UPI fees.  
After: says the supplied context does not specify a credit-card annual fee for UPI transactions. This is now counted as correct abstention under the documented scorer.

## Integrity and configuration verification

- `validate_rag_pipeline.py`: PASSED; all six original PDF SHA-256 values matched the stored expected values.
- ChromaDB `finbase_financial_kb`: 1,254 vectors, 384 dimensions; integrity check reports unique IDs, consistent dimensions and complete metadata.
- BM25 index loads 1,254 metadata documents. No embeddings regenerated and no vector store rebuilt.
- Chatbot now initializes the cross-encoder and uses E1's candidate pool, reranking, verified-page and currency normalization options, plus 5 chunks/1,500 context-token budget and 0.15 policy-section bonus. `query_vector_store.py` remains separate.
- `pip check` previously passed; `compileall` passed after the targeted changes.

## Remaining limitations

1. Corrected answer correctness is 56.7%, not the 80% target; 11 other cases remain incorrect and two baseline-correct cases regressed (13 incorrect answerable cases total). Some ground truth itself conflicts with original PDF wording (notably UPI_001 and KYC_003).
2. Metadata resolver leaves 232/1,254 table records unverified; anchor matching can match repeated text. Citation-ID validity is 100%, but that does not establish claim-level support.
3. Citation support is a heuristic (71.9% aggregate), not human-reviewed entailment. Repeated FAQ passages can yield multi-page source lists; page-to-claim attribution remains imperfect.
4. E1 end-to-end page match is 50%, despite 68.8% in retrieval-only experiment. Citation aggregation/scoring needs further refinement.
5. Model `gemini-3.6-flash` returned 503 during the prior run; saved live experiment used `gemini-3.5-flash-lite`. Free-tier quota/rate limits remain; repeated full live evaluation is not recommended without available quota.
6. Currency normalization covers a verified glyph immediately before numeric amounts only; raw text stays malformed (`I`/`n`) and table extraction remains weak.
7. Context expansion was measured but the chosen E1 config disables it. Broad multi-condition policies can still be incomplete.

## Readiness

Phase 7B completed one focused retrieval experiment cycle and saved actual metrics. Phase 7 integration is runnable, and the existing vector store/PDFs remain intact. **Ready for approval to begin Phase 8 with the above retrieval, citation and ground-truth limitations explicitly carried forward.**
