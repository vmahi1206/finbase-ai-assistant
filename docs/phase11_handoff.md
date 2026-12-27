# Phase 11 Handoff

## State

Phase 11 evaluation, source audit, one bounded condition-aware evidence improvement, live regression and the frozen held-out run are complete. Do **not** claim the 80% answer-correctness target was reached. No Phase 12 work started.

## Key artifacts

- `backend/evaluation/ground_truth_audit.json` — row-by-row source review/corrections; original dataset remains intact.
- `backend/evaluation/verified_dev_questions.jsonl` — corrected/expanded dev rubric copy.
- `backend/evaluation/heldout_rag_questions.jsonl` — 24-row frozen set, hash recorded in audit/summary.
- `backend/evaluation/phase11_retrieval_results.json` — E1 vs condition-aware offline retrieval, development and held-out separately.
- `backend/evaluation/phase11_rag_results.json` — saved Phase 11 live answers, citations, statuses, phase timings, actual usage, source-reviewed judgments.
- `backend/evaluation/phase11_failure_analysis.json`, `phase11_comparison_results.json`, `phase11_evaluation_summary.json` — root causes, comparable scores and aggregates.
- Reports: `docs/rag_evaluation_report.md` and `docs/evaluation_methodology.md`; five SVG charts in `docs/evaluation_charts/`.

## Main results and cautions

- Saved Phase 7B E1 remains **17/30 (56.7%)** under its saved Phase 7B score. Rescoring saved baseline and E1 with the same utility and audited expectations gives 10/30 and 17/30. These are automatic numeric/concept proxies.
- Offline dev-only condition-aware context requirement coverage proxy: 50.3% → 67.7%; document Hit@5, supporting-evidence Hit@5 and MRR did not change. This metric is not claim entailment.
- Targeted live dev manual review: 8/12 full correct, 1 partial. This selected subset is not a full 32-question score.
- Held-out source-reviewed answerable correctness: 8/18 (44.4%), 2 partial. Automated proxy: 5/18. The target was missed.
- Held-out retrieval context requirement proxy was 81.5% for E1 and 49.5% with condition companions, indicating poor transfer. Do not market the dev-only context lift as a generalized retrieval improvement.
- Held-out unanswerables: safe refusal wording 3/3, expected status 0/3. Clarification: 0/2. Out-of-scope status: 0/1, although the text declined a fund recommendation.
- Two selected development retries were made for the foreclosure omission/tax support. Total actual Gemini generation calls were 36 (14 dev attempts including 2 retries; 22 held-out responses). The other two held-out requests ended before generation.
- The live answer missed a material source condition; exact source facts are withheld from this public copy. Some table pages remain unverified/null. Later citation-page merge hardening changed code after outputs were inspected; **do not describe the held-out run as an untouched blind test of final citation serialization**. It was not rerun.

## Selected implementation/config

E1 stays unchanged: candidate pool 30, reranker, FAQ dedup, financial intent matching, 0.15 policy-section bonus, verified page lookup, currency normalization, 5 final chunks and 1,500 estimated context tokens. Added a same-source condition companion selector (up to four supplements within the same five-chunk context), generic condition prompt guidance and conservative missing-restriction validation. This addition is experimental; the dev-only gain did not transfer to the held-out set.

Citation provenance carries `verified_source_pages` separately from merged raw pages. Only resolver-verified page numbers are returned. Existing claim support remains heuristic.

## Next phase guidance

Prioritize document/section table retrieval, answer/status correctness, less lossy condition-aware context selection, and citation support/page-merge auditing. Do not tune against the 24-question set while continuing to call it independent. Keep policy details in authorized local materials; retain the 17/30 historical score and evaluation caveats in public reporting.

## Reproducibility / validation commands

Use the existing `.venv` Python 3.11.9. Offline retrieval: `python backend/scripts/phase11_evaluate.py --mode retrieval-dev` (model/reranker load; no Gemini). Live tasks use the same script's `--mode live-dev` and `--mode live-heldout`; the saved results already contain this run. For future evaluation, preserve the frozen file and create a new independent set before tuning.
