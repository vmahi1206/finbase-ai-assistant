# Conversation Memory and Advanced Safeguards — Phase 8

## Architecture

The conversational path wraps the existing RAG pipeline; it does not replace retrieval. `RAGService` receives or creates a session, sanitizes input, checks scope/security, tracks topic, rewrites a follow-up if needed, retrieves fresh E1 evidence, builds separately budgeted evidence/history prompt blocks, validates the Gemini answer, and stores sanitized turn messages. Assistant messages help with conversational reference resolution only; they are never used as financial evidence.

## Session lifecycle

`SessionManager` uses UUIDs, an `RLock`, inactivity expiration, maximum active-session eviction, and bounded message storage. Defaults are 30 minutes, 100 active sessions, and 40 messages. An unknown supplied session ID returns an error rather than silently creating a replacement. `/clear` clears messages/topic/clarification; `/new` creates an independent session. State is process-local, lost on restart, and not shared between workers.

## Memory and topics

`ConversationMemory` uses a six-message sliding window and 800 estimated-token budget. The system tracks category, product, active intent, and pending clarification. Existing `FinancialQueryAnalyzer` provides categories/products/variants; a small generic intent labeler records fee/rate/limit/document/payment intent. A topic switch clears pending clarification.

## Rewriting and clarification

Rules handle the tested foreclosure, credit-card variant and KYC document follow-ups. A missing singular card variant can ask “Which credit card variant do you mean: Neo, Luxe or Metal?”; “Metal” reconstructs the previous question. Broad supported comparisons are not forced into clarification. Selective Gemini rewriting is opt-in and not benchmarked in this run.

## Security and scope

Credential-like inputs are redacted before storage/API calls; synthetic tests only. Explicit prompt extraction/instruction override and cross-session intents are blocked, but this is layered mitigation rather than complete prevention. The assistant does not access live customer accounts or perform transactions. Static policy evidence remains authoritative.

## Actual live example

With `gemini-3.5-flash-lite`, one session asked:

1. A user asked about a policy fee and received a cited answer; source-derived answer details are omitted from this public report.
2. A contextual follow-up was rewritten using the prior topic and returned a newly retrieved, cited answer; policy content is omitted.

Live usage: 1,628 input / 160 output tokens across two calls; 3.67s and 2.60s respectively. Source-page arrays can be merged by deduplication and require caution. Source-specific terms and page references are excluded from this public copy.

Saved output: `backend/evaluation/conversation_live_test_results.json`.

## Tests and measured comparison

- Mocked/offline conversation tests: **16/16 passed** (session isolation and mismatch rejection, clear/reset, topic switch, rewrite, clarification, expiry, sensitive redaction/no-storage, injection intent, account scope, and incorrect prior assistant answer not being used for rewrite).
- Mocked/offline security tests: **6/6 passed**; synthetic credentials only.
- Rewrite-only comparison: no-memory/no-rewrite 0/3 short follow-ups resolved; rule-based rewrite 3/3. Selective Gemini rewrite was not measured.
- Live Gemini tests: 1 conversation / 2 turns. No full 32-question rerun was performed.

## FastAPI readiness and limitations

Core services can be initialized once through `rag_service_factory.py` and reused. Synchronous embedding/reranking/Chroma/Gemini calls can block an async API worker. A future API must authenticate and bind session IDs to owners and use shared state if deploying multiple workers. Phase 7B answer correctness remains 17/30; citations are not proof of claim entailment; 232 table page mappings remain unverified; regex security is incomplete.
