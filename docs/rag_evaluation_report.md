# Phase 11 — RAG Evaluation and Targeted Quality Improvements

## Executive outcome

The saved Phase 7B E1 baseline is preserved. The main targeted quality change is a general, same-document condition companion selector plus prompt/validator changes that require relevant restrictions and fee/tax boundaries. It does not hard-code a financial answer and does not alter/rebuild ChromaDB.

Offline development retrieval (same 32 questions and current pipeline) shows final-context required-fact/condition coverage proxy rising **50.3% → 67.7%** with condition companions, while document Hit@5 (30/30), supporting-evidence Hit@5 (17/30), MRR (0.527) and rank metrics are unchanged because the candidate ranks are unchanged. Exact-duplicate ratio in final contexts is 0.67% → 0% after companion re-deduplication. Verified-page accuracy by the expected-page proxy is 52.9% → 41.7% (denominator 17 → 21); this does not improve and illustrates the unresolved repeated-FAQ/page mapping limitation. Retrieval + reranking mean was 3.81 s (median 3.39, P95 6.39; n=32) in the new offline measurement; this includes CPU cross-encoder work and is not directly interchangeable with earlier 2.218 s E1 retrieval experiment timing.

**Accuracy target not achieved.** The source-reviewed manual assessment of live held-out answerable questions is **8/18 fully correct (44.4%)**, with 2 partial and 8 incorrect. The strict automated rubric proxy is 5/18. The full held-out result also exposes status/clarification problems. Do not present it as a quality pass.

## Baseline and ground truth

Saved Phase 7B E1 record confirms **32/32 executions, 17/30 answerable correct, 2/2 unanswerable correct**, mean total latency 4.12 s, source match 96.9%, end-to-end page match 50%, citation-ID validity 100%, claim-support heuristic 71.9%, and actual tokens 24,806 input / 2,638 output. These remain in their original artifact. Correctness, retrieval, citation existence and claim support remain distinct measures.

The separate source audit corrected/expanded UPI, KYC, savings, FD and personal-loan expectations. Applying the same saved Phase 7B numeric/concept scorer to both old baseline and E1 with the audited dev copy gives **10/30 baseline, 17/30 E1**. Ground-truth corrections change this baseline from the previously reported 13/30; both records were rescored with the same utility. The historical 17/30 E1 figure is still preserved.

The 13 original E1 answerable failures are classified in `backend/evaluation/phase11_failure_analysis.json`. Main recurring causes: missing expected section evidence (credit-card cashback, loan eligibility, KYC security), wrong/ambiguous targets and incomplete ground truth (UPI reversal, KYC fraud time, broad savings/repayment questions), and unanswerable status/scoring mismatch. Source-backed corrections and evidence are in `ground_truth_audit.json` and `verified_dev_questions.jsonl`.

## Targeted improvements

1. **Condition-aware same-source companions:** after E1 retrieval/reranking/selection and FAQ deduplication, look only in existing metadata for same-document/category chunks matching the question's product/intent and containing supported conditions. Prefer explicit restriction clauses and table/tax evidence; re-deduplicate companions. Context remains capped at five chunks and 1,500 estimated tokens. No embeddings were generated.
2. **Prompt completeness:** for fee/rate/eligibility/limit/refund/closure questions, inspect eligible boundaries, caps, waivers, tax and prohibitions; distinguish conditions by fee tier; do not convert business days to hours.
3. **Validator:** conservative detection of relevant “not permitted/only after” numeric restrictions. A section number (e.g. 4.2) was initially mistaken for a missing duration; the check now parses numbers after the condition cue and has a regression test.
4. **Citation page provenance:** resolver now retains `verified_source_pages` separately from merged/raw `source_pages`; duplicate merging unions only verified pages. API responses use this verified set. Unverified table/merged page metadata remains null. This generic hardening happened after held-out outputs were inspected; no held-out re-run was made.

E1 numeric settings remain: hybrid candidate pool 30, cross-encoder, template dedup, intent matching, section bonus 0.15, verified-page lookup and currency normalization, 5 context chunks, 1,500 estimated-token context budget. The selected addition is up to four condition companions within the same 5-chunk cap; it is a measured dev configuration, not a proven universal improvement.

## Live evaluation and outcomes

