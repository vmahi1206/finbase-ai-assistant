# Phase 11 Evaluation Methodology

## Sets and provenance

- **Development:** `backend/evaluation/verified_dev_questions.jsonl`, a 32-row audit copy. The original `retrieval_dev_questions.jsonl` is untouched. Each row has source facts/conditions and a directly checked original-PDF excerpt/page.
- **Held-out:** `backend/evaluation/heldout_rag_questions.jsonl`, frozen at SHA-256 `408a5d53c84f824d69e077c4a5441dbb954e8b30863ce3b3ae1598db052e2bac` before live generation: 18 answerable (3/category), 3 in-domain but account-specific/unavailable, 1 out-of-scope, 2 ambiguous.
- Original six PDFs are the authority. “Page verified” means the existing text-anchor resolver matched that chunk; page numbers are not accepted from the original index's page-1 fallback.

## Ground-truth audit

`ground_truth_audit.json` retains original and audited expectation/source side by side. Important changes:

- Payment reversal and dispute timing were found to be distinct; the original expected answer conflated them. Exact policy timing/compensation is withheld here.
- Fraud reporting and customer-notification conditions were distinct; an unsupported expected time window was removed. Exact policy conditions are withheld.
- Fixed-deposit early-closure evidence included conditional interest treatment; exact terms are withheld.
- Savings interest used a tiered table with incremental application and periodic compounding; the previous broad single-rate expectation was incomplete. Rates and thresholds are withheld.
- Savings closure evidence was moved from an unrelated statement to the account-closure fee FAQ. Payment-compensation evidence was corrected to the direct reversal clause. Exact source text and conditions are withheld.
- Video KYC expectations were corrected to the original PAN/document, signature, camera/microphone, GPS and operating-hour clauses; the source does not state the old required “liveness check” phrase.
- Personal-loan expectations were audited for a material initial restriction and distinct fee/tax conditions. Exact values and periods are withheld.

No expectation was changed to match generated text. The saved Phase 7B responses were rescored using the same `scoring_utils.py` method for baseline and E1 after these corrections: baseline 10/30; E1 17/30. This is separate from the preserved Phase 7B report's 13/30 baseline and 17/30 E1 under its then-current audited expectation set. Do not compare numbers across different ground truth without noting that change.

## Metric definitions

| Metric | Definition / denominator | Important limitation |
|---|---|---|
| Execution success | Request completed without pipeline error / all requests | Says nothing about answer quality. |
| Document Hit@K | At least one top-K chunk's `source_filename` matches expected source / answerable questions | Document can be right while evidence is wrong. |
| Supporting evidence Hit@K | Any top-K chunk matches at least one source-verified fact/condition anchor / answerable questions | Anchor match is an automated retrieval proxy. |
| Evidence Recall@K | Relevant annotated chunk IDs in top K / all relevant annotated chunk IDs for a question; macro-averaged over answerable rows with a nonempty denominator | Relevant IDs are found by requirement/anchor matching; not claim entailment. |
| MRR | Mean reciprocal rank of first evidence-anchor-matched chunk; 0 if none / answerable questions | Same anchor limitations as above. |
| Verified page accuracy | For rows with retrieved, relevant chunks marked verified, fraction whose verified page intersects an audited expected page | FAQ content repeats on many genuine pages, so expected page lists can be incomplete. Denominator reported. |
| Context support coverage | Mean fraction of audited required facts + conditions matched by final context / answerable questions | Phrase/numeric proxy, not a judgment of complete entailment. |
| Duplicate-context ratio | Final context chunks with word-set Jaccard >=0.82 against an earlier context chunk / final context chunks | Template duplicates and distinct policy conditions are treated separately by the production deduplicator. |
| Financial answer correctness | All required fact and condition rubric checks pass, status is answer/partial; reported as automated proxy | Scoring fields, values and conditions are source reviewed; the surface matching itself is heuristic. Manual source review is reported separately. |
| Citation-ID validity | Every inline `[S#]` ID maps to a context source | Existence is not claim support. |
| Citation claim-support heuristic | Fraction of source-required fact/condition items matched in text of cited source blocks | Not human claim-by-claim entailment. |
| Clarification / abstention | Status and answer behavior compared to audited answer class | Semantically safe refusal and correct API status are tracked separately. |

For unanswerable questions, evidence-recall has no denominator and is excluded. Latency means/medians/P95 use actual response timing samples. Gemini token usage is actual returned API usage; context-token counts are estimates and are never added to billed-token totals.

## Scoring transparency

Two views are retained:

1. The common Phase 7B scorer is applied identically to saved baseline, saved E1, and the selected 12-question regression subset. It normalizes amounts and uses numeric presence plus concept recall. It is an automated proxy.
2. A separate manual source review labels each live selected-development and held-out answer as correct, partial, or incorrect, with a reason referencing the source clause. No model response or expectation was rewritten to force a pass. This is still coding-agent/source review, not an independent external adjudicator.

The held-out data was not used to adjust retrieval/prompt choices. After viewing saved outputs, a generic verified-page aggregation hardening change was made; therefore the frozen test's answer scores remain actual pre-change output but it is **not an untouched blind test of the final citation-serialization code**. No second held-out run was made.
