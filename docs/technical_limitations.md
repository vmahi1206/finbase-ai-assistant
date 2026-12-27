# FinBase Technical Limitations

## Current Phase 7B limitations carried into Phase 8

- Corrected development-set answerability remains **17/30 (56.7%)**, below the 80% engineering target. This is not a held-out score.
- Page metadata originally stored page 1 for every indexed record. A query-time text matcher resolved 1,022/1,254 chunks; 232 table chunks remain unverified. No index rebuild was performed.
- Citation-ID validity is measured at 100% in the Phase 7B run, but that only checks source IDs exist. The 71.9% claim-support signal is heuristic, not human-reviewed entailment.
- End-to-end page match remains 50%; page references merged by FAQ template deduplication can list multiple pages, so citation page aggregation is not necessarily claim-specific.
- Two ground-truth issues were identified in the Phase 7 analysis: one payment-reversal expectation conflated distinct timelines, and one fraud-report expectation was not supported as written. Original local dataset remains unchanged; source-specific terms are withheld here.
- Currency glyph extraction is inconsistent: observed rupee amounts render as `I` in PyMuPDF and `n` in pdfplumber. Normalization is restricted to a currency-like prefix directly before numbers; raw text and index are unchanged.
- Cross-encoder and page-resolution work raises average total response latency relative to Phase 7 baseline. Free-tier Gemini quotas can also cause 429/503/504 failures.
- The saved Phase 7B “fixed 7 / regressed 2” count reconciles with answerable correctness increasing by four: six fixed IDs are answerable, `UPI_005` is the seventh fixed ID but is unanswerable, and two answerable cases regressed. Thus answerable 13→17 (+4); unanswerable 1→2 (+1); total correct answers increased by five.

## Conversation and application limitations

- Sessions are in-memory only, expire after inactivity, disappear on process restart, and are not shared across backend workers.
- Session IDs are random UUIDs, but a future API must bind each session to an authenticated owner. Session-ID possession alone is not an identity/authorization system.
- Sensitive-data checks are regex/context based and may miss obfuscated credentials or flag unusual legitimate inputs. They are not a compliance-grade DLP system.
- Prompt-injection patterns are intent heuristics plus prompt separation and evidence validation; they do not guarantee complete prompt-injection prevention.
- Rule-based query rewriting has limited language coverage. Selective Gemini rewrite fallback is opt-in and was not benchmarked in the current conversation comparison.
- The small 3-case follow-up rewrite comparison measures rewrite correctness only, not financial-answer accuracy. Conversation tests are mostly mocked; only the two-turn foreclosure smoke test used live Gemini.
- LLM outputs can still omit policy exceptions or misstate evidence despite citations. Citation metadata validity is not a proof of claim entailment.
- Services are synchronous and can block an eventual async API worker during embedding, reranking, ChromaDB, or Gemini calls.

## Operational safeguards

- No credentials are stored in conversation messages; supplied credential-like values are redacted before memory and Gemini calls.
- Original six PDFs and the 1,254-vector database were verified unchanged/intact after Phase 7B.
- Do not treat static policy documents as live rates or account state. Account-specific requests must be routed to official authenticated FinBase channels.