Model: `gemini-3.5-flash-lite`. Development: **12 unique targeted questions**, with two targeted PL_001 reruns after evidence/validator refinements (14 model attempts total). Held-out: **24 API requests; 22 actual Gemini responses**, two early clarification/scope paths had no token usage. Total actual Gemini generation calls: **36**. No quota errors. Saved outputs are in `backend/evaluation/phase11_rag_results.json`.

- Targeted live development manual source review: **8/12 correct, 1 partial**. This is a selected subset, not a full 32-question development score.
- Held-out answerable: **8/18 correct, 2 partial, 8 incorrect** by question-level source review; auto rubric proxy 5/18.
- Frozen held-out retrieval-only metrics (separate from development): E1 Document Hit@5 **18/18**, evidence Hit@5 **14/18 (77.8%)**, mean evidence recall@5 **35.7%**, MRR **0.778**, final-context fact/condition coverage proxy **81.5%**. Condition companions had the same ranked Hit@5/MRR but final-context coverage **49.5%** on this set. These held-out retrieval values were not used for further tuning and show poor transfer of the dev-only context change; no dev-vs-heldout accuracy comparison is implied.
- Held-out in-domain unanswerable: all three answer texts semantically decline account access, but **0/3 received the expected safe status** (`answered` was returned). Out-of-scope: content declined a recommendation but status was `answered` (0/1 expected status). Ambiguous: **0/2 clarified**; one gave a partial FD example and one returned a generic account-action refusal.
- Inline citation references: **77/77 IDs** validated against context (existence only). Requirement-to-cited-text support heuristic mean on held-out answerable rows: **44.4%**. Among 56 citation records, 52 carried a page marked verified; 14/42 verified page entries intersected the question's audited expected-page list. Repeated FAQ pages can be valid for identical text while missing from that expected-page list, so this is not a claim-entailment measure. Table page attribution is often unverified; page claims are not inferred.

### Before and after — personal-loan foreclosure

The saved E1 answer omitted a material source condition. A targeted live answer included further conditions, but exact answers, policy values, excerpts and page locations are withheld from this public report. Some table page attribution remains unverified, so the API emits null for those pages. The targeted call's `answered/partially_answered` validator status during the recorded run is preserved; a subsequent unit test corrected a false positive that treated a section number as a duration. No extra Gemini call was made to re-verify that status.

### Representative held-out failure

`UPI_H01` tested cancellation of a completed payment. The live generation abstained because the relevant policy evidence was not in its final context. Exact source wording and location are withheld. This is a retrieval failure, not a source-ground-truth correction.

## Performance and tokens

Targeted development (12 unique questions, all generated): total latency mean **4.85 s**, median **4.79 s**, P95 **7.50 s**; actual tokens **13,014 input / 1,627 output / 14,641 total**. Held-out (24 requests, including early no-generation responses): total latency mean **6.74 s**, median **7.05 s**, P95 **10.25 s**. For 22 with token usage: **27,819 input / 2,050 output / 29,869 total tokens**. Held-out query-embedding mean 0.040 s; retrieval total mean 0.053 s; reranking mean 4.372 s; condition companion scan mean 0.092 s; validation mean 0.003 s. Context-builder timings were recorded as 0.0 at the current timer resolution. Estimated context-token totals were 4,230 development and 9,237 held-out (not billed usage). Phase-level mean/median/P95 and sample counts are in the evaluation summary JSON.

## Remaining limitations and readiness

The 80% engineering target was not reached. Held-out retrieval-only context coverage under the requirement proxy fell from E1 81.5% to 49.5% on the held-out set even though the dev-only context proxy improved. Thus condition companion selection showed development gains but **did not transfer reliably**; do not claim generalized held-out retrieval improvement. Numerous held-out misses expose table/section retrieval gaps, overbroad/incorrect abstention, wrong category routing, and incomplete clarification. The held-out set is frozen, but post-output generic citation hardening means it is no longer an untouched blind test of the final citation code.

Citation support remains heuristic, 232 original table page records remain unverified, development scoring is partly automated, rupee glyphs can still appear as `I/n`, and sessions/auth remain prototype-level. No original PDF or embedding was changed. See the charts under `docs/evaluation_charts/`. Phase 11 is complete as an evidence-producing evaluation pass; target improvement is not complete. Phase 12 is not started.
